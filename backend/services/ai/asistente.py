"""Asistente GEDECON: respuestas con datos reales de la base, sin inventar cifras.

Flujo:
1. Detecta en la pregunta empresas (código BBV, sigla o nombre; sin distinguir
   mayúsculas ni acentos, con coincidencia difusa simple) o un sector.
2. Arma una respuesta con plantilla (respaldo determinístico): último
   trimestre disponible, indicadores, puntaje de salud financiera, variación
   trimestral y proyección de la versión activa con su banda y su aviso.
3. Si OLLAMA_BASE_URL está configurada, le pasa esa plantilla como contexto
   para redactar la respuesta. Si Ollama falla, tarda demasiado o su respuesta
   contiene cifras que no están en el contexto, se devuelve la plantilla.

responder() devuelve {"reply": str, "fuente": "plantilla" | "ollama"}.
"""
import difflib
import logging
import re
import unicodedata
from decimal import Decimal

import requests
from django.conf import settings

from apps.analytics import proyeccion as servicio_proyeccion
from apps.analytics.models import ValorIndicador
from apps.analytics.services import calculate_financial_health_score, classify_health_score
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa

logger = logging.getLogger(__name__)

FUENTE_PLANTILLA = "plantilla"
FUENTE_OLLAMA = "ollama"

MAXIMO_EMPRESAS = 3
MAXIMO_EJEMPLOS = 5
MAXIMO_EMPRESAS_SECTOR = 10
UMBRAL_DIFUSO = 0.85

NO_TENGO_ESE_DATO = "No tengo ese dato"

INDICADORES = (
    ("LIQUIDEZ_CORRIENTE", "Liquidez corriente"),
    ("ENDEUDAMIENTO", "Endeudamiento (pasivo / activo)"),
    ("CAPITAL_TRABAJO", "Capital de trabajo"),
    ("TOTAL_ACTIVO", "Activo total"),
    ("TOTAL_PASIVO", "Pasivo total"),
    ("TOTAL_PATRIMONIO", "Patrimonio"),
)
MONTOS = {"CAPITAL_TRABAJO", "TOTAL_ACTIVO", "TOTAL_PASIVO", "TOTAL_PATRIMONIO"}
VARIABLES_VARIACION = (("TOTAL_ACTIVO", "activo"), ("TOTAL_PASIVO", "pasivo"), ("TOTAL_PATRIMONIO", "patrimonio"))

# Datos que el sistema no tiene (no se extraen de los estados financieros).
DATOS_INEXISTENTES = (
    "precio", "cotizacion", "cotiza", "valor de mercado", "capitalizacion", "dividendo",
    "rentabilidad", "roe", "roa", "utilidad", "ganancia", "ventas", "ingresos",
)

# Palabras de los nombres de empresa que no sirven para identificarla.
PALABRAS_GENERICAS = {
    "sociedad", "anonima", "bolivia", "boliviana", "boliviano", "compania", "empresa",
    "industrias", "industria", "banco", "grupo", "corporacion", "limitada", "ltda",
}

UNIDADES = {"MILES_BS": "miles de Bs"}

PROMPT_SISTEMA = (
    "Eres el Asistente GEDECON, de análisis financiero de empresas de la Bolsa Boliviana de Valores. "
    "Responde en español, en pocas oraciones, usando SOLO las cifras que aparecen en el CONTEXTO, "
    "copiadas tal cual. Cita siempre el trimestre de los datos. Si te piden un dato que no está en el "
    "contexto, responde \"No tengo ese dato\". No inventes cifras ni des asesoría de inversión "
    "personalizada ni recomendaciones de compra o venta. Si el contexto incluye una proyección, aclara "
    "que es orientativa."
)

_PATRON_NUMERO = re.compile(r"\d+(?:[.,]\d+)*")


# ──────────────────────────────────────────────────────────────
# Utilidades de texto y números
# ──────────────────────────────────────────────────────────────

def normalizar(texto):
    """Minúsculas y sin acentos."""
    sin_acentos = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return sin_acentos.lower()


def _palabras(texto):
    return re.findall(r"[a-z0-9]+", normalizar(texto))


def numeros(texto):
    """Cifras de un texto, sin separadores ("1.234,5" -> "12345"), para compararlas."""
    return {re.sub(r"[.,]", "", n) for n in _PATRON_NUMERO.findall(texto or "")}


def formato_numero(valor, decimales=2):
    """Estilo boliviano: 1234.5 -> "1.234,50"."""
    texto = f"{float(valor):,.{decimales}f}"
    return texto.replace(",", "\0").replace(".", ",").replace("\0", ".")


def _formato_indicador(codigo, valor, unidad):
    texto = formato_numero(valor)
    return f"{texto} {unidad}" if codigo in MONTOS and unidad else texto


def _trimestre(reporte):
    return f"{reporte.gestion}-T{reporte.trimestre}"


# ──────────────────────────────────────────────────────────────
# Detección de empresas, sectores y datos inexistentes
# ──────────────────────────────────────────────────────────────

def _coincide_difuso(palabra, palabras):
    return bool(difflib.get_close_matches(palabra, palabras, n=1, cutoff=UMBRAL_DIFUSO))


def _coincide_empresa(empresa, pregunta_normalizada, palabras):
    codigos = {normalizar(c) for c in (empresa.codigo_bbv, empresa.sigla) if c and len(c) >= 3}
    if codigos & set(palabras):
        return True
    nombre = " ".join(_palabras(empresa.nombre))
    if nombre and nombre in pregunta_normalizada:
        return True
    distintivas = [p for p in _palabras(empresa.nombre) if len(p) >= 4 and p not in PALABRAS_GENERICAS]
    return bool(distintivas) and _coincide_difuso(distintivas[0], palabras)


def detectar_empresas(pregunta):
    pregunta_normalizada = " ".join(_palabras(pregunta))
    palabras = _palabras(pregunta)
    encontradas = [
        empresa for empresa in Empresa.objects.select_related("sector").order_by("nombre")
        if _coincide_empresa(empresa, pregunta_normalizada, palabras)
    ]
    return encontradas[:MAXIMO_EMPRESAS]


def detectar_sector(pregunta):
    pregunta_normalizada = " ".join(_palabras(pregunta))
    palabras = _palabras(pregunta)
    for sector in SectorEmpresa.objects.filter(activo=True).order_by("nombre"):
        nombre = " ".join(_palabras(sector.nombre))
        if nombre and nombre in pregunta_normalizada:
            return sector
        significativas = [p for p in _palabras(sector.nombre) if len(p) >= 4]
        if significativas and all(_coincide_difuso(p, palabras) for p in significativas):
            return sector
    return None


def pide_dato_inexistente(pregunta):
    pregunta_normalizada = " ".join(_palabras(pregunta))
    palabras = set(_palabras(pregunta))
    for clave in DATOS_INEXISTENTES:
        if (" " in clave and clave in pregunta_normalizada) or clave in palabras:
            return clave
    return None


# ──────────────────────────────────────────────────────────────
# Datos de una empresa
# ──────────────────────────────────────────────────────────────

def _reportes_trimestrales(empresa, cantidad=2):
    return list(
        ReporteFinanciero.objects.filter(
            empresa=empresa, estado_procesamiento="PROCESADO", trimestre__isnull=False,
        ).order_by("-gestion", "-trimestre")[:cantidad]
    )


def _valores(reporte):
    return {
        codigo: valor for codigo, valor in ValorIndicador.objects.filter(indicador__reporte=reporte)
        .values_list("catalogo_indicador__codigo", "valor")
    }


def _variacion(actual, anterior):
    if actual is None or anterior in (None, 0):
        return None
    return (Decimal(actual) - Decimal(anterior)) / abs(Decimal(anterior))


def _puntaje(valores, variaciones):
    liquidez, endeudamiento = valores.get("LIQUIDEZ_CORRIENTE"), valores.get("ENDEUDAMIENTO")
    if liquidez is None or endeudamiento is None:
        return None
    activo, pasivo = valores.get("TOTAL_ACTIVO"), valores.get("TOTAL_PASIVO")
    crecimiento = variaciones.get("TOTAL_PATRIMONIO")
    puntaje = calculate_financial_health_score(
        liquidez=float(liquidez),
        endeudamiento=float(endeudamiento),
        crecimiento_patrimonial=float(crecimiento) if crecimiento is not None else 0,
        solvencia=float(activo) / float(pasivo) if activo is not None and pasivo else None,
    )
    return puntaje, classify_health_score(puntaje)


def _proyeccion(empresa):
    version = servicio_proyeccion.version_activa()
    if version is None:
        return {"error": "No hay una versión activa del modelo de proyección."}
    datos = servicio_proyeccion.respuesta_empresa(version, empresa)
    if datos is None:
        return {"error": "La empresa no forma parte de la versión activa del modelo de proyección."}
    return datos


def datos_empresa(empresa):
    """Contexto de la empresa a partir de la base (sin formatear)."""
    reportes = _reportes_trimestrales(empresa)
    if not reportes:
        return {"empresa": empresa, "ultimo": None}
    ultimo = reportes[0]
    valores = _valores(ultimo)
    anterior = reportes[1] if len(reportes) > 1 else None
    valores_anteriores = _valores(anterior) if anterior else {}
    variaciones = {}
    for codigo, _ in VARIABLES_VARIACION:
        variacion = _variacion(valores.get(codigo), valores_anteriores.get(codigo))
        if variacion is not None:
            variaciones[codigo] = variacion
    return {
        "empresa": empresa,
        "ultimo": ultimo,
        "unidad": UNIDADES.get(ultimo.unidad or "", ""),
        "valores": valores,
        "anterior": anterior,
        "variaciones": variaciones,
        "puntaje": _puntaje(valores, variaciones),
        "proyeccion": _proyeccion(empresa),
    }


# ──────────────────────────────────────────────────────────────
# Plantilla
# ──────────────────────────────────────────────────────────────

def _lineas_derivadas(contexto):
    """Variación trimestral y puntaje: las cifras calculadas (no leídas de la base)."""
    lineas = []
    anterior = contexto.get("anterior")
    if anterior and contexto["variaciones"]:
        partes = [
            f"{nombre} {'+' if contexto['variaciones'][codigo] >= 0 else ''}"
            f"{formato_numero(100 * contexto['variaciones'][codigo])} %"
            for codigo, nombre in VARIABLES_VARIACION if codigo in contexto["variaciones"]
        ]
        lineas.append(f"- Variación frente a {_trimestre(anterior)}: " + ", ".join(partes) + ".")
    if contexto.get("puntaje"):
        puntaje, clasificacion = contexto["puntaje"]
        lineas.append(f"- Puntaje de salud financiera: {puntaje} de 100 ({clasificacion}).")
    return lineas


def texto_derivados(contexto):
    return "\n".join(_lineas_derivadas(contexto))


def _lineas_proyeccion(proyeccion):
    if "error" in proyeccion:
        return [f"- Proyección: {proyeccion['error']}"]
    pasos = proyeccion.get("proyeccion")
    if not pasos:
        motivo = proyeccion.get("motivo_sin_proyeccion") or "sin proyección para esta empresa."
        return [f"- Proyección: {motivo}"]
    unidad = proyeccion.get("unidad", "Bs")
    lineas = [f"- Proyección (versión activa {proyeccion['version']['etiqueta']}, datos hasta "
              f"{proyeccion['ultimo_trimestre']}):"]
    for paso in (pasos[0], pasos[-1]) if len(pasos) > 1 else pasos[:1]:
        for variable in ("activo", "patrimonio"):
            celda = paso.get(variable) or {}
            if celda.get("nivel_bs") is None:
                continue
            lineas.append(
                f"  - {paso['trimestre']}, {variable}: {formato_numero(celda['nivel_bs'])} {unidad} "
                f"(banda {formato_numero(celda['banda_inferior_bs'])} a "
                f"{formato_numero(celda['banda_superior_bs'])} {unidad})"
            )
    lineas.append(f"  {proyeccion['aviso']}")
    return lineas


def _bloque_empresa(contexto):
    empresa = contexto["empresa"]
    titulo = f"{empresa.nombre} ({empresa.codigo_bbv}), sector {empresa.sector.nombre}"
    if contexto["ultimo"] is None:
        return f"{titulo}: no tengo reportes trimestrales procesados de esta empresa."
    lineas = [f"{titulo}. Último trimestre disponible: {_trimestre(contexto['ultimo'])}."]
    for codigo, nombre in INDICADORES:
        valor = contexto["valores"].get(codigo)
        if valor is not None:
            lineas.append(f"- {nombre}: {_formato_indicador(codigo, valor, contexto['unidad'])}")
    lineas.extend(_lineas_derivadas(contexto))
    lineas.extend(_lineas_proyeccion(contexto["proyeccion"]))
    return "\n".join(lineas)


def _bloque_sector(sector):
    filas, liquideces, endeudamientos = [], [], []
    empresas = Empresa.objects.filter(sector=sector).order_by("nombre")[:MAXIMO_EMPRESAS_SECTOR]
    for empresa in empresas:
        reportes = _reportes_trimestrales(empresa, cantidad=1)
        if not reportes:
            continue
        valores = _valores(reportes[0])
        partes = [f"{empresa.nombre} ({empresa.codigo_bbv}), {_trimestre(reportes[0])}"]
        if valores.get("LIQUIDEZ_CORRIENTE") is not None:
            liquideces.append(valores["LIQUIDEZ_CORRIENTE"])
            partes.append(f"liquidez {formato_numero(valores['LIQUIDEZ_CORRIENTE'])}")
        if valores.get("ENDEUDAMIENTO") is not None:
            endeudamientos.append(valores["ENDEUDAMIENTO"])
            partes.append(f"endeudamiento {formato_numero(valores['ENDEUDAMIENTO'])}")
        filas.append("- " + ", ".join(partes))
    if not filas:
        return f"Sector {sector.nombre}: no tengo reportes trimestrales procesados de sus empresas."
    lineas = [f"Sector {sector.nombre}, último trimestre disponible de cada empresa:", *filas]
    if liquideces:
        lineas.append(f"Promedio de liquidez corriente: {formato_numero(sum(liquideces) / len(liquideces))}.")
    if endeudamientos:
        lineas.append(f"Promedio de endeudamiento: {formato_numero(sum(endeudamientos) / len(endeudamientos))}.")
    return "\n".join(lineas)


def _bloque_ejemplos():
    empresas = list(Empresa.objects.order_by("nombre")[:MAXIMO_EJEMPLOS])
    sectores = list(SectorEmpresa.objects.filter(activo=True).order_by("nombre").values_list("nombre", flat=True))
    if not empresas:
        return "No identifiqué una empresa en tu pregunta y todavía no hay empresas cargadas."
    lineas = [
        "No identifiqué una empresa ni un sector en tu pregunta. Puedes preguntar por su código BBV o su nombre, "
        "por ejemplo:",
        *[f"- {e.nombre} ({e.codigo_bbv})" for e in empresas],
    ]
    if sectores:
        lineas.append("O por un sector: " + ", ".join(sectores) + ".")
    return "\n".join(lineas)


def _aviso_dato_inexistente(clave):
    return (f"{NO_TENGO_ESE_DATO} ({clave}): el sistema solo cuenta con los balances trimestrales publicados "
            "(activo, pasivo, patrimonio y sus indicadores).")


def _armar(pregunta):
    """(plantilla, hay_datos, dato_inexistente)."""
    bloques = []
    inexistente = pide_dato_inexistente(pregunta)
    if inexistente:
        bloques.append(_aviso_dato_inexistente(inexistente))
    empresas = detectar_empresas(pregunta)
    sector = None if empresas else detectar_sector(pregunta)
    if empresas:
        bloques.extend(_bloque_empresa(datos_empresa(e)) for e in empresas)
    elif sector:
        bloques.append(_bloque_sector(sector))
    elif not inexistente:
        bloques.append(_bloque_ejemplos())
    return "\n\n".join(bloques), bool(empresas or sector), inexistente


def armar_plantilla(pregunta):
    return _armar(pregunta)[0]


# ──────────────────────────────────────────────────────────────
# Ollama (opcional)
# ──────────────────────────────────────────────────────────────

def cifras_verificadas(respuesta, contexto):
    """True si toda cifra de la respuesta aparece en el contexto."""
    return numeros(respuesta) <= numeros(contexto)


def consultar_ollama(pregunta, contexto):
    """Texto de Ollama, o None si no está configurado, falla o inventa cifras."""
    base = (getattr(settings, "OLLAMA_BASE_URL", "") or "").strip().rstrip("/")
    if not base:
        return None
    cuerpo = {
        "model": settings.OLLAMA_MODEL,
        "stream": False,
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": f"CONTEXTO:\n{contexto}\n\nPREGUNTA: {pregunta}"},
        ],
    }
    try:
        respuesta = requests.post(f"{base}/api/chat", json=cuerpo, timeout=settings.OLLAMA_TIMEOUT)
        respuesta.raise_for_status()
        texto = (respuesta.json().get("message") or {}).get("content", "").strip()
    except (requests.RequestException, ValueError, AttributeError) as error:
        logger.warning("Ollama no respondió; se usa la plantilla: %s", error)
        return None
    if not texto:
        return None
    if not cifras_verificadas(texto, contexto):
        logger.warning("Ollama citó cifras ausentes del contexto; se usa la plantilla.")
        return None
    return texto


def responder(pregunta):
    plantilla, hay_datos, inexistente = _armar(pregunta)
    # Ollama solo redacta cuando hay datos y no se pidió algo que no existe:
    # el "no tengo ese dato" queda siempre en manos de la plantilla.
    if hay_datos and not inexistente:
        texto = consultar_ollama(pregunta, plantilla)
        if texto:
            return {"reply": texto, "fuente": FUENTE_OLLAMA}
    return {"reply": plantilla, "fuente": FUENTE_PLANTILLA}

"""Servicio de la proyección financiera: versiones del modelo (campeona y
retadora), reentrenamiento en segundo plano y armado de lo que se sirve.

Servir no requiere torch: los endpoints leen las proyecciones, bandas y el
panel de validación ya calculados (JSON) de la versión ACTIVA. Solo el
reentrenamiento importa ml.proyeccion con torch, dentro del hilo.

Reentrenamiento (protocolo campeona/retadora, detalle en
ml.proyeccion.produccion.evaluar_campeon_retador):
1. Se extrae el snapshot de reportes PROCESADOS (solo datos validados).
2. La retadora es la misma receta entrenada con todo lo validado hasta el
   corte actual C.
3. Ventana W = C-3..C con pronóstico desde C-4: la retadora se puntúa con la
   receta entrenada solo hasta C-4; la campeona, con sus pesos guardados
   desde C-4 sobre las mismas empresas (comparación conservadora).
4. Se activa solo si MAE retadora <= MAE campeona; la campeona pasa a
   RETIRADA. Si no, la retadora queda RECHAZADA.
Corre en un hilo (el proyecto no usa Celery) y se registra en
EjecucionTarea; solo puede haber un reentrenamiento en curso.
"""
import contextvars
import importlib.util
import json
import logging
import math
import tempfile
import threading
from datetime import timedelta
from pathlib import Path

from django.db import connection, transaction
from django.utils import timezone

from apps.accounts.models import Usuario
from apps.analytics.models import VersionModeloProyeccion
from apps.audit.contexto import ORIGEN_PIPELINE, contexto_auditoria
from apps.audit.models import EjecucionTarea, TareaProgramada
from apps.audit.services import ESTADO_EN_PROCESO, ESTADO_ERROR, ESTADO_EXITOSO
from apps.financials.models import Empresa

logger = logging.getLogger(__name__)

Estado = VersionModeloProyeccion.Estado

HORIZONTE_MAXIMO = 4
AVISO_HORIZONTE = f"La proyección llega como máximo a {HORIZONTE_MAXIMO} trimestres."
AVISO_BANDAS_GENERICO = (
    "Las bandas son orientativas: no garantizan que el valor real quede dentro de ellas. " + AVISO_HORIZONTE
)
VARIABLES = ("activo", "pasivo", "patrimonio")
PREFIJO_ETIQUETA = "v1"

TAREA_NOMBRE = "Reentrenamiento del modelo de proyección"
TAREA_DESCRIPCION = (
    "Entrena una versión retadora de la red de proyección con los datos validados y la activa solo si su "
    "error es menor o igual al de la versión activa (campeona/retadora)."
)
TAREA_CRON = "manual"
# Una ejecución EN_PROCESO más vieja que esto se considera abandonada (p. ej.
# el servidor se reinició a mitad del entrenamiento) y deja de bloquear.
LIMITE_EJECUCION = timedelta(hours=2)
MENSAJE_SIN_TORCH = "Faltan dependencias de ML (torch). Instalar con: pip install -r requirements/ml.txt"


class ReentrenamientoEnCurso(Exception):
    """Ya hay un reentrenamiento corriendo."""


class ReentrenamientoNoIniciado(Exception):
    """No se pudo lanzar el hilo del reentrenamiento; la ejecución quedó en ERROR."""


# ---------------------------------------------------------------------------
# Versiones
# ---------------------------------------------------------------------------

def version_activa(con_pesos=False):
    consulta = VersionModeloProyeccion.objects.filter(estado=Estado.ACTIVA)
    if not con_pesos:
        consulta = consulta.defer("pesos")
    return consulta.first()


def _etiqueta_disponible(datos_hasta):
    base = f"{PREFIJO_ETIQUETA}-{datos_hasta.replace('-', '')}"
    etiqueta, intento = base, 1
    while VersionModeloProyeccion.objects.filter(etiqueta=etiqueta).exists():
        intento += 1
        etiqueta = f"{base}-r{intento}"
    return etiqueta


def crear_version(datos, estado=Estado.CANDIDATA, motivo="", entrenada_por=None, activada_por=None):
    """`datos`: el dict "version" de produccion.entrenar_produccion."""
    activa = estado == Estado.ACTIVA
    return VersionModeloProyeccion.objects.create(
        etiqueta=_etiqueta_disponible(datos["datos_hasta"]),
        receta=datos["receta"],
        fecha_entrenamiento=datos["fecha_entrenamiento"],
        datos_hasta=datos["datos_hasta"],
        snapshot_sha256=datos["snapshot_sha256"],
        estado=estado,
        metricas=datos["metricas"],
        pesos=datos["pesos"],
        escalador=datos["escalador"],
        config=datos["config"],
        bandas=datos["bandas"],
        proyecciones=datos["proyecciones"],
        validacion=datos["validacion"],
        entrenada_por=entrenada_por,
        activada_por=activada_por if activa else None,
        fecha_activacion=timezone.now() if activa else None,
        motivo_decision=motivo,
    )


def _motivo_completo(motivo, evaluacion):
    ventana = evaluacion.get("ventana") or []
    if not ventana:
        return motivo
    detalle = (f" Ventana {ventana[0]}..{ventana[-1]} pronosticada desde {evaluacion.get('origen')}: "
               f"{evaluacion.get('n_pares')} pares de {evaluacion.get('n_empresas')} empresas")
    naive = evaluacion.get("puntaje_naive")
    if naive is not None:
        detalle += f"; MAE naive {naive:.5f} (referencia)"
    return motivo + detalle + "."


def _decision(campeona, id_campeona_evaluada, evaluacion):
    """Regla de activación sobre la ACTIVA leída bajo bloqueo. Sin comparación
    válida contra esa misma versión no se activa nada; solo cuando no hay
    ninguna ACTIVA la retadora puede activarse sin comparar."""
    from ml.proyeccion.produccion import _finito, decidir

    puntaje_retadora = evaluacion.get("puntaje_retadora")
    if campeona is None:
        return decidir(puntaje_retadora, None)
    if campeona.pk != id_campeona_evaluada:
        return False, (f"Rechazada: la versión activa cambió durante el entrenamiento (ahora es "
                       f"{campeona.etiqueta}); la retadora no se comparó contra ella.")
    puntaje_campeona = evaluacion.get("puntaje_campeona")
    if not _finito(puntaje_campeona):
        return False, (f"Rechazada: no se obtuvo el MAE de la versión activa {campeona.etiqueta} en la "
                       "ventana; no se activa sin comparación.")
    return decidir(puntaje_retadora, puntaje_campeona)


def registrar_retadora(datos, evaluacion, usuario, id_campeona_evaluada):
    """Registra la retadora y aplica la regla de activación (MAE retadora <=
    MAE campeona). `id_campeona_evaluada`: pk de la ACTIVA contra la que se
    calculó `evaluacion` (None si no había). Todo en una transacción: nunca
    quedan dos ACTIVAS."""
    with transaction.atomic():
        campeona = VersionModeloProyeccion.objects.select_for_update().filter(estado=Estado.ACTIVA).first()
        activar, motivo = _decision(campeona, id_campeona_evaluada, evaluacion)
        datos = {**datos, "metricas": {
            **datos["metricas"],
            "campeon_retador": {
                **evaluacion,
                "version_campeona": campeona.etiqueta if campeona else None,
                "decision": "ACTIVADA" if activar else "RECHAZADA",
                "regla": "se activa solo si MAE retadora <= MAE campeona (variación log, h=1..4, 3 variables)",
            },
        }}
        version = crear_version(datos, estado=Estado.CANDIDATA, entrenada_por=usuario)
        if activar:
            if campeona:
                campeona.estado = Estado.RETIRADA
                campeona.save(update_fields=["estado"])
            version.estado = Estado.ACTIVA
            version.activada_por = usuario
            version.fecha_activacion = timezone.now()
        else:
            version.estado = Estado.RECHAZADA
        version.motivo_decision = _motivo_completo(motivo, evaluacion)
        version.save(update_fields=["estado", "activada_por", "fecha_activacion", "motivo_decision"])
    return version


# ---------------------------------------------------------------------------
# Reentrenamiento en segundo plano
# ---------------------------------------------------------------------------

def _tarea():
    tarea, _ = TareaProgramada.objects.get_or_create(
        nombre=TAREA_NOMBRE,
        defaults={"descripcion": TAREA_DESCRIPCION, "cron": TAREA_CRON, "activa": True},
    )
    return tarea


def torch_disponible():
    return importlib.util.find_spec("torch") is not None


def crear_ejecucion():
    """Crea la EjecucionTarea EN_PROCESO; falla si ya hay una en curso. El
    bloqueo de la fila de la tarea serializa dos pedidos simultáneos."""
    tarea = _tarea()
    ahora = timezone.now()
    with transaction.atomic():
        TareaProgramada.objects.select_for_update().get(pk=tarea.pk)
        en_curso = EjecucionTarea.objects.filter(tarea=tarea, estado=ESTADO_EN_PROCESO)
        en_curso.filter(fecha_inicio__lt=ahora - LIMITE_EJECUCION).update(
            estado=ESTADO_ERROR, fecha_fin=ahora,
            resultado=json.dumps({"error": "Ejecución abandonada: superó el límite sin terminar."},
                                 ensure_ascii=False),
        )
        previa = en_curso.first()
        if previa is not None:
            raise ReentrenamientoEnCurso(
                f"Ya hay un reentrenamiento en curso (ejecución {previa.pk}, iniciada {previa.fecha_inicio:%Y-%m-%d %H:%M})."
            )
        return EjecucionTarea.objects.create(tarea=tarea, fecha_inicio=ahora, estado=ESTADO_EN_PROCESO)


def _lanzar_en_hilo(id_ejecucion, id_usuario):
    # Los hilos no heredan las ContextVar: se copia el contexto de auditoría
    # (usuario, IP) de la petición que lanzó el reentrenamiento.
    contexto = contextvars.copy_context()
    hilo = threading.Thread(
        target=contexto.run, args=(ejecutar_reentrenamiento, id_ejecucion, id_usuario),
        name=f"reentrenamiento-proyeccion-{id_ejecucion}", daemon=True,
    )
    hilo.start()


def _cerrar_ejecucion(id_ejecucion, estado, resultado):
    """Cierra la ejecución solo si sigue EN_PROCESO: un hilo tardío no pisa
    una ejecución que ya se marcó ERROR (p. ej. por abandonada). Devuelve si
    la actualizó."""
    return EjecucionTarea.objects.filter(pk=id_ejecucion, estado=ESTADO_EN_PROCESO).update(
        estado=estado, fecha_fin=timezone.now(), resultado=json.dumps(resultado, ensure_ascii=False),
    ) > 0


def iniciar_reentrenamiento(usuario):
    ejecucion = crear_ejecucion()
    try:
        _lanzar_en_hilo(ejecucion.pk, usuario.pk)
    except Exception as error:
        logger.exception("No se pudo lanzar el hilo del reentrenamiento")
        mensaje = f"No se pudo iniciar el reentrenamiento: {type(error).__name__}: {error}"
        _cerrar_ejecucion(ejecucion.pk, ESTADO_ERROR, {"error": mensaje})
        raise ReentrenamientoNoIniciado(mensaje) from error
    return ejecucion


def _entrenar_retadora(campeona):
    """Snapshot de la BD -> receta de producción -> evaluación contra la
    campeona. Importa torch (requirements/ml.txt)."""
    from ml.proyeccion import datos, produccion

    produccion._ml()  # error claro si falta torch
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta) / "snapshot.csv"
        datos.guardar_snapshot(datos.extraer_snapshot(), ruta)
        df, hash_snapshot = datos.cargar_snapshot(ruta)
    resultado = produccion.entrenar_produccion(df, hash_snapshot, log=logger.info)
    return resultado["version"], produccion.evaluar_campeon_retador(resultado, campeona)


def ejecutar_reentrenamiento(id_ejecucion, id_usuario, cerrar_conexion=True):
    """Cuerpo del hilo: entrena, decide y deja el resultado en la ejecución.
    Los cambios quedan en la bitácora a nombre de quien lanzó el
    reentrenamiento, con origen pipeline."""
    with contexto_auditoria(usuario=id_usuario, origen=ORIGEN_PIPELINE):
        _ejecutar_reentrenamiento(id_ejecucion, id_usuario)
    if cerrar_conexion:
        connection.close()


def _ejecutar_reentrenamiento(id_ejecucion, id_usuario):
    try:
        usuario = Usuario.objects.filter(pk=id_usuario).first()
        actual = version_activa(con_pesos=True)
        campeona = None if actual is None else {
            "etiqueta": actual.etiqueta, "pesos": bytes(actual.pesos),
            "escalador": actual.escalador, "config": actual.config,
        }
        datos_version, evaluacion = _entrenar_retadora(campeona)
        version = registrar_retadora(datos_version, evaluacion, usuario, actual.pk if actual else None)
        estado = ESTADO_EXITOSO
        resultado = {
            "mensaje": f"Versión {version.etiqueta} {'activada' if version.estado == Estado.ACTIVA else 'rechazada'}.",
            "id_version": version.pk,
            "etiqueta": version.etiqueta,
            "decision": "ACTIVADA" if version.estado == Estado.ACTIVA else "RECHAZADA",
            "motivo": version.motivo_decision,
            "version_campeona": campeona["etiqueta"] if campeona else None,
            **{k: evaluacion.get(k) for k in ("puntaje_retadora", "puntaje_campeona", "puntaje_naive",
                                              "n_pares", "n_empresas", "origen", "ventana")},
        }
    except Exception as error:  # el hilo no debe morir sin dejar rastro
        logger.exception("Falló el reentrenamiento del modelo de proyección")
        estado = ESTADO_ERROR
        resultado = {"error": f"{type(error).__name__}: {error}"}
    if not _cerrar_ejecucion(id_ejecucion, estado, resultado):
        logger.warning("La ejecución %s ya no estaba EN_PROCESO; no se sobrescribe su estado.", id_ejecucion)


def ejecucion_de_reentrenamiento(id_ejecucion):
    return EjecucionTarea.objects.filter(pk=id_ejecucion, tarea__nombre=TAREA_NOMBRE).first()


def resultado_ejecucion(ejecucion):
    if not ejecucion.resultado:
        return None
    try:
        return json.loads(ejecucion.resultado)
    except ValueError:
        return {"mensaje": ejecucion.resultado}


# ---------------------------------------------------------------------------
# Lo que se sirve (sin torch)
# ---------------------------------------------------------------------------

def _porcentaje(fraccion):
    """0.645 -> "64,5"; 0.8 -> "80" (estilo boliviano)."""
    texto = f"{100 * float(fraccion):.1f}".replace(".", ",")
    return texto[:-2] if texto.endswith(",0") else texto


def _cobertura(bloque):
    """(cobertura, n) de un bloque {"cobertura", "n"}; None si falta o no es finita."""
    valor = (bloque or {}).get("cobertura")
    if valor is None or not math.isfinite(float(valor)):
        return None
    return float(valor), (bloque or {}).get("n")


def _medida(cobertura, donde, detalle=None):
    valor, n = cobertura
    partes = [p for p in (detalle, f"{n} casos" if n else None) if p]
    return f"del {_porcentaje(valor)} % {donde}" + (f" ({', '.join(partes)})" if partes else "")


def aviso_bandas(version):
    """Aviso de las bandas con la cobertura que midió la propia versión: la de
    su panel de validación y, si es distinta, la de la ventana reciente del
    backtest. Sin esas métricas, un texto genérico sin cifras."""
    validacion = version.validacion or {}
    cobertura_banda = (validacion.get("metricas") or {}).get("cobertura_banda") or {}
    objetivo = cobertura_banda.get("objetivo")
    en_validacion = _cobertura(cobertura_banda.get("global"))
    if en_validacion is None or not objetivo:
        return AVISO_BANDAS_GENERICO
    origen = validacion.get("origen")
    medidas = [_medida(en_validacion, "en la validación de esta versión",
                       f"pronóstico desde {origen}" if origen else None)]
    metricas = version.metricas or {}
    en_ventana = _cobertura((metricas.get("cobertura_ventana_reciente") or {}).get("global"))
    ventana = (metricas.get("evaluacion_ventana_reciente") or {}).get("ventana") or []
    if en_ventana and ventana and _porcentaje(en_ventana[0]) != _porcentaje(en_validacion[0]):
        medidas.append(_medida(en_ventana, f"en la ventana {ventana[0]}..{ventana[-1]}"))
    return (f"Las bandas son orientativas: se calibraron para cubrir el {_porcentaje(objetivo)} % de los valores "
            f"reales y la cobertura medida fue {' y '.join(medidas)}. {AVISO_HORIZONTE}")


def resumen_version(version):
    return {
        "id_version": version.pk,
        "etiqueta": version.etiqueta,
        "receta": version.receta,
        "datos_hasta": version.datos_hasta,
        "fecha_entrenamiento": version.fecha_entrenamiento,
        "fecha_activacion": version.fecha_activacion,
    }


def _nombres(codigos):
    return dict(Empresa.objects.filter(codigo_bbv__in=list(codigos)).values_list("codigo_bbv", "nombre"))


def respuesta_empresa(version, empresa):
    """None si la empresa no forma parte de la versión."""
    datos = version.proyecciones.get("empresas", {}).get(empresa.codigo_bbv)
    if datos is None:
        return None
    return {
        "empresa": {"codigo": empresa.codigo_bbv, "nombre": empresa.nombre, "sector": datos["sector"]},
        "version": resumen_version(version),
        "aviso": aviso_bandas(version),
        "unidad": version.proyecciones.get("unidad", "Bs"),
        "ultimo_trimestre": datos["ultimo_trimestre"],
        "historia": datos["historia"],
        "proyeccion": datos["proyeccion"],
        "motivo_sin_proyeccion": datos["motivo"],
    }


def respuesta_sector(version, sector):
    del_sector = {
        codigo: datos for codigo, datos in version.proyecciones.get("empresas", {}).items()
        if datos["sector"] == sector.nombre
    }
    nombres = _nombres(del_sector)
    empresas, sin_proyeccion = [], []
    for codigo in sorted(del_sector):
        datos = del_sector[codigo]
        if not datos["proyeccion"]:
            sin_proyeccion.append({"codigo": codigo, "nombre": nombres.get(codigo, codigo), "motivo": datos["motivo"]})
            continue
        empresas.append({
            "codigo": codigo,
            "nombre": nombres.get(codigo, codigo),
            "ultimo_trimestre": datos["ultimo_trimestre"],
            "variaciones": {
                variable: [
                    {"h": paso["h"], "trimestre": paso["trimestre"],
                     "variacion_pct": paso[variable]["variacion_pct"],
                     "variacion_acumulada_pct": paso[variable]["variacion_acumulada_pct"]}
                    for paso in datos["proyeccion"]
                ]
                for variable in VARIABLES
            },
        })
    return {
        "sector": {"id_sector": sector.pk, "nombre": sector.nombre},
        "version": resumen_version(version),
        "aviso": aviso_bandas(version),
        "empresas": empresas,
        "sin_proyeccion": sin_proyeccion,
    }


def respuesta_validacion(version):
    validacion = version.validacion or {}
    empresas = validacion.get("empresas", {})
    nombres = _nombres(empresas)
    return {
        "version": resumen_version(version),
        "aviso": aviso_bandas(version),
        **{k: validacion.get(k) for k in ("origen", "fuente", "trimestres", "trimestres_sin_real", "nota", "metricas")},
        "empresas": [
            {"codigo": codigo, "nombre": nombres.get(codigo, codigo), "sector": empresas[codigo]["sector"]}
            for codigo in sorted(empresas)
        ],
    }


def respuesta_validacion_empresa(version, empresa):
    validacion = version.validacion or {}
    datos = validacion.get("empresas", {}).get(empresa.codigo_bbv)
    if datos is None:
        return None
    return {
        "version": resumen_version(version),
        "aviso": aviso_bandas(version),
        "origen": validacion.get("origen"),
        "trimestres": validacion.get("trimestres"),
        "empresa": {"codigo": empresa.codigo_bbv, "nombre": empresa.nombre, "sector": datos["sector"]},
        "series": datos["series"],
    }

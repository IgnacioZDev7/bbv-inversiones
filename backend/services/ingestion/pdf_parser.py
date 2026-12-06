"""Parser de los balances generales (PDF) publicados por la BBV.

Formatos soportados (relevados sobre los 1914 PDF descargados, 2013-2026):

- Histórico 2013-2023 (``{año}{mes}_{COD}_EEFF_BG.PDF``): cuentas con código de
  5 dígitos ("11100 - Disponibilidades 15,750"), montos enteros con coma de
  miles, líneas de total en mayúsculas y a veces duplicadas.
- Actual 2024+ (``BG_{COD}_2_{DDMMM}{AAAA}.pdf``): cuentas con código de 7
  dígitos ("1010000 - Disponibilidades 291,168.39"), montos con dos decimales.
- Variantes: códigos de 3 dígitos (BIT 2016-2018) y de 4 (MSC), código sin
  guion o pegado al nombre ("11100 X" en VAH, "11100X" en NIB), dos columnas
  de montos (se toma la última, que es la de la empresa), espacios "fantasma"
  dentro de un número ("8 32,289", "1 ,305,899") y negativos con signo menos
  (también separado: "- 1,098") o entre paréntesis.

Todos los montos se devuelven tal como están en el documento (en la unidad del
encabezado, normalmente miles de bolivianos); no se hace conversión.
"""
import re
import traceback
import unicodedata
from decimal import Decimal, InvalidOperation

import pdfplumber

MESES = {
    'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6,
    'julio': 7, 'agosto': 8, 'septiembre': 9, 'setiembre': 9, 'octubre': 10,
    'noviembre': 11, 'diciembre': 12,
}

UNIDAD_MILES_BS = 'MILES_BS'

CAMPOS_TOTALES = (
    'total_activo_corriente',
    'total_activo_no_corriente',
    'total_activo',
    'total_pasivo_corriente',
    'total_pasivo_no_corriente',
    'total_pasivo',
    'total_patrimonio',
)

# Etiqueta normalizada (mayúsculas, sin tildes ni espacios repetidos) -> campo.
# Se compara la etiqueta completa para que "TOTAL PASIVO Y PATRIMONIO" o
# "TOTAL PATRIMONIO INSTITUCIONAL" no pisen los totales reales.
ETIQUETAS_TOTALES = {
    'TOTAL ACTIVO CORRIENTE': 'total_activo_corriente',
    'TOTAL ACTIVO NO CORRIENTE': 'total_activo_no_corriente',
    'TOTAL ACTIVO': 'total_activo',
    'TOTAL PASIVO CORRIENTE': 'total_pasivo_corriente',
    'TOTAL PASIVO NO CORRIENTE': 'total_pasivo_no_corriente',
    'TOTAL PASIVO': 'total_pasivo',
    'TOTAL PATRIMONIO': 'total_patrimonio',
    'TOTAL PATRIMONIO NETO': 'total_patrimonio',
}

_RE_FECHA = re.compile(
    r'\bal\s+(\d{1,2})\s+de\s+([a-záéíóúñ]+)\s+(?:de|del)\s+(\d{4})',
    re.IGNORECASE,
)
_RE_UNIDAD_MILES_BS = re.compile(r'expresad[oa]s?\s+en\s+miles\s+de\s+bolivianos', re.IGNORECASE)
# Código de 3 a 7 dígitos, con o sin guion/espacio antes del nombre
# ("1010000 - X", "11100 X", "11100X"); el nombre no empieza con dígito.
_RE_CUENTA = re.compile(r'^\s*(\d{3,7})\s*(?:-\s*)?([^\d\s-].*)$')
# Fragmento numérico: admite signo menos, paréntesis y fragmentos que empiezan
# con coma (producto de un espacio fantasma, p. ej. "1 ,305,899").
_RE_FRAGMENTO = re.compile(r'\(?-?[\d.,]*\d[\d.,]*\)?')
_RE_MONTO = re.compile(r'^(\()?(-)?(\d[\d,]*(?:\.\d+)?)(\))?$')


def _normalizar(texto: str) -> str:
    sin_tildes = ''.join(
        c for c in unicodedata.normalize('NFD', texto) if unicodedata.category(c) != 'Mn'
    )
    return re.sub(r'\s+', ' ', sin_tildes).strip().upper()


def parsear_monto(raw: str):
    """Convierte un monto tal como aparece en los PDF de la BBV a ``Decimal``.

    Los reportes usan coma como separador de miles y punto como separador
    decimal ("1,732,228.26"; antes de 2024 sin decimales: "1,634,135").
    Conserva el signo: "-12,457.96" y "(12,457.96)" son negativos.
    Devuelve ``None`` si el texto no es un monto.
    """
    raw = (raw or '').strip()
    match = _RE_MONTO.match(raw)
    if not match:
        return None
    abre, menos, cuerpo, cierra = match.groups()
    if bool(abre) != bool(cierra):
        return None
    try:
        valor = Decimal(cuerpo.replace(',', ''))
    except InvalidOperation:
        return None
    return -valor if (menos or abre) else valor


def _separar_monto_final(texto: str):
    """Separa el monto al final de una línea del resto del texto.

    Devuelve ``(prefijo, monto)`` o ``(texto, None)`` si la línea no termina en
    un monto. Si hay varias columnas de montos se toma la última.

    pdfplumber a veces inserta un espacio "fantasma" dentro de un número
    ("8 32,289" en vez de "832,289"). Se fusiona el último fragmento con los
    fragmentos previos mientras estos sean "cortos" (<=3 dígitos), sin
    separadores propios y estén separados solo por espacios, porque un número
    independiente (otra columna) normalmente trae sus propios separadores.
    """
    texto = texto.rstrip()
    fragmentos = list(_RE_FRAGMENTO.finditer(texto))
    if not fragmentos or fragmentos[-1].end() != len(texto):
        return texto, None

    inicio = fragmentos[-1].start()
    crudo = fragmentos[-1].group()
    indice = len(fragmentos) - 2
    while indice >= 0 and crudo[0] not in '-(':
        previo = fragmentos[indice]
        digitos = previo.group().lstrip('-(')
        entre = texto[previo.end():inicio]
        if entre.strip() or len(digitos) > 3 or not digitos.isdigit():
            break
        crudo = previo.group() + crudo
        inicio = previo.start()
        indice -= 1

    monto = parsear_monto(crudo)
    if monto is None:
        return texto, None
    # Un monto debe estar separado del texto que lo precede (no "Serie2").
    if inicio > 0 and not texto[inicio - 1].isspace():
        return texto, None
    # Signo menos separado del número por un espacio ("Ajuste Global - 1,098").
    previo = texto[:inicio].rstrip()
    if crudo[0] not in '-(' and previo.endswith('-') and (len(previo) == 1 or previo[-2].isspace()):
        monto = -monto
        inicio = len(previo) - 1
    return _quitar_columnas_previas(texto[:inicio]), monto


def _quitar_columnas_previas(texto: str) -> str:
    """Quita de la etiqueta los montos de otras columnas ("TOTAL ACTIVO 11,366,245").

    Solo se quitan fragmentos con separador o signo, para no recortar nombres
    que terminan en un número corto ("Serie 2").
    """
    texto = texto.rstrip()
    while True:
        fragmentos = list(_RE_FRAGMENTO.finditer(texto))
        if not fragmentos:
            return texto
        ultimo = fragmentos[-1]
        crudo = ultimo.group()
        separado = ultimo.start() == 0 or texto[ultimo.start() - 1].isspace()
        if (
            ultimo.end() != len(texto)
            or not separado
            or not any(c in crudo for c in ',.-(')
            or parsear_monto(crudo) is None
        ):
            return texto
        texto = texto[:ultimo.start()].rstrip()


def periodo_de_fecha(fecha_iso):
    """Deriva (gestión, trimestre) de una fecha ISO "AAAA-MM-DD"."""
    if not fecha_iso:
        return None
    anio, mes, _ = (int(parte) for parte in str(fecha_iso).split('-'))
    return anio, (mes - 1) // 3 + 1


class PDFParser:
    def extraer_fecha(self, texto):
        """Fecha de corte del encabezado ("al 30 de SEPTIEMBRE de 2026") en ISO."""
        match = _RE_FECHA.search(texto or '')
        if not match:
            return None
        mes = MESES.get(_normalizar(match.group(2)).lower())
        if mes is None:
            return None
        dia = int(match.group(1))
        return f"{match.group(3)}-{mes:02d}-{dia:02d}"

    def extraer_unidad(self, texto):
        """Unidad declarada en el encabezado; ``None`` si no se reconoce."""
        if _RE_UNIDAD_MILES_BS.search(texto or ''):
            return UNIDAD_MILES_BS
        return None

    def extraer_totales(self, lineas_texto):
        """Extrae los 7 totales del balance (float, con signo).

        Si una etiqueta aparece varias veces (los PDF históricos duplican
        "TOTAL ACTIVO" y "TOTAL PATRIMONIO") se conserva la primera.
        """
        datos = {campo: None for campo in CAMPOS_TOTALES}
        for linea in lineas_texto:
            if 'TOTAL' not in linea.upper():
                continue
            etiqueta, monto = _separar_monto_final(linea)
            if monto is None:
                continue
            campo = ETIQUETAS_TOTALES.get(_normalizar(etiqueta))
            if campo and datos[campo] is None:
                datos[campo] = float(monto)
        return datos

    def extraer_cuentas(self, lineas_texto):
        """Extrae las cuentas con código ("1010000 - Disponibilidades 291,168.39").

        Devuelve ``(cuentas, observaciones)``. Las cuentas sin monto se omiten;
        si un código se repite se conserva el primero y se deja una observación.
        """
        cuentas = []
        vistos = {}
        observaciones = []
        for linea in lineas_texto:
            match = _RE_CUENTA.match(linea)
            if not match:
                continue
            codigo, resto = match.groups()
            nombre, monto = _separar_monto_final(resto)
            if monto is None:
                continue
            if codigo in vistos:
                if vistos[codigo] != monto:
                    observaciones.append(
                        f'Cuenta {codigo} repetida con montos distintos '
                        f'({vistos[codigo]} y {monto}); se conservó el primero.'
                    )
                continue
            vistos[codigo] = monto
            cuentas.append({'codigo': codigo, 'nombre': nombre.strip()[:255], 'valor': monto})
        return cuentas, observaciones

    def parse_texto(self, texto_completo):
        """Extrae fecha, periodo, unidad, totales y cuentas del texto de un PDF."""
        if not texto_completo or not texto_completo.strip():
            return {'success': False, 'error': 'El documento PDF no contiene texto extraíble.'}

        lineas = texto_completo.split('\n')
        valores = self.extraer_totales(lineas)
        cuentas, observaciones = self.extraer_cuentas(lineas)

        if all(v is None for v in valores.values()):
            return {
                'success': False,
                'error': (
                    'El PDF no contiene ningún monto extraíble: solo trae las '
                    'etiquetas/códigos de cuenta, sin la columna de valores. '
                    'Esto es un defecto del documento original publicado en '
                    'bbv.com.bo (suele pasar con exportaciones de Excel a PDF '
                    'donde la columna de montos quedó fuera del área de '
                    'impresión), no un error de nuestro sistema.'
                ),
            }

        fecha = self.extraer_fecha(texto_completo)
        periodo = periodo_de_fecha(fecha)
        if fecha is None:
            observaciones.append('No se detectó la fecha de corte en el encabezado del PDF.')

        return {
            'success': True,
            'fecha_publicacion': fecha,
            'gestion': periodo[0] if periodo else None,
            'trimestre': periodo[1] if periodo else None,
            'unidad': self.extraer_unidad(texto_completo),
            'valores_brutos': valores,
            'cuentas': cuentas,
            'observaciones': observaciones,
        }

    def parse(self, pdf_path):
        """Abre el PDF local y extrae los datos."""
        try:
            texto_completo = ""
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        texto_completo += text + "\n"
            return self.parse_texto(texto_completo)
        except Exception as e:
            return {
                'success': False,
                'error': f'Error procesando PDF: {str(e)}',
                'traceback': traceback.format_exc()
            }

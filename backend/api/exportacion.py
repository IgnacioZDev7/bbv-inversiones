"""Generación de exportaciones en PDF, Excel y CSV con un formato común.

Lo usan la exportación de reportes financieros (api.views.reports) y la de la
bitácora de auditoría (api.views.auditoria). Cada documento lleva:

- PDF (reportlab): encabezado con el logo (o solo el texto si no se encuentra)
  y "GEDECON S.R.L.", título, filtros aplicados, fecha y hora de generación
  (America/La_Paz), usuario, tabla con encabezados repetidos en cada página,
  orientación horizontal si hay muchas columnas y pie con "Página X de Y" y el
  total de registros.
- Excel (openpyxl): hoja de datos con encabezados en negrita y relleno,
  columnas autoajustadas, auto_filter y la primera fila congelada; hoja
  "Información" con empresa, título, filtros, fecha, usuario y total.
- CSV: UTF-8 con BOM para que Excel muestre bien los acentos.

Los textos que empiezan con =, +, -, @ (fórmulas) se anteponen con un
apóstrofo en Excel y CSV para evitar la inyección de fórmulas.
"""
import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

EMPRESA = "GEDECON S.R.L."
ZONA_HORARIA = ZoneInfo("America/La_Paz")

CSV_CONTENT_TYPE = "text/csv; charset=utf-8"
EXCEL_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_CONTENT_TYPE = "application/pdf"
UTF8_BOM = "﻿"

FORMATO_CSV = "csv"
FORMATO_EXCEL = "excel"
FORMATO_PDF = "pdf"
# Alias aceptados en ?formato=
FORMATOS = {"csv": FORMATO_CSV, "excel": FORMATO_EXCEL, "xlsx": FORMATO_EXCEL, "pdf": FORMATO_PDF}
EXTENSIONES = {FORMATO_CSV: "csv", FORMATO_EXCEL: "xlsx", FORMATO_PDF: "pdf"}

# Con más columnas que esto, el PDF sale en horizontal.
COLUMNAS_PARA_HORIZONTAL = 6
ANCHO_MAXIMO_COLUMNA_EXCEL = 60
PREFIJOS_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")

TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"


def ruta_logo():
    """Logo del encabezado del PDF (configurable con LOGO_EXPORTACIONES)."""
    por_defecto = Path(settings.BASE_DIR).parent / "frontend" / "public" / "images" / "logo" / "logo-bbv-analisis.png"
    return Path(getattr(settings, "LOGO_EXPORTACIONES", por_defecto))


def ahora_la_paz():
    return timezone.now().astimezone(ZONA_HORARIA)


def marca_de_tiempo():
    return ahora_la_paz().strftime(TIMESTAMP_FORMAT)


def normalizar_formato(valor, por_defecto=FORMATO_CSV):
    """Formato canónico (csv, excel, pdf) o None si no está soportado."""
    return FORMATOS.get((valor or por_defecto).strip().lower())


@dataclass
class DocumentoExportacion:
    titulo: str
    nombre_base: str
    columnas: list
    filas: list
    usuario: str = ""
    # {etiqueta legible: valor}; solo los filtros aplicados.
    filtros: dict = field(default_factory=dict)
    # Registros que coinciden con los filtros (puede superar len(filas) si se truncó).
    total: int = None
    truncado: bool = False
    titulo_hoja: str = "Datos"
    generado: object = None

    def __post_init__(self):
        if self.total is None:
            self.total = len(self.filas)
        if self.generado is None:
            self.generado = ahora_la_paz()


def a_celda(valor):
    """Valor apto para CSV y openpyxl."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, (int, float)):
        return valor
    if isinstance(valor, (list, tuple)):
        valor = ", ".join(str(item) for item in valor)
    elif hasattr(valor, "isoformat"):
        valor = valor.isoformat()
    else:
        valor = str(valor)
    return valor


def _seguro_para_planilla(valor):
    """Neutraliza fórmulas en textos (inyección de CSV/Excel)."""
    valor = a_celda(valor)
    if isinstance(valor, str) and valor.startswith(PREFIJOS_DE_FORMULA):
        return "'" + valor
    return valor


def _texto_filtros(filtros):
    if not filtros:
        return "Sin filtros"
    return "; ".join(f"{etiqueta}: {valor}" for etiqueta, valor in filtros.items())


def _respuesta(contenido, content_type, nombre_archivo):
    respuesta = HttpResponse(contenido, content_type=content_type)
    # CORS_EXPOSE_HEADERS (settings) ya expone Content-Disposition al frontend.
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre_archivo}"'
    return respuesta


def nombre_archivo(documento, formato):
    return f"{documento.nombre_base}_{marca_de_tiempo()}.{EXTENSIONES[formato]}"


def respuesta_exportacion(documento, formato):
    """HttpResponse con el documento en el formato pedido (csv, excel o pdf)."""
    generadores = {
        FORMATO_CSV: (generar_csv, CSV_CONTENT_TYPE),
        FORMATO_EXCEL: (generar_excel, EXCEL_CONTENT_TYPE),
        FORMATO_PDF: (generar_pdf, PDF_CONTENT_TYPE),
    }
    generador, content_type = generadores[formato]
    return _respuesta(generador(documento), content_type, nombre_archivo(documento, formato))


# ──────────────────────────────────────────────────────────────
# CSV
# ──────────────────────────────────────────────────────────────

def generar_csv(documento):
    salida = io.StringIO()
    salida.write(UTF8_BOM)
    escritor = csv.writer(salida)
    escritor.writerow([_seguro_para_planilla(c) for c in documento.columnas])
    for fila in documento.filas:
        escritor.writerow([_seguro_para_planilla(v) for v in fila])
    return salida.getvalue().encode("utf-8")


# ──────────────────────────────────────────────────────────────
# Excel
# ──────────────────────────────────────────────────────────────

FUENTE_ENCABEZADO = Font(bold=True, color="FFFFFF")
RELLENO_ENCABEZADO = PatternFill(fill_type="solid", start_color="1F4E79", end_color="1F4E79")


def _autoajustar(hoja):
    for indice, columna in enumerate(hoja.columns, start=1):
        ancho = max((len(str(celda.value or "")) for celda in columna), default=0)
        hoja.column_dimensions[get_column_letter(indice)].width = min(ancho + 2, ANCHO_MAXIMO_COLUMNA_EXCEL)


def generar_excel(documento):
    libro = Workbook()
    hoja = libro.active
    hoja.title = documento.titulo_hoja[:31]
    hoja.append([_seguro_para_planilla(c) for c in documento.columnas])
    for celda in hoja[1]:
        celda.font = FUENTE_ENCABEZADO
        celda.fill = RELLENO_ENCABEZADO
    for fila in documento.filas:
        hoja.append([_seguro_para_planilla(v) for v in fila])
    hoja.auto_filter.ref = hoja.dimensions
    hoja.freeze_panes = "A2"
    _autoajustar(hoja)

    info = libro.create_sheet("Información")
    info.append(["Campo", "Valor"])
    for celda in info[1]:
        celda.font = FUENTE_ENCABEZADO
        celda.fill = RELLENO_ENCABEZADO
    info.append(["Empresa", EMPRESA])
    info.append(["Título", documento.titulo])
    info.append(["Filtros", _seguro_para_planilla(_texto_filtros(documento.filtros))])
    info.append(["Fecha de generación", documento.generado.strftime("%d/%m/%Y %H:%M:%S") + " (America/La_Paz)"])
    info.append(["Usuario", _seguro_para_planilla(documento.usuario)])
    info.append(["Total de registros", documento.total])
    if documento.truncado:
        info.append(["Nota", f"Se exportaron solo las primeras {len(documento.filas)} filas."])
    for celda in info["A"]:
        celda.font = Font(bold=True)
    _autoajustar(info)

    libro.active = 0
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


# ──────────────────────────────────────────────────────────────
# PDF
# ──────────────────────────────────────────────────────────────

def generar_pdf(documento):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas as lienzo_pdf
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    horizontal = len(documento.columnas) > COLUMNAS_PARA_HORIZONTAL
    tamano = landscape(A4) if horizontal else A4
    margen = 12 * mm
    alto_encabezado = 18 * mm

    logo = None
    ruta = ruta_logo()
    try:
        if ruta.is_file():
            logo = ImageReader(str(ruta))
    except Exception:  # imagen ilegible: solo el texto
        logo = None

    total = documento.total
    titulo = documento.titulo

    class LienzoNumerado(lienzo_pdf.Canvas):
        """Dibuja encabezado y pie al final, cuando ya se conoce el total de páginas."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._paginas = []

        def showPage(self):
            self._paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            cantidad = len(self._paginas)
            for estado in self._paginas:
                self.__dict__.update(estado)
                self._decorar(cantidad)
                super().showPage()
            super().save()

        def _decorar(self, cantidad):
            ancho, alto = tamano
            y = alto - margen - 10 * mm
            x = margen
            if logo is not None:
                try:
                    self.drawImage(logo, x, y, width=30 * mm, height=10 * mm,
                                   preserveAspectRatio=True, mask="auto", anchor="w")
                    x += 33 * mm
                except Exception:
                    pass
            self.setFont("Helvetica-Bold", 12)
            self.drawString(x, y + 4 * mm, EMPRESA)
            self.setFont("Helvetica", 9)
            self.drawString(x, y, titulo)
            self.setStrokeColor(colors.HexColor("#1F4E79"))
            self.line(margen, y - 3 * mm, ancho - margen, y - 3 * mm)
            self.setFont("Helvetica", 8)
            self.drawString(margen, margen - 6 * mm, f"Total de registros: {total}")
            self.drawRightString(ancho - margen, margen - 6 * mm,
                                 f"Página {self._pageNumber} de {cantidad}")

    estilos = getSampleStyleSheet()
    estilo_celda = ParagraphStyle("celda", parent=estilos["BodyText"], fontSize=7, leading=8.5)
    estilo_encabezado = ParagraphStyle("encabezado", parent=estilo_celda, fontName="Helvetica-Bold",
                                       textColor=colors.white)
    estilo_meta = ParagraphStyle("meta", parent=estilos["BodyText"], fontSize=8.5, leading=11)

    salida = io.BytesIO()
    doc = SimpleDocTemplate(
        salida, pagesize=tamano, leftMargin=margen, rightMargin=margen,
        topMargin=margen + alto_encabezado, bottomMargin=margen + 2 * mm,
        title=titulo, author=EMPRESA,
    )

    generado = documento.generado.strftime("%d/%m/%Y %H:%M:%S")
    historia = [
        Paragraph(f"<b>{escape(titulo)}</b>", estilos["Title"]),
        Paragraph(f"<b>Filtros aplicados:</b> {escape(_texto_filtros(documento.filtros))}", estilo_meta),
        Paragraph(f"<b>Generado:</b> {generado} (America/La_Paz)", estilo_meta),
        Paragraph(f"<b>Usuario:</b> {escape(documento.usuario or '-')}", estilo_meta),
        Paragraph(f"<b>Total de registros:</b> {total}", estilo_meta),
    ]
    if documento.truncado:
        historia.append(Paragraph(
            f"<font color='#B00020'><b>Atención:</b> el resultado se truncó; se muestran solo las "
            f"primeras {len(documento.filas)} de {total} filas. Use filtros más específicos.</font>",
            estilo_meta,
        ))
    historia.append(Spacer(1, 4 * mm))

    def celda(valor, estilo=estilo_celda):
        return Paragraph(escape(str(a_celda(valor))), estilo)

    datos = [[celda(c, estilo_encabezado) for c in documento.columnas]]
    datos += [[celda(v) for v in fila] for fila in documento.filas]
    if not documento.filas:
        datos.append([celda("Sin registros")] + [celda("") for _ in documento.columnas[1:]])

    # Ancho de cada columna proporcional a su contenido (con mínimo y máximo).
    ancho_util = tamano[0] - 2 * margen
    pesos = []
    for indice, columna in enumerate(documento.columnas):
        largos = [len(str(columna))] + [len(str(a_celda(f[indice]))) for f in documento.filas[:200]]
        pesos.append(min(max(max(largos), 4), 40))
    suma = sum(pesos) or 1
    anchos = [ancho_util * peso / suma for peso in pesos]

    tabla = LongTable(datos, colWidths=anchos, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B0B7C3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F9")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    historia.append(tabla)

    doc.build(historia, canvasmaker=LienzoNumerado)
    return salida.getvalue()


def usuario_exportador(usuario):
    """Texto del usuario que genera la exportación: "nombre (rol)"."""
    from apps.audit.registro import rol_principal

    if usuario is None or not getattr(usuario, "is_authenticated", False):
        return ""
    rol = rol_principal(usuario)
    return f"{usuario.get_username()} ({rol})" if rol else usuario.get_username()

"""
CSV / Excel / PDF export endpoints.

Two exports are exposed:
  * ReporteExportView       -> ReporteFinanciero rows (CSV, Excel o PDF con
                               el formato común de api.exportacion), honouring
                               the same filters as ReporteFinancieroViewSet
                               (empresa, sector, gestion, trimestre,
                               estado_procesamiento). Cada exportación queda
                               en la bitácora (EXPORTACION).
  * DashboardExportView     -> the aggregated dashboard summary, reusing
                               api.views.dashboard.build_dashboard_payload().

CSV output is prefixed with a UTF-8 BOM so Excel renders Spanish accents
correctly on Windows.
"""
import csv

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.exportacion import DocumentoExportacion, normalizar_formato, respuesta_exportacion, usuario_exportador
from api.views.dashboard import build_dashboard_payload
from apps.audit.registro import registrar_exportacion
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from core.permissions import ADMINISTRADOR, tiene_rol

CSV_CONTENT_TYPE = "text/csv; charset=utf-8"
EXCEL_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
UTF8_BOM = "﻿"

FORMATOS_CSV = {"csv"}
FORMATOS_EXCEL = {"excel", "xlsx"}

TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"

REPORTE_COLUMNS = [
    "id_reporte",
    "empresa",
    "codigo_bbv",
    "sector",
    "gestion",
    "tipo_periodo",
    "trimestre",
    "fecha_publicacion",
    "fecha_descarga",
    "estado_procesamiento",
    "nombre_archivo",
    "tamano_archivo",
    "url_pdf",
    "created_at",
    "updated_at",
]

# Numeric query params accepted by the report export, mapped to the ORM field.
FILTROS_NUMERICOS = {
    "empresa": "empresa_id",
    "gestion": "gestion",
    "trimestre": "trimestre",
    "sector": "empresa__sector_id",
}


class ExportFilterError(Exception):
    """Raised when a query parameter cannot be interpreted."""


def _timestamp():
    return timezone.localtime().strftime(TIMESTAMP_FORMAT)


def _formato(request):
    return (request.query_params.get("formato") or "csv").strip().lower()


def _formato_no_soportado():
    return Response(
        {"error": "Formato no soportado. Use 'csv' o 'excel'."},
        status=status.HTTP_400_BAD_REQUEST,
    )


def _as_cell(valor):
    """Normalize a value into something both csv and openpyxl accept."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Si" if valor else "No"
    if isinstance(valor, (int, float, str)):
        return valor
    if isinstance(valor, (list, tuple)):
        return ", ".join(str(item) for item in valor)
    if hasattr(valor, "isoformat"):
        return valor.isoformat()
    return str(valor)


def _csv_response(filename, rows):
    """Build a CSV HttpResponse with a UTF-8 BOM and the given rows."""
    response = HttpResponse(content_type=CSV_CONTENT_TYPE)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write(UTF8_BOM)

    writer = csv.writer(response)
    for row in rows:
        writer.writerow([_as_cell(valor) for valor in row])

    return response


def _autosize(worksheet):
    """Give every column a readable width based on its longest value."""
    for indice, columna in enumerate(worksheet.columns, start=1):
        ancho = max((len(str(celda.value or "")) for celda in columna), default=0)
        worksheet.column_dimensions[get_column_letter(indice)].width = min(ancho + 2, 50)


def _excel_response(filename, sheets):
    """
    Build an Excel HttpResponse.

    `sheets` is a list of (title, rows) tuples; each row is an iterable of values.
    """
    workbook = Workbook()
    workbook.remove(workbook.active)

    for titulo, rows in sheets:
        worksheet = workbook.create_sheet(title=titulo[:31])
        for row in rows:
            worksheet.append([_as_cell(valor) for valor in row])
        _autosize(worksheet)

    response = HttpResponse(content_type=EXCEL_CONTENT_TYPE)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    workbook.save(response)
    return response


def build_reporte_queryset(query_params):
    """
    Apply the same filters as ReporteFinancieroViewSet.filterset_fields.

    `estado` is accepted as an alias of `estado_procesamiento`.
    """
    filtros = {}

    for parametro, campo in FILTROS_NUMERICOS.items():
        valor = query_params.get(parametro)
        if valor in (None, ""):
            continue
        try:
            filtros[campo] = int(valor)
        except (TypeError, ValueError):
            raise ExportFilterError(
                f"El parametro '{parametro}' debe ser un numero entero."
            )

    estado = query_params.get("estado_procesamiento") or query_params.get("estado")
    if estado:
        filtros["estado_procesamiento"] = estado

    return (
        ReporteFinanciero.objects.filter(**filtros)
        .select_related("empresa", "empresa__sector")
        .order_by("-created_at")
    )


def reporte_rows(queryset):
    """Yield the header row followed by one row per report."""
    yield REPORTE_COLUMNS

    for reporte in queryset:
        empresa = reporte.empresa
        yield [
            reporte.id_reporte,
            empresa.nombre if empresa else "",
            empresa.codigo_bbv if empresa else "",
            empresa.sector.nombre if empresa and empresa.sector else "",
            reporte.gestion,
            reporte.tipo_periodo,
            reporte.trimestre,
            reporte.fecha_publicacion,
            reporte.fecha_descarga,
            reporte.estado_procesamiento,
            reporte.nombre_archivo,
            reporte.tamano_archivo,
            reporte.url_pdf,
            reporte.created_at,
            reporte.updated_at,
        ]


def dashboard_sheets(payload):
    """Split the dashboard payload into (title, rows) blocks shared by CSV and Excel."""
    indicadores = [
        ("indicador", "valor"),
        ("total_empresas", payload["total_empresas"]),
        ("empresas_activas", payload["empresas_activas"]),
        ("total_sectores", payload["total_sectores"]),
        ("total_reportes", payload["total_reportes"]),
        ("total_usuarios", payload["total_usuarios"]),
        ("empresas_procesadas", payload["empresas_procesadas"]),
        ("reportes_procesados", payload["reportes_procesados"]),
        ("reportes_con_error", payload["reportes_con_error"]),
        ("reportes_no_publicados_bbv", payload["reportes_no_publicados_bbv"]),
        ("reportes_pendientes", payload["reportes_pendientes"]),
        ("reportes_en_revision", payload["reportes_en_revision"]),
    ]

    ultimos_reportes = [("empresa", "gestion", "trimestre", "estado", "actualizado")]
    ultimos_reportes += [
        (
            item["empresa_nombre"],
            item["gestion"],
            item["trimestre"],
            item["estado_procesamiento"],
            item["updated_at"],
        )
        for item in payload["ultimos_reportes"]
    ]

    empresas_por_sector = [("sector", "empresas")]
    empresas_por_sector += [
        (item["sector_nombre"], item["count"]) for item in payload["empresas_por_sector"]
    ]

    reportes_por_estado = [("estado", "cantidad")]
    reportes_por_estado += [
        (item["estado"], item["count"]) for item in payload["reportes_por_estado"]
    ]

    ultimos_usuarios = [("nombre", "email", "grupos", "activo", "creado")]
    ultimos_usuarios += [
        (
            item["nombre"],
            item["email"],
            item["group_names"],
            item["activo"],
            item["created_at"],
        )
        for item in payload["ultimos_usuarios"]
    ]

    actividad = [("fecha", "dia_semana", "procesados", "errores")]
    actividad += [
        (item["fecha"], item["dia_semana"], item["procesados"], item["errores"])
        for item in payload["actividad_7_dias"]
    ]

    return [
        ("Indicadores", indicadores),
        ("Ultimos reportes", ultimos_reportes),
        ("Empresas por sector", empresas_por_sector),
        ("Reportes por estado", reportes_por_estado),
        ("Ultimos usuarios", ultimos_usuarios),
        ("Actividad 7 dias", actividad),
    ]


def filtros_legibles(query_params):
    """Filtros aplicados a la exportación de reportes, con nombres legibles."""
    filtros = {}
    empresa = query_params.get("empresa")
    if empresa:
        nombre = Empresa.objects.filter(pk=empresa).values_list("nombre", flat=True).first()
        filtros["Empresa"] = nombre or empresa
    sector = query_params.get("sector")
    if sector:
        nombre = SectorEmpresa.objects.filter(pk=sector).values_list("nombre", flat=True).first()
        filtros["Sector"] = nombre or sector
    if query_params.get("gestion"):
        filtros["Gestión"] = query_params.get("gestion")
    if query_params.get("trimestre"):
        filtros["Trimestre"] = query_params.get("trimestre")
    estado = query_params.get("estado_procesamiento") or query_params.get("estado")
    if estado:
        filtros["Estado"] = estado
    return filtros


class ReporteExportView(APIView):
    """Export ReporteFinanciero rows as CSV, Excel or PDF."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        formato = normalizar_formato(request.query_params.get("formato"))
        if formato is None:
            return Response(
                {"error": "Formato no soportado. Use 'csv', 'excel' o 'pdf'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            queryset = build_reporte_queryset(request.query_params)
            filtros = filtros_legibles(request.query_params)
        except (ExportFilterError, ValueError) as exc:
            mensaje = str(exc) if isinstance(exc, ExportFilterError) else "Filtro inválido."
            return Response({"error": mensaje}, status=status.HTTP_400_BAD_REQUEST)

        rows = list(reporte_rows(queryset))
        documento = DocumentoExportacion(
            titulo="Reportes financieros",
            nombre_base="reportes_financieros",
            columnas=rows[0],
            filas=rows[1:],
            usuario=usuario_exportador(request.user),
            filtros=filtros,
            titulo_hoja="Reportes",
        )
        respuesta = respuesta_exportacion(documento, formato)
        registrar_exportacion(
            request, ReporteFinanciero._meta.db_table, formato, filtros, documento.total,
            f"Exportación de reportes financieros en {formato.upper()} ({documento.total} registros).",
        )
        return respuesta


ETIQUETAS_INDICADORES_DASHBOARD = {
    "total_empresas": "Empresas registradas",
    "empresas_activas": "Empresas activas",
    "total_sectores": "Sectores activos",
    "total_reportes": "Reportes totales",
    "total_usuarios": "Usuarios",
    "empresas_procesadas": "Empresas con reportes procesados",
    "reportes_procesados": "Reportes procesados",
    "reportes_con_error": "Reportes con error",
    "reportes_no_publicados_bbv": "No publicados por la BBV",
    "reportes_pendientes": "Reportes pendientes",
    "reportes_en_revision": "Reportes en revisión",
}

ETIQUETAS_ESTADO_REPORTE = {
    "PROCESADO": "Procesado",
    "ERROR": "Error",
    "PENDIENTE": "Pendiente",
    "DESCARGADO": "Descargado",
    "REVISION": "Revisión",
    "NO_PUBLICADO_BBV": "No publicado por la BBV",
}


def documento_dashboard_pdf(payload, usuario):
    """Resumen del dashboard como tabla de tres columnas para el PDF."""
    filas = [
        ("Indicadores", ETIQUETAS_INDICADORES_DASHBOARD[clave], payload[clave])
        for clave in ETIQUETAS_INDICADORES_DASHBOARD
    ]
    filas += [
        ("Reportes por estado", ETIQUETAS_ESTADO_REPORTE.get(item["estado"], item["estado"]), item["count"])
        for item in payload["reportes_por_estado"]
    ]
    filas += [
        ("Empresas por sector", item["sector_nombre"], item["count"])
        for item in payload["empresas_por_sector"]
    ]
    return DocumentoExportacion(
        titulo="Resumen del panel de control",
        nombre_base="resumen_dashboard",
        columnas=["Sección", "Concepto", "Valor"],
        filas=filas,
        usuario=usuario,
        titulo_hoja="Resumen",
    )


class DashboardExportView(APIView):
    """Exporta el resumen agregado del dashboard en CSV, Excel o PDF."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        formato = _formato(request)

        if formato not in FORMATOS_CSV | FORMATOS_EXCEL | {"pdf"}:
            return Response(
                {"error": "Formato no soportado. Use 'csv', 'excel' o 'pdf'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = build_dashboard_payload(mostrar_emails=tiene_rol(request.user, ADMINISTRADOR))
        if formato == "pdf":
            documento = documento_dashboard_pdf(payload, usuario_exportador(request.user))
            registrar_exportacion(request, "dashboard", "pdf", {}, None, "Exportación del resumen del dashboard.")
            return respuesta_exportacion(documento, "pdf")

        sheets = dashboard_sheets(payload)
        base = f"resumen_dashboard_{_timestamp()}"
        registrar_exportacion(
            request, "dashboard", "excel" if formato in FORMATOS_EXCEL else "csv", {}, None,
            "Exportación del resumen del dashboard.",
        )

        if formato in FORMATOS_EXCEL:
            return _excel_response(f"{base}.xlsx", sheets)

        # CSV keeps every block in a single file, separated by a titled row.
        rows = []
        for titulo, bloque in sheets:
            rows.append([titulo])
            rows.extend(bloque)
            rows.append([])

        return _csv_response(f"{base}.csv", rows)

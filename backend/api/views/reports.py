"""
CSV / Excel export endpoints.

Two exports are exposed:
  * ReporteExportView       -> ReporteFinanciero rows, honouring the same
                               filters as ReporteFinancieroViewSet
                               (empresa, sector, gestion, trimestre,
                               estado_procesamiento).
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

from api.views.dashboard import build_dashboard_payload
from apps.financials.models import ReporteFinanciero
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
        ("total_sectores", payload["total_sectores"]),
        ("total_reportes", payload["total_reportes"]),
        ("total_usuarios", payload["total_usuarios"]),
        ("empresas_procesadas", payload["empresas_procesadas"]),
        ("reportes_procesados", payload["reportes_procesados"]),
        ("reportes_con_error", payload["reportes_con_error"]),
        ("reportes_pendientes", payload["reportes_pendientes"]),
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


class ReporteExportView(APIView):
    """Export ReporteFinanciero rows as CSV or Excel."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        formato = _formato(request)

        if formato not in FORMATOS_CSV | FORMATOS_EXCEL:
            return _formato_no_soportado()

        try:
            queryset = build_reporte_queryset(request.query_params)
        except ExportFilterError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        rows = list(reporte_rows(queryset))
        base = f"reportes_financieros_{_timestamp()}"

        if formato in FORMATOS_CSV:
            return _csv_response(f"{base}.csv", rows)

        return _excel_response(f"{base}.xlsx", [("Reportes", rows)])


class DashboardExportView(APIView):
    """Export the aggregated dashboard summary as CSV or Excel."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        formato = _formato(request)

        if formato not in FORMATOS_CSV | FORMATOS_EXCEL:
            return _formato_no_soportado()

        sheets = dashboard_sheets(
            build_dashboard_payload(mostrar_emails=tiene_rol(request.user, ADMINISTRADOR))
        )
        base = f"resumen_dashboard_{_timestamp()}"

        if formato in FORMATOS_EXCEL:
            return _excel_response(f"{base}.xlsx", sheets)

        # CSV keeps every block in a single file, separated by a titled row.
        rows = []
        for titulo, bloque in sheets:
            rows.append([titulo])
            rows.extend(bloque)
            rows.append([])

        return _csv_response(f"{base}.csv", rows)

"""Tests for the CSV/Excel export endpoints of financial reports and the dashboard."""
import csv
import io

import pytest
from openpyxl import load_workbook
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from tests.claves_prueba import clave_segura

CSV_CONTENT_TYPE = "text/csv"
EXCEL_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
UTF8_BOM = "﻿"


@pytest.fixture
def usuario(db):
    return Usuario.objects.create_user(
        username="exportador",
        email="exportador@example.com",
        password=clave_segura(),
        nombre="Exportador",
    )


@pytest.fixture
def auth_client(usuario):
    client = APIClient()
    client.force_authenticate(user=usuario)
    return client


@pytest.fixture
def datos(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    empresa_a = Empresa.objects.create(
        nombre="Compañía Boliviana de Energía",
        codigo_bbv="CBE",
        sigla="CBE",
        sector=sector,
    )
    empresa_b = Empresa.objects.create(
        nombre="Industrias del Sur",
        codigo_bbv="IDS",
        sigla="IDS",
        sector=sector,
    )
    reporte_a = ReporteFinanciero.objects.create(
        empresa=empresa_a,
        gestion=2024,
        tipo_periodo="TRIMESTRAL",
        trimestre=1,
        url_pdf="https://example.com/a.pdf",
        estado_procesamiento="PROCESADO",
    )
    reporte_b = ReporteFinanciero.objects.create(
        empresa=empresa_b,
        gestion=2023,
        tipo_periodo="TRIMESTRAL",
        trimestre=4,
        url_pdf="https://example.com/b.pdf",
        estado_procesamiento="ERROR",
    )
    return {
        "sector": sector,
        "empresa_a": empresa_a,
        "empresa_b": empresa_b,
        "reporte_a": reporte_a,
        "reporte_b": reporte_b,
    }


def leer_csv(response):
    texto = response.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(texto)))


@pytest.mark.django_db
class TestReporteExport:

    def test_requires_authentication(self, datos):
        response = APIClient().get(reverse("reports-export"))
        assert response.status_code in (401, 403)

    def test_defaults_to_csv(self, auth_client, datos):
        response = auth_client.get(reverse("reports-export"))

        assert response.status_code == 200
        assert CSV_CONTENT_TYPE in response["Content-Type"]

    def test_csv_starts_with_utf8_bom(self, auth_client, datos):
        response = auth_client.get(reverse("reports-export"), {"formato": "csv"})

        assert response.content.decode("utf-8").startswith(UTF8_BOM)

    def test_csv_contains_header_and_all_rows(self, auth_client, datos):
        response = auth_client.get(reverse("reports-export"), {"formato": "csv"})

        filas = leer_csv(response)
        assert filas[0][0] == "id_reporte"
        assert "empresa" in filas[0]
        assert len(filas) == 3

    def test_csv_preserves_spanish_accents(self, auth_client, datos):
        response = auth_client.get(reverse("reports-export"), {"formato": "csv"})

        assert "Compañía Boliviana de Energía" in response.content.decode("utf-8-sig")

    def test_content_disposition_has_timestamped_filename(self, auth_client, datos):
        response = auth_client.get(reverse("reports-export"), {"formato": "csv"})

        disposition = response["Content-Disposition"]
        assert disposition.startswith("attachment;")
        assert "reportes_financieros_" in disposition
        assert disposition.rstrip('"').endswith(".csv")

    def test_filter_by_empresa(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export"),
            {"formato": "csv", "empresa": datos["empresa_a"].id_empresa},
        )

        filas = leer_csv(response)
        assert len(filas) == 2
        assert datos["empresa_a"].nombre in filas[1]

    def test_filter_by_gestion_and_trimestre(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export"),
            {"formato": "csv", "gestion": 2023, "trimestre": 4},
        )

        filas = leer_csv(response)
        assert len(filas) == 2
        assert datos["empresa_b"].nombre in filas[1]

    def test_filter_by_estado_procesamiento(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export"),
            {"formato": "csv", "estado_procesamiento": "ERROR"},
        )

        filas = leer_csv(response)
        assert len(filas) == 2
        assert "ERROR" in filas[1]

    def test_estado_alias_is_accepted(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export"), {"formato": "csv", "estado": "PROCESADO"}
        )

        filas = leer_csv(response)
        assert len(filas) == 2
        assert "PROCESADO" in filas[1]

    def test_invalid_numeric_filter_returns_400(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export"), {"formato": "csv", "gestion": "abc"}
        )

        assert response.status_code == 400

    def test_unsupported_format_returns_400(self, auth_client, datos):
        # PDF ya está soportado; "docx" no.
        response = auth_client.get(reverse("reports-export"), {"formato": "docx"})

        assert response.status_code == 400

    def test_excel_export_returns_workbook(self, auth_client, datos):
        response = auth_client.get(reverse("reports-export"), {"formato": "excel"})

        assert response.status_code == 200
        assert response["Content-Type"] == EXCEL_CONTENT_TYPE
        assert "reportes_financieros_" in response["Content-Disposition"]

        libro = load_workbook(io.BytesIO(response.content))
        hoja = libro.active
        filas = list(hoja.iter_rows(values_only=True))
        assert filas[0][0] == "id_reporte"
        assert len(filas) == 3

    def test_excel_respects_filters(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export"),
            {"formato": "excel", "empresa": datos["empresa_b"].id_empresa},
        )

        libro = load_workbook(io.BytesIO(response.content))
        filas = list(libro.active.iter_rows(values_only=True))
        assert len(filas) == 2
        assert datos["empresa_b"].nombre in filas[1]


@pytest.mark.django_db
class TestDashboardExport:

    def test_requires_authentication(self, datos):
        response = APIClient().get(reverse("reports-export-dashboard"))
        assert response.status_code in (401, 403)

    def test_csv_export_includes_kpi_values(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export-dashboard"), {"formato": "csv"}
        )

        assert response.status_code == 200
        assert CSV_CONTENT_TYPE in response["Content-Type"]
        texto = response.content.decode("utf-8")
        assert texto.startswith(UTF8_BOM)
        assert "total_empresas" in texto
        assert "resumen_dashboard_" in response["Content-Disposition"]

    def test_excel_export_has_named_sheets(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export-dashboard"), {"formato": "excel"}
        )

        assert response.status_code == 200
        libro = load_workbook(io.BytesIO(response.content))
        assert "Indicadores" in libro.sheetnames
        assert "Ultimos reportes" in libro.sheetnames

    def test_unsupported_format_returns_400(self, auth_client, datos):
        response = auth_client.get(
            reverse("reports-export-dashboard"), {"formato": "docx"}
        )
        assert response.status_code == 400

"""Cifras reales del dashboard: empresas activas frente a registradas, reportes
en revisión y exportación del resumen en PDF."""
import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa


def _cliente(rol):
    usuario = Usuario.objects.create_user(username=f"dash_{rol.lower()}", email=f"dash_{rol.lower()}@ejemplo.com")
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


@pytest.fixture
def datos(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    activa = Empresa.objects.create(nombre="Activa SA", codigo_bbv="ACT", sector=sector, activa=True)
    Empresa.objects.create(nombre="Inactiva SA", codigo_bbv="INA", sector=sector, activa=False)
    for trimestre, estado in [(1, "PROCESADO"), (2, "REVISION"), (3, "ERROR")]:
        ReporteFinanciero.objects.create(
            empresa=activa, gestion=2026, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
            url_pdf=f"https://ejemplo.com/{trimestre}.pdf", estado_procesamiento=estado,
        )


@pytest.mark.django_db
class TestCifrasDashboard:
    def test_distingue_empresas_activas_de_registradas(self, datos):
        cuerpo = _cliente("Administrador").get("/api/dashboard/").json()
        assert cuerpo["total_empresas"] == 2
        assert cuerpo["empresas_activas"] == 1

    def test_cuenta_reportes_en_revision(self, datos):
        cuerpo = _cliente("Auditor").get("/api/dashboard/").json()
        assert cuerpo["reportes_en_revision"] == 1
        assert cuerpo["reportes_procesados"] == 1
        assert cuerpo["reportes_con_error"] == 1
        assert cuerpo["total_reportes"] == 3


@pytest.mark.django_db
class TestExportacionDashboardPdf:
    def test_exporta_el_resumen_en_pdf(self, datos):
        respuesta = _cliente("Administrador").get("/api/reports/export/dashboard/", {"formato": "pdf"})
        assert respuesta.status_code == 200
        assert respuesta["Content-Type"] == "application/pdf"
        assert respuesta.content.startswith(b"%PDF")

    def test_sigue_rechazando_formatos_desconocidos(self, datos):
        respuesta = _cliente("Administrador").get("/api/reports/export/dashboard/", {"formato": "doc"})
        assert respuesta.status_code == 400

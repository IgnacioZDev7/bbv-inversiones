"""Campana de notificaciones: cada rol ve solo sus eventos."""
from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from apps.processing.models import ProcesoCarga

URL = "/api/notificaciones/"


def _cliente(rol):
    usuario = Usuario.objects.create_user(username=f"noti_{rol.lower()}", email=f"noti_{rol.lower()}@ejemplo.com")
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


def _tipos(cliente):
    respuesta = cliente.get(URL)
    assert respuesta.status_code == 200
    return [n["tipo"] for n in respuesta.json()["notificaciones"]]


@pytest.fixture
def escenario(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    empresa = Empresa.objects.create(nombre="Empresa Notificada", codigo_bbv="NOT", sector=sector)
    revision = ReporteFinanciero.objects.create(
        empresa=empresa, gestion=2026, trimestre=2, tipo_periodo="TRIMESTRAL",
        url_pdf="https://ejemplo.com/a.pdf", estado_procesamiento="REVISION", datos_extraidos_json={},
    )
    procesado = ReporteFinanciero.objects.create(
        empresa=empresa, gestion=2026, trimestre=1, tipo_periodo="TRIMESTRAL",
        url_pdf="https://ejemplo.com/b.pdf", estado_procesamiento="PROCESADO", datos_extraidos_json={},
    )
    ahora = timezone.now()
    ProcesoCarga.objects.create(empresa=empresa, reporte=procesado, tipo_proceso="carga_completa",
                                estado="exitoso", fecha_fin=ahora)
    ProcesoCarga.objects.create(empresa=empresa, reporte=revision, tipo_proceso="carga_completa",
                                estado="fallido", fecha_fin=ahora)
    # Fuera de la ventana de 7 días: no aparece.
    ProcesoCarga.objects.create(empresa=empresa, reporte=procesado, tipo_proceso="carga_completa",
                                estado="exitoso", fecha_fin=ahora - timedelta(days=30))
    BitacoraSistema.objects.create(accion="RESPALDO_GENERADO", tabla="respaldo", descripcion="Respaldo completo")
    BitacoraSistema.objects.create(accion="ACCESO_DENEGADO", tabla="api", descripcion="GET /api/usuarios/")
    return {"revision": revision}


class TestNotificacionesPorRol:
    def test_sin_sesion_responde_401(self, db):
        assert APIClient().get(URL).status_code == 401

    def test_administrador_ve_todo(self, escenario):
        tipos = _tipos(_cliente("Administrador"))
        assert tipos.count("pipeline") == 2
        assert {"revision", "respaldo", "acceso_denegado"} <= set(tipos)

    def test_analista_ve_pipeline_y_revision_sin_seguridad(self, escenario):
        tipos = set(_tipos(_cliente("Analista")))
        assert tipos == {"pipeline", "revision"}

    def test_auditor_ve_revision_y_seguridad_sin_pipeline(self, escenario):
        tipos = set(_tipos(_cliente("Auditor")))
        assert tipos == {"revision", "respaldo", "acceso_denegado"}

    def test_inversionista_solo_ve_cargas_exitosas(self, escenario):
        respuesta = _cliente("Inversionista").get(URL).json()["notificaciones"]
        assert [n["tipo"] for n in respuesta] == ["pipeline"]
        assert respuesta[0]["nivel"] == "success"
        assert respuesta[0]["enlace"].startswith("/company/")

    def test_revision_enlaza_a_la_cola_y_cuenta_pendientes(self, escenario):
        notis = _cliente("Analista").get(URL).json()["notificaciones"]
        revision = next(n for n in notis if n["tipo"] == "revision")
        assert revision["enlace"] == "/reportes/revision"
        assert revision["mensaje"].startswith("1 reporte ")

    def test_pipeline_de_reporte_en_revision_enlaza_a_su_revision(self, escenario):
        notis = _cliente("Analista").get(URL).json()["notificaciones"]
        enlaces = {n["enlace"] for n in notis if n["tipo"] == "pipeline"}
        assert f"/reportes/{escenario['revision'].pk}/revision" in enlaces

    def test_sin_eventos_lista_vacia(self, db):
        assert _tipos(_cliente("Administrador")) == []

"""Gráficas del panel principal por rol: auditoría, análisis y mercado."""
import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa

URL = "/api/dashboard/paneles/"
CUADRADO = {
    "total_activo_corriente": 600.0, "total_activo_no_corriente": 400.0, "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0, "total_pasivo_no_corriente": 100.0, "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}
# Activo menor que pasivo + patrimonio: hallazgo de ecuación contable.
DESCUADRADO = {**CUADRADO, "total_activo": 500.0}


def _cliente(rol):
    usuario = Usuario.objects.create_user(username=f"pan_{rol.lower()}", email=f"pan_{rol.lower()}@ejemplo.com")
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


def _reporte(empresa, gestion, trimestre, estado, totales=None):
    return ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
        url_pdf=f"https://ejemplo.com/{empresa.pk}{gestion}{trimestre}.pdf", estado_procesamiento=estado,
        datos_extraidos_json=totales or {},
    )


@pytest.fixture
def escenario(db):
    industrial = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    comercio = SectorEmpresa.objects.create(nombre="Comercio", activo=True)
    a = Empresa.objects.create(nombre="Alfa", codigo_bbv="ALF", sector=industrial)
    b = Empresa.objects.create(nombre="Beta", codigo_bbv="BET", sector=industrial)
    Empresa.objects.create(nombre="Gama", codigo_bbv="GAM", sector=comercio)
    _reporte(a, 2025, 4, "PROCESADO", CUADRADO)
    _reporte(a, 2026, 1, "PROCESADO", DESCUADRADO)
    _reporte(b, 2026, 1, "ERROR")
    for _ in range(3):
        BitacoraSistema.objects.create(accion="CONSULTA", tabla=Empresa._meta.db_table, id_registro=str(b.pk),
                                       usuario_nombre="analista")
    BitacoraSistema.objects.create(accion="CONSULTA", tabla=Empresa._meta.db_table, id_registro=str(a.pk))
    return {"alfa": a, "beta": b}


class TestSeccionesPorRol:
    @pytest.mark.parametrize("rol, secciones", [
        ("Administrador", {"mercado", "auditoria", "analisis"}),
        ("Analista", {"mercado", "analisis"}),
        ("Auditor", {"mercado", "auditoria"}),
        ("Inversionista", {"mercado"}),
    ])
    def test_cada_rol_recibe_sus_secciones(self, escenario, rol, secciones):
        assert set(_cliente(rol).get(URL).json()) == secciones

    def test_sin_sesion_responde_401(self, db):
        assert APIClient().get(URL).status_code == 401


class TestAuditoria:
    def test_errores_y_hallazgos_por_trimestre(self, escenario):
        serie = _cliente("Auditor").get(URL).json()["auditoria"]["hallazgos_por_trimestre"]
        t1 = next(p for p in serie if p["periodo"] == "2026-T1")
        assert t1["errores"] == 1
        assert t1["hallazgos"] >= 1

    def test_hallazgos_por_tipo_y_actividad(self, escenario):
        auditoria = _cliente("Auditor").get(URL).json()["auditoria"]
        assert any(h["tipo"] == "ECUACION_CONTABLE" for h in auditoria["hallazgos_por_tipo"])
        assert len(auditoria["actividad_por_dia"]) == 30
        assert sum(d["eventos"] for d in auditoria["actividad_por_dia"]) >= 4
        usuarios = {u["usuario"]: u["eventos"] for u in auditoria["actividad_por_usuario"]}
        assert usuarios["analista"] == 3


class TestAnalisis:
    def test_cobertura_por_sector(self, escenario):
        cobertura = _cliente("Analista").get(URL).json()["analisis"]["cobertura_por_sector"]
        assert cobertura == [
            {"sector": "Comercio", "empresas": 1, "con_datos": 0},
            {"sector": "Industrial", "empresas": 2, "con_datos": 1},
        ]

    def test_procesados_por_trimestre_y_mas_consultadas(self, escenario):
        analisis = _cliente("Analista").get(URL).json()["analisis"]
        assert analisis["procesados_por_trimestre"] == [
            {"periodo": "2025-T4", "cantidad": 1}, {"periodo": "2026-T1", "cantidad": 1},
        ]
        assert [e["codigo_bbv"] for e in analisis["mas_consultadas"]] == ["BET", "ALF"]


class TestMercado:
    def test_resumen_por_sector_usa_el_ultimo_reporte(self, escenario):
        sectores = {s["sector"]: s for s in _cliente("Inversionista").get(URL).json()["mercado"]["por_sector"]}
        industrial = sectores["Industrial"]
        assert (industrial["empresas"], industrial["con_datos"]) == (2, 1)
        # Último reporte de Alfa: pasivo 400 / activo 500.
        assert industrial["endeudamiento_mediana"] == pytest.approx(0.8)
        assert industrial["liquidez_mediana"] == pytest.approx(2.0)
        assert sectores["Comercio"]["endeudamiento_mediana"] is None

"""Revisión humana de reportes: detalle, cola, aceptar, corregir, aplicar la
sugerencia de signo y rechazar. Cada acción queda en la bitácora."""
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.analytics.models import IndicadorFinanciero
from apps.audit.models import BitacoraSistema
from apps.financials.models import CuentaReporte, Empresa, ReporteFinanciero, SectorEmpresa

CUADRADO = {
    "total_activo_corriente": 600.0,
    "total_activo_no_corriente": 400.0,
    "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0,
    "total_pasivo_no_corriente": 100.0,
    "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}
# Como MSC 2025-T3: pasivo y patrimonio con signo menos.
SIGNO_INVERTIDO = {
    **CUADRADO,
    "total_pasivo_corriente": -300.0,
    "total_pasivo_no_corriente": -100.0,
    "total_pasivo": -400.0,
    "total_patrimonio": -600.0,
}
SUGERENCIA = {
    "descripcion": "Si se invierte el signo del pasivo y del patrimonio, se cumple la ecuación.",
    "valores_sugeridos": {
        "total_pasivo_corriente": 300.0,
        "total_pasivo_no_corriente": 100.0,
        "total_pasivo": 400.0,
        "total_patrimonio": 600.0,
    },
}


def _cliente(rol):
    usuario = Usuario.objects.create_user(username=f"rev_{rol.lower()}", email=f"rev_{rol.lower()}@ejemplo.com")
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    return Empresa.objects.create(nombre="Empresa Revisión", codigo_bbv="REV", sector=sector)


def _reporte(empresa, totales, estado="PROCESADO", trimestre=3, gestion=2025, sugerencias=None):
    datos = {**totales, "observaciones": []}
    if sugerencias:
        datos["sugerencias"] = sugerencias
    reporte = ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
        url_pdf=f"https://ejemplo.com/{gestion}{trimestre}.pdf", estado_procesamiento=estado,
        datos_extraidos_json=datos,
        mensaje_error="Reporte en revisión: pasivo negativo." if estado == "REVISION" else None,
    )
    CuentaReporte.objects.create(reporte=reporte, codigo="1010000", nombre="Disponibilidades", valor=Decimal("100"))
    CuentaReporte.objects.create(
        reporte=reporte, codigo="2010000", nombre="Deudas comerciales",
        valor=Decimal("-50") if estado == "REVISION" else Decimal("50"),
    )
    return reporte


def _url(reporte, accion=""):
    return f"/api/reportes/{reporte.pk}/revision/{accion + '/' if accion else ''}"


@pytest.mark.django_db
class TestDetalleYCola:
    def test_detalle_trae_cuentas_ecuacion_y_hallazgos(self, empresa):
        reporte = _reporte(empresa, SIGNO_INVERTIDO, estado="REVISION", sugerencias=[SUGERENCIA])
        cuerpo = _cliente("Analista").get(_url(reporte)).json()
        assert cuerpo["estado_procesamiento"] == "REVISION"
        assert len(cuerpo["cuentas"]) == 2
        assert cuerpo["ecuacion"]["cuadra"] is False
        assert cuerpo["sugerencias"][0]["valores_sugeridos"]["total_pasivo"] == 400.0
        assert any(h["tipo"] == "ECUACION_CONTABLE" for h in cuerpo["hallazgos"])

    def test_variacion_atipica_frente_al_trimestre_anterior(self, empresa):
        _reporte(empresa, CUADRADO, trimestre=2)
        doble = {campo: valor * 2 for campo, valor in CUADRADO.items()}
        reporte = _reporte(empresa, doble, trimestre=3)
        cuerpo = _cliente("Analista").get(_url(reporte)).json()
        assert any(h["tipo"] == "VARIACION_ATIPICA" for h in cuerpo["hallazgos"])

    def test_cola_incluye_en_revision_y_excluye_los_limpios(self, empresa):
        en_revision = _reporte(empresa, SIGNO_INVERTIDO, estado="REVISION", trimestre=3)
        limpio = _reporte(empresa, CUADRADO, trimestre=2)
        cola = _cliente("Administrador").get("/api/reportes/pendientes_revision/").json()
        ids = [r["id_reporte"] for r in cola]
        assert en_revision.pk in ids
        assert limpio.pk not in ids


@pytest.mark.django_db
class TestAcciones:
    def test_aceptar_un_reporte_cuadrado_lo_procesa_y_audita(self, empresa):
        doble = {campo: valor * 2 for campo, valor in CUADRADO.items()}
        _reporte(empresa, CUADRADO, trimestre=2)
        reporte = _reporte(empresa, doble, trimestre=3)
        respuesta = _cliente("Analista").post(_url(reporte, "aceptar"), {"comentario": "Variación real"}, format="json")
        assert respuesta.status_code == 200, respuesta.content
        reporte.refresh_from_db()
        assert reporte.revision_resultado == "ACEPTADO"
        assert reporte.revisado_por.username == "rev_analista"
        assert BitacoraSistema.objects.filter(accion="REVISION", id_registro=str(reporte.pk)).exists()
        cola = _cliente("Administrador").get("/api/reportes/pendientes_revision/").json()
        assert reporte.pk not in [r["id_reporte"] for r in cola]

    def test_no_acepta_un_reporte_descuadrado(self, empresa):
        reporte = _reporte(empresa, SIGNO_INVERTIDO, estado="REVISION", sugerencias=[SUGERENCIA])
        respuesta = _cliente("Analista").post(_url(reporte, "aceptar"), {}, format="json")
        assert respuesta.status_code == 400
        reporte.refresh_from_db()
        assert reporte.estado_procesamiento == "REVISION"

    def test_aplicar_sugerencia_invierte_totales_y_cuentas(self, empresa):
        reporte = _reporte(empresa, SIGNO_INVERTIDO, estado="REVISION", sugerencias=[SUGERENCIA])
        respuesta = _cliente("Administrador").post(_url(reporte, "aplicar_sugerencia"), {"indice": 0}, format="json")
        assert respuesta.status_code == 200, respuesta.content
        reporte.refresh_from_db()
        assert reporte.estado_procesamiento == "PROCESADO"
        assert reporte.datos_extraidos_json["total_pasivo"] == 400.0
        assert reporte.cuentas.get(codigo="2010000").valor == Decimal("50")
        assert reporte.cuentas.get(codigo="1010000").valor == Decimal("100")
        assert IndicadorFinanciero.objects.filter(reporte=reporte).exists()
        evento = BitacoraSistema.objects.filter(accion="REVISION", id_registro=str(reporte.pk)).latest("fecha")
        assert evento.valor_anterior["totales"]["total_pasivo"] == -400.0
        assert evento.valor_nuevo["totales"]["total_pasivo"] == 400.0

    def test_corregir_valida_la_ecuacion(self, empresa):
        reporte = _reporte(empresa, SIGNO_INVERTIDO, estado="REVISION")
        cliente = _cliente("Analista")
        mal = cliente.post(
            _url(reporte, "corregir"),
            {"totales": {"total_pasivo": 400.0}, "comentario": "Signo del PDF"},
            format="json",
        )
        assert mal.status_code == 400
        bien = cliente.post(
            _url(reporte, "corregir"),
            {
                "totales": {"total_pasivo": 400.0, "total_patrimonio": 600.0,
                            "total_pasivo_corriente": 300.0, "total_pasivo_no_corriente": 100.0},
                "cuentas": [{"id_cuenta": reporte.cuentas.get(codigo="2010000").pk, "valor": "50"}],
                "comentario": "Signo del PDF",
            },
            format="json",
        )
        assert bien.status_code == 200, bien.content
        reporte.refresh_from_db()
        assert reporte.revision_resultado == "CORREGIDO"
        evento = BitacoraSistema.objects.filter(accion="REVISION", id_registro=str(reporte.pk)).latest("fecha")
        assert evento.valor_nuevo["cambios_totales"]["total_pasivo"] == {"anterior": -400.0, "nuevo": 400.0}

    def test_corregir_rechaza_valores_no_numericos(self, empresa):
        reporte = _reporte(empresa, SIGNO_INVERTIDO, estado="REVISION")
        respuesta = _cliente("Analista").post(
            _url(reporte, "corregir"), {"totales": {"total_pasivo": "abc"}, "comentario": "x"}, format="json",
        )
        assert respuesta.status_code == 400

    def test_rechazar_exige_motivo_y_deja_error(self, empresa):
        reporte = _reporte(empresa, SIGNO_INVERTIDO, estado="REVISION")
        cliente = _cliente("Administrador")
        assert cliente.post(_url(reporte, "rechazar"), {"motivo": ""}, format="json").status_code == 400
        respuesta = cliente.post(_url(reporte, "rechazar"), {"motivo": "PDF ilegible"}, format="json")
        assert respuesta.status_code == 200
        reporte.refresh_from_db()
        assert reporte.estado_procesamiento == "ERROR"
        assert reporte.revision_resultado == "RECHAZADO"

    @pytest.mark.parametrize("rol", ["Auditor", "Inversionista"])
    def test_solo_administrador_y_analista_revisan(self, empresa, rol):
        reporte = _reporte(empresa, CUADRADO)
        respuesta = _cliente(rol).post(_url(reporte, "aceptar"), {}, format="json")
        assert respuesta.status_code == 403


@pytest.mark.django_db
class TestPdfDelReporte:
    def test_sirve_el_pdf_guardado(self, empresa, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path
        carpeta = tmp_path / "pdfs" / "REV" / "2025" / "Q3"
        carpeta.mkdir(parents=True)
        archivo = carpeta / "BG_REV.pdf"
        archivo.write_bytes(b"%PDF-1.4 prueba")
        reporte = _reporte(empresa, CUADRADO)
        reporte.ruta_archivo = str(archivo)
        reporte.save()
        respuesta = _cliente("Auditor").get(f"/api/reportes/{reporte.pk}/pdf/")
        assert respuesta.status_code == 200
        assert b"".join(respuesta.streaming_content).startswith(b"%PDF")

    def test_no_sirve_archivos_fuera_de_media(self, empresa, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path / "media"
        externo = tmp_path / "secreto.pdf"
        externo.write_bytes(b"%PDF-1.4 fuera")
        reporte = _reporte(empresa, CUADRADO)
        reporte.ruta_archivo = str(externo)
        reporte.save()
        assert _cliente("Analista").get(f"/api/reportes/{reporte.pk}/pdf/").status_code == 404

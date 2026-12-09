"""Validaciones de empresas, sectores y reportes, y filtro por sector.

Cubre los serializadores de api/serializers/financials.py, la validación de
parámetros de POST /api/empresas/{id}/actualizar-reportes/ y el filtro
`sector` de /api/reportes/ y /api/reports/export/.
"""
import csv
import io
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa

ANIO_ACTUAL = timezone.localdate().year


@pytest.fixture
def analista(db):
    usuario = Usuario.objects.create_user(
        username="analista_val",
        email="analista_val@example.com",
        password=None,
        nombre="Analista",
    )
    usuario.groups.set([Group.objects.get_or_create(name="Analista")[0]])
    return usuario


@pytest.fixture
def cliente(analista):
    c = APIClient()
    c.force_authenticate(user=analista)
    return c


@pytest.fixture
def datos(db):
    industrial = SectorEmpresa.objects.create(nombre="Industrial")
    bancario = SectorEmpresa.objects.create(nombre="Bancario")
    fabrica = Empresa.objects.create(nombre="Fábrica SA", codigo_bbv="FAB", sector=industrial)
    banco = Empresa.objects.create(nombre="Banco SA", codigo_bbv="BCO", sector=bancario)
    reporte_fabrica = ReporteFinanciero.objects.create(
        empresa=fabrica, gestion=2024, trimestre=1, tipo_periodo="TRIMESTRAL",
        url_pdf="https://x.bo/f.pdf",
    )
    reporte_banco = ReporteFinanciero.objects.create(
        empresa=banco, gestion=2024, trimestre=2, tipo_periodo="TRIMESTRAL",
        url_pdf="https://x.bo/b.pdf",
    )
    return {
        "industrial": industrial,
        "bancario": bancario,
        "fabrica": fabrica,
        "banco": banco,
        "reporte_fabrica": reporte_fabrica,
        "reporte_banco": reporte_banco,
    }


def _reporte(empresa, **extra):
    base = {
        "empresa": empresa.pk,
        "gestion": 2024,
        "trimestre": 3,
        "tipo_periodo": "TRIMESTRAL",
        "url_pdf": "https://x.bo/n.pdf",
    }
    base.update(extra)
    return base


@pytest.mark.django_db
class TestReporteFinanciero:

    @pytest.mark.parametrize("gestion", [1999, ANIO_ACTUAL + 1])
    def test_gestion_fuera_de_rango(self, cliente, datos, gestion):
        r = cliente.post("/api/reportes/", _reporte(datos["fabrica"], gestion=gestion), format="json")
        assert r.status_code == 400
        assert "gestion" in r.data

    @pytest.mark.parametrize("gestion", [2000, ANIO_ACTUAL])
    def test_gestion_en_los_limites(self, cliente, datos, gestion):
        r = cliente.post("/api/reportes/", _reporte(datos["fabrica"], gestion=gestion), format="json")
        assert r.status_code == 201

    @pytest.mark.parametrize("trimestre", [0, 5])
    def test_trimestre_fuera_de_rango(self, cliente, datos, trimestre):
        r = cliente.post("/api/reportes/", _reporte(datos["fabrica"], trimestre=trimestre), format="json")
        assert r.status_code == 400
        assert "trimestre" in r.data

    def test_trimestre_nulo_para_reporte_anual(self, cliente, datos):
        r = cliente.post(
            "/api/reportes/",
            _reporte(datos["fabrica"], trimestre=None, tipo_periodo="ANUAL"),
            format="json",
        )
        assert r.status_code == 201

    def test_campos_de_archivo_son_de_solo_lectura(self, cliente, datos):
        reporte = datos["reporte_fabrica"]
        r = cliente.patch(
            f"/api/reportes/{reporte.pk}/",
            {
                "ruta_archivo": "/etc/passwd",
                "hash_archivo": "falso",
                "nombre_archivo": "otro.pdf",
                "tamano_archivo": 1,
                "datos_extraidos_json": {"x": 1},
            },
            format="json",
        )
        assert r.status_code == 200
        reporte.refresh_from_db()
        assert reporte.ruta_archivo is None
        assert reporte.hash_archivo is None
        assert reporte.nombre_archivo is None
        assert reporte.tamano_archivo is None
        assert reporte.datos_extraidos_json is None


@pytest.mark.django_db
class TestSector:

    def test_nombre_obligatorio(self, cliente):
        r = cliente.post("/api/sectores/", {"nombre": "   "}, format="json")
        assert r.status_code == 400
        assert "nombre" in r.data

    def test_nombre_se_recorta(self, cliente):
        r = cliente.post("/api/sectores/", {"nombre": "  Minería  "}, format="json")
        assert r.status_code == 201
        assert r.data["nombre"] == "Minería"

    def test_nombre_unico_sin_distinguir_mayusculas(self, cliente, datos):
        r = cliente.post("/api/sectores/", {"nombre": "INDUSTRIAL"}, format="json")
        assert r.status_code == 400
        assert "nombre" in r.data

    def test_edicion_excluye_la_propia_instancia(self, cliente, datos):
        sector = datos["industrial"]
        r = cliente.patch(f"/api/sectores/{sector.pk}/", {"nombre": "industrial"}, format="json")
        assert r.status_code == 200

    def test_edicion_no_puede_tomar_el_nombre_de_otro(self, cliente, datos):
        sector = datos["industrial"]
        r = cliente.patch(f"/api/sectores/{sector.pk}/", {"nombre": "bancario"}, format="json")
        assert r.status_code == 400

    def test_nombre_demasiado_largo(self, cliente):
        r = cliente.post("/api/sectores/", {"nombre": "x" * 101}, format="json")
        assert r.status_code == 400


@pytest.mark.django_db
class TestEmpresa:

    def _empresa(self, datos, **extra):
        base = {"nombre": "Nueva SA", "codigo_bbv": "NSA", "sector": datos["industrial"].pk}
        base.update(extra)
        return base

    def test_codigo_bbv_se_normaliza(self, cliente, datos):
        r = cliente.post("/api/empresas/", self._empresa(datos, codigo_bbv=" nsa1 "), format="json")
        assert r.status_code == 201
        assert r.data["codigo_bbv"] == "NSA1"

    @pytest.mark.parametrize("codigo", ["", "N", "N S A", "NSA-1", "Ñ" * 3, "A" * 21])
    def test_codigo_bbv_invalido(self, cliente, datos, codigo):
        r = cliente.post("/api/empresas/", self._empresa(datos, codigo_bbv=codigo), format="json")
        assert r.status_code == 400
        assert "codigo_bbv" in r.data

    def test_codigo_bbv_unico_sin_distinguir_mayusculas(self, cliente, datos):
        r = cliente.post("/api/empresas/", self._empresa(datos, codigo_bbv="fab"), format="json")
        assert r.status_code == 400
        assert "codigo_bbv" in r.data

    def test_edicion_conserva_su_propio_codigo(self, cliente, datos):
        empresa = datos["fabrica"]
        r = cliente.patch(f"/api/empresas/{empresa.pk}/", {"codigo_bbv": "fab"}, format="json")
        assert r.status_code == 200

    def test_nombre_y_sector_obligatorios(self, cliente, datos):
        r = cliente.post("/api/empresas/", {"nombre": " ", "codigo_bbv": "XYZ"}, format="json")
        assert r.status_code == 400
        assert "nombre" in r.data
        assert "sector" in r.data

    def test_nombre_se_recorta(self, cliente, datos):
        r = cliente.post("/api/empresas/", self._empresa(datos, nombre="  Nueva SA  "), format="json")
        assert r.status_code == 201
        assert r.data["nombre"] == "Nueva SA"


@pytest.mark.django_db
class TestActualizarReportes:

    @pytest.fixture(autouse=True)
    def pipeline(self, monkeypatch):
        doble = mock.MagicMock()
        doble.return_value.procesar_reporte.return_value = {"success": True}
        monkeypatch.setattr("api.views.financials.FinancialPipeline", doble)
        return doble

    def _post(self, cliente, empresa, datos):
        return cliente.post(f"/api/empresas/{empresa.pk}/actualizar-reportes/", datos, format="json")

    @pytest.mark.parametrize(
        "parametros, campo",
        [
            ({"gestion": "abc", "trimestre": 1}, "gestion"),
            ({"gestion": 1990, "trimestre": 1}, "gestion"),
            ({"gestion": ANIO_ACTUAL + 1, "trimestre": 1}, "gestion"),
            ({"gestion": 2024, "trimestre": "x"}, "trimestre"),
            ({"gestion": 2024, "trimestre": 5}, "trimestre"),
            ({"gestion": 2024, "trimestre": 0}, "trimestre"),
        ],
    )
    def test_parametros_invalidos_responden_400(self, cliente, datos, pipeline, parametros, campo):
        r = self._post(cliente, datos["fabrica"], parametros)
        assert r.status_code == 400
        assert campo in r.data
        assert r.data["error"]
        pipeline.return_value.procesar_reporte.assert_not_called()

    def test_faltan_parametros(self, cliente, datos):
        r = self._post(cliente, datos["fabrica"], {"gestion": 2024})
        assert r.status_code == 400

    def test_parametros_validos(self, cliente, datos, pipeline):
        r = self._post(cliente, datos["fabrica"], {"gestion": "2024", "trimestre": "2"})
        assert r.status_code == 200
        pipeline.return_value.procesar_reporte.assert_called_once_with(datos["fabrica"], 2024, 2)

    def test_excepcion_no_expone_el_detalle(self, cliente, datos, pipeline):
        pipeline.return_value.procesar_reporte.side_effect = RuntimeError("clave secreta interna")
        r = self._post(cliente, datos["fabrica"], {"gestion": 2024, "trimestre": 2})
        assert r.status_code == 500
        assert "clave secreta" not in str(r.data)


@pytest.mark.django_db
class TestFiltroPorSector:

    def test_listado_filtra_por_sector(self, cliente, datos):
        r = cliente.get("/api/reportes/", {"sector": datos["bancario"].pk})
        assert r.status_code == 200
        ids = [item["id_reporte"] for item in r.data["results"]]
        assert ids == [datos["reporte_banco"].pk]

    def test_listado_sector_invalido(self, cliente, datos):
        r = cliente.get("/api/reportes/", {"sector": "abc"})
        assert r.status_code == 400

    def test_exportacion_filtra_por_sector(self, cliente, datos):
        r = cliente.get("/api/reports/export/", {"formato": "csv", "sector": datos["industrial"].pk})
        assert r.status_code == 200
        filas = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
        assert len(filas) == 2
        assert "Fábrica SA" in filas[1]

    def test_exportacion_combina_sector_y_trimestre(self, cliente, datos):
        r = cliente.get(
            "/api/reports/export/",
            {"formato": "csv", "sector": datos["industrial"].pk, "trimestre": 2},
        )
        filas = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
        assert len(filas) == 1  # solo el encabezado

    def test_exportacion_sector_invalido(self, cliente, datos):
        r = cliente.get("/api/reports/export/", {"formato": "csv", "sector": "abc"})
        assert r.status_code == 400

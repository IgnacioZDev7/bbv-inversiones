"""Respaldos: conteo por tabla, detalle por módulo y autor recuperado de la bitácora."""
import json

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.audit.services import create_backup, ruta_metadatos
from apps.financials.models import Empresa, SectorEmpresa


@pytest.fixture
def backups_dir(settings, tmp_path):
    directorio = tmp_path / "backups"
    directorio.mkdir()
    settings.BACKUPS_DIR = directorio
    return directorio


@pytest.fixture
def admin(db):
    usuario = Usuario.objects.create_user(username="admin_resp", email="admin_resp@ejemplo.com", nombre="Admin")
    usuario.groups.add(Group.objects.get_or_create(name="Administrador")[0])
    return usuario


def _cliente(usuario):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


@pytest.fixture
def datos(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    Empresa.objects.create(nombre="Alfa", codigo_bbv="ALF", sector=sector)
    Empresa.objects.create(nombre="Beta", codigo_bbv="BET", sector=sector)


class TestDetalleRespaldo:
    def test_metadatos_guardan_conteo_por_tabla(self, backups_dir, admin, datos):
        resultado = create_backup(tipo="parcial", modulos=["empresas_sectores"], usuario=admin)
        meta = json.loads(ruta_metadatos(backups_dir / resultado["nombre"]).read_text(encoding="utf-8"))
        assert meta["conteo_por_tabla"] == {"financials.sectorempresa": 1, "financials.empresa": 2}

    def test_detalle_agrupa_por_modulo(self, backups_dir, admin, datos):
        nombre = create_backup(tipo="parcial", modulos=["empresas_sectores"], usuario=admin)["nombre"]
        detalle = _cliente(admin).get(f"/api/backups/{nombre}/").json()
        assert detalle["usuario"] == "admin_resp"
        assert detalle["registros"] == 3
        assert detalle["por_modulo"] == [{
            "modulo": "empresas_sectores",
            "registros": 3,
            "tablas": [
                {"tabla": "financials.empresa", "registros": 2},
                {"tabla": "financials.sectorempresa", "registros": 1},
            ],
        }]

    def test_respaldo_sin_metadatos_calcula_conteo_y_autor_de_la_bitacora(self, backups_dir, admin):
        nombre = "backup_20260101_000000.json"
        (backups_dir / nombre).write_text(
            json.dumps([{"model": "financials.empresa", "pk": 1, "fields": {}}]), encoding="utf-8",
        )
        BitacoraSistema.objects.create(accion="RESPALDO_GENERADO", tabla="respaldo", id_registro=nombre,
                                       usuario_nombre="operador")
        detalle = _cliente(admin).get(f"/api/backups/{nombre}/").json()
        assert detalle["usuario"] == "operador"
        assert detalle["registros"] == 1
        # El conteo queda guardado para la próxima vez.
        meta = json.loads(ruta_metadatos(backups_dir / nombre).read_text(encoding="utf-8"))
        assert meta["conteo_por_tabla"] == {"financials.empresa": 1}

    def test_listado_completa_el_autor_desde_la_bitacora(self, backups_dir, admin):
        nombre = "backup_20260102_000000.json"
        (backups_dir / nombre).write_text("[]", encoding="utf-8")
        BitacoraSistema.objects.create(accion="RESPALDO_GENERADO", tabla="respaldo", id_registro=nombre,
                                       usuario_nombre="operador")
        listado = _cliente(admin).get("/api/backups/").json()
        assert listado[0]["usuario"] == "operador"

    def test_detalle_rechaza_rutas_fuera_de_la_carpeta(self, backups_dir, admin):
        assert _cliente(admin).get("/api/backups/..%2Fsecreto.json/").status_code in (400, 404)

    def test_detalle_solo_administrador(self, backups_dir, db):
        analista = Usuario.objects.create_user(username="ana_resp", email="ana_resp@ejemplo.com")
        analista.groups.add(Group.objects.get_or_create(name="Analista")[0])
        assert _cliente(analista).get("/api/backups/x.json/").status_code == 403

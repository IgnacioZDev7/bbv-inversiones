"""Tests for the database backup/restore commands and their admin-only API."""
import json
from urllib.parse import quote

import pytest
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.audit.models import EjecucionTarea, TareaProgramada
from tests.claves_prueba import clave_segura


@pytest.fixture
def backups_dir(settings, tmp_path):
    """Redirect every backup operation to an isolated temporary directory."""
    directory = tmp_path / "backups"
    directory.mkdir()
    settings.BACKUPS_DIR = directory
    return directory


@pytest.fixture
def admin_user(db):
    grupo, _ = Group.objects.get_or_create(name="Administrador")
    user = Usuario.objects.create_user(
        username="admin_backup",
        email="admin_backup@example.com",
        password=clave_segura(),
        nombre="Admin",
    )
    user.groups.add(grupo)
    return user


@pytest.fixture
def plain_user(db):
    return Usuario.objects.create_user(
        username="plain_backup",
        email="plain_backup@example.com",
        password=clave_segura(),
        nombre="Plain",
    )


@pytest.fixture
def admin_client(admin_user):
    client = APIClient()
    client.force_authenticate(user=admin_user)
    return client


@pytest.fixture
def plain_client(plain_user):
    client = APIClient()
    client.force_authenticate(user=plain_user)
    return client


@pytest.mark.django_db
class TestBackupCommand:

    def test_backup_db_writes_timestamped_file_in_backups_dir(self, backups_dir):
        call_command("backup_db")

        archivos = list(backups_dir.glob("backup_*.json"))
        assert len(archivos) == 1
        assert archivos[0].stat().st_size > 0

    def test_backup_db_honours_output_option(self, backups_dir, tmp_path):
        destino = tmp_path / "custom" / "mi_respaldo.json"

        call_command("backup_db", "--output", str(destino))

        assert destino.exists()
        json.loads(destino.read_text(encoding="utf-8"))

    def test_backup_db_excludes_contenttypes_and_permissions(self, backups_dir, tmp_path):
        destino = tmp_path / "respaldo.json"

        call_command("backup_db", "--output", str(destino))

        registros = json.loads(destino.read_text(encoding="utf-8"))
        modelos = {registro["model"] for registro in registros}
        assert "contenttypes.contenttype" not in modelos
        assert "auth.permission" not in modelos

    def test_backup_db_records_ejecucion_tarea(self, backups_dir):
        assert EjecucionTarea.objects.count() == 0

        call_command("backup_db")

        tarea = TareaProgramada.objects.get(nombre="Respaldo de base de datos")
        ejecucion = EjecucionTarea.objects.get(tarea=tarea)
        assert ejecucion.estado == "EXITOSO"
        assert ejecucion.fecha_inicio is not None
        assert ejecucion.fecha_fin is not None
        assert "backup_" in ejecucion.resultado

    def test_backup_db_reuses_single_tarea_programada(self, backups_dir):
        call_command("backup_db")
        call_command("backup_db")

        assert TareaProgramada.objects.filter(nombre="Respaldo de base de datos").count() == 1
        assert EjecucionTarea.objects.count() == 2


@pytest.mark.django_db
class TestRestoreCommand:

    def test_restore_db_requires_existing_file(self, backups_dir, tmp_path):
        with pytest.raises(CommandError):
            call_command("restore_db", str(tmp_path / "no_existe.json"), "--force")

    def test_restore_db_rejects_invalid_json(self, backups_dir, tmp_path):
        corrupto = tmp_path / "corrupto.json"
        corrupto.write_text("{ esto no es json", encoding="utf-8")

        with pytest.raises(CommandError):
            call_command("restore_db", str(corrupto), "--force")

    def test_restore_db_aborts_without_confirmation(self, backups_dir, tmp_path, monkeypatch):
        destino = tmp_path / "respaldo.json"
        call_command("backup_db", "--output", str(destino))

        monkeypatch.setattr("builtins.input", lambda *args, **kwargs: "no")

        with pytest.raises(CommandError):
            call_command("restore_db", str(destino))

    def test_restore_db_loads_data_with_force(self, backups_dir, tmp_path):
        destino = tmp_path / "respaldo.json"
        Usuario.objects.create_user(username="restaurable", nombre="Restaurable")
        call_command("backup_db", "--output", str(destino))

        Usuario.objects.filter(username="restaurable").delete()
        assert not Usuario.objects.filter(username="restaurable").exists()

        call_command("restore_db", str(destino), "--force")

        assert Usuario.objects.filter(username="restaurable").exists()


@pytest.mark.django_db
class TestBackupApi:

    def test_list_requires_admin_role(self, backups_dir, plain_client):
        response = plain_client.get(reverse("backups-list"))
        assert response.status_code == 403

    def test_list_requires_authentication(self, backups_dir):
        response = APIClient().get(reverse("backups-list"))
        assert response.status_code in (401, 403)

    def test_admin_can_trigger_backup(self, backups_dir, admin_client):
        response = admin_client.post(reverse("backups-list"))

        assert response.status_code == 201
        assert response.data["nombre"].startswith("backup_")
        assert response.data["tamano_bytes"] > 0
        assert (backups_dir / response.data["nombre"]).exists()
        assert EjecucionTarea.objects.filter(estado="EXITOSO").count() == 1

    def test_non_admin_cannot_trigger_backup(self, backups_dir, plain_client):
        response = plain_client.post(reverse("backups-list"))
        assert response.status_code == 403

    def test_admin_can_list_backups(self, backups_dir, admin_client):
        admin_client.post(reverse("backups-list"))

        response = admin_client.get(reverse("backups-list"))

        assert response.status_code == 200
        assert len(response.data) == 1
        item = response.data[0]
        assert set(item) >= {"nombre", "tamano_bytes", "created_at"}

    def test_admin_can_download_backup(self, backups_dir, admin_client):
        creado = admin_client.post(reverse("backups-list")).data

        response = admin_client.get(
            reverse("backups-download", kwargs={"nombre": creado["nombre"]})
        )

        assert response.status_code == 200
        assert creado["nombre"] in response["Content-Disposition"]
        contenido = b"".join(response.streaming_content)
        json.loads(contenido.decode("utf-8"))

    def test_descarga_como_la_hace_el_frontend(self, backups_dir, admin_user, admin_client):
        """Mismo camino que BackupsManagement: token JWT real y Accept de axios."""
        from rest_framework_simplejwt.tokens import RefreshToken

        creado = admin_client.post(reverse("backups-list")).data
        cliente = APIClient()
        cliente.credentials(
            HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(admin_user).access_token}"
        )

        response = cliente.get(
            "/api/backups/{}/download/".format(quote(creado["nombre"], safe="")),
            HTTP_ACCEPT="application/json, text/plain, */*",
        )

        assert response.status_code == 200
        assert response["Content-Type"] == "application/json"
        assert f'filename="{creado["nombre"]}"' in response["Content-Disposition"]
        contenido = b"".join(response.streaming_content)
        assert len(contenido) == creado["tamano_bytes"]
        assert isinstance(json.loads(contenido.decode("utf-8")), list)

    def test_download_rejects_path_traversal(self, backups_dir, admin_client, tmp_path):
        secreto = tmp_path / "secreto.json"
        secreto.write_text("[]", encoding="utf-8")

        url = "/api/backups/{}/download/".format(quote("../secreto.json", safe=""))
        response = admin_client.get(url)

        assert response.status_code == 400

    def test_download_missing_file_returns_404(self, backups_dir, admin_client):
        response = admin_client.get(
            reverse("backups-download", kwargs={"nombre": "backup_19000101_000000.json"})
        )
        assert response.status_code == 404


@pytest.mark.django_db
class TestBackupPathResolution:

    def test_resolve_backup_path_blocks_escape(self, backups_dir):
        from apps.audit.services import BackupPathError, resolve_backup_path

        with pytest.raises(BackupPathError):
            resolve_backup_path("../../manage.py")

    def test_resolve_backup_path_blocks_absolute_paths(self, backups_dir, tmp_path):
        from apps.audit.services import BackupPathError, resolve_backup_path

        externo = tmp_path / "externo.json"
        externo.write_text("[]", encoding="utf-8")

        with pytest.raises(BackupPathError):
            resolve_backup_path(str(externo))

    def test_resolve_backup_path_accepts_real_backup(self, backups_dir):
        from apps.audit.services import resolve_backup_path

        archivo = backups_dir / "backup_20260101_000000.json"
        archivo.write_text("[]", encoding="utf-8")

        assert resolve_backup_path(archivo.name) == archivo.resolve()


# ──────────────────────────────────────────────────────────────
# Respaldos personalizables, historial y restauración desde la API
# ──────────────────────────────────────────────────────────────

def _restaurar_url(nombre):
    return "/api/backups/{}/restaurar/".format(quote(nombre, safe=""))


@pytest.fixture
def analista_client(db):
    grupo, _ = Group.objects.get_or_create(name="Analista")
    usuario = Usuario.objects.create_user(
        username="analista_backup", email="analista_backup@example.com",
        password=clave_segura(), nombre="Analista",
    )
    usuario.groups.add(grupo)
    client = APIClient()
    client.force_authenticate(user=usuario)
    return client


@pytest.fixture
def sector(db):
    from apps.financials.models import Empresa, SectorEmpresa

    sector = SectorEmpresa.objects.create(nombre="Restaurable")
    Empresa.objects.create(nombre="Empresa Restaurable", codigo_bbv="RST", sector=sector)
    return sector


@pytest.mark.django_db
class TestRespaldosPersonalizables:

    def test_parcial_solo_vuelca_los_modulos_elegidos(self, backups_dir, admin_client, sector):
        respuesta = admin_client.post(
            reverse("backups-list"), {"tipo": "parcial", "modulos": ["empresas_sectores"]}, format="json",
        )
        assert respuesta.status_code == 201, respuesta.data
        assert respuesta.data["tipo"] == "parcial"
        assert respuesta.data["modulos"] == ["empresas_sectores"]
        registros = json.loads((backups_dir / respuesta.data["nombre"]).read_text(encoding="utf-8"))
        assert {r["model"] for r in registros} == {"financials.sectorempresa", "financials.empresa"}

    def test_parcial_con_varios_modulos(self, backups_dir, admin_client, sector):
        respuesta = admin_client.post(
            reverse("backups-list"), {"tipo": "parcial", "modulos": ["usuarios_roles", "bitacora"]}, format="json",
        )
        assert respuesta.status_code == 201
        modelos = set(respuesta.data["tablas"])
        assert "accounts.usuario" in modelos
        assert "auth.group" in modelos
        assert "audit.bitacorasistema" in modelos
        assert not modelos & {"financials.empresa", "financials.sectorempresa"}

    @pytest.mark.parametrize("cuerpo", [
        {"tipo": "parcial"},
        {"tipo": "parcial", "modulos": []},
        {"tipo": "parcial", "modulos": ["inexistente"]},
        {"tipo": "incremental"},
    ])
    def test_tipo_o_modulos_invalidos_responden_400(self, backups_dir, admin_client, cuerpo):
        respuesta = admin_client.post(reverse("backups-list"), cuerpo, format="json")
        assert respuesta.status_code == 400
        assert list(backups_dir.glob("*.json")) == []

    def test_historial_con_metadatos(self, backups_dir, admin_client, admin_user, sector):
        admin_client.post(reverse("backups-list"), {"tipo": "parcial", "modulos": ["reportes"]}, format="json")
        [item] = admin_client.get(reverse("backups-list")).data
        assert item["tipo"] == "parcial"
        assert item["modulos"] == ["reportes"]
        assert item["usuario"] == admin_user.username
        assert item["tamano_bytes"] > 0
        assert {"nombre", "fecha", "tablas"} <= set(item)

    def test_generar_y_descargar_quedan_en_la_bitacora(self, backups_dir, admin_client, admin_user):
        from apps.audit.models import BitacoraSistema

        creado = admin_client.post(reverse("backups-list")).data
        admin_client.get(reverse("backups-download", kwargs={"nombre": creado["nombre"]}))
        generado = BitacoraSistema.objects.get(accion="RESPALDO_GENERADO")
        descargado = BitacoraSistema.objects.get(accion="RESPALDO_DESCARGADO")
        for fila in (generado, descargado):
            assert fila.usuario == admin_user
            assert fila.rol == "Administrador"
            assert fila.modulo == "respaldos"
            assert fila.id_registro == creado["nombre"]
        assert generado.valor_nuevo["tipo"] == "completo"

    def test_no_administrador_recibe_403(self, backups_dir, analista_client, admin_client):
        creado = admin_client.post(reverse("backups-list")).data
        assert analista_client.post(
            reverse("backups-list"), {"tipo": "parcial", "modulos": ["reportes"]}, format="json",
        ).status_code == 403
        assert analista_client.post(
            _restaurar_url(creado["nombre"]), {"confirmacion": creado["nombre"]}, format="json",
        ).status_code == 403


@pytest.mark.django_db
class TestRestauracionApi:

    def test_confirmacion_incorrecta_no_restaura_ni_respalda(self, backups_dir, admin_client, sector):
        creado = admin_client.post(
            reverse("backups-list"), {"tipo": "parcial", "modulos": ["empresas_sectores"]}, format="json",
        ).data
        for confirmacion in (None, "", "otro.json", creado["nombre"].upper()):
            respuesta = admin_client.post(
                _restaurar_url(creado["nombre"]), {"confirmacion": confirmacion}, format="json",
            )
            assert respuesta.status_code == 400
        assert list(backups_dir.glob("backup_seguridad_*.json")) == []

    def test_restaura_y_genera_antes_el_respaldo_de_seguridad(self, backups_dir, admin_client, sector):
        from apps.audit.models import BitacoraSistema
        from apps.financials.models import Empresa, SectorEmpresa

        creado = admin_client.post(
            reverse("backups-list"), {"tipo": "parcial", "modulos": ["empresas_sectores"]}, format="json",
        ).data
        Empresa.objects.filter(codigo_bbv="RST").delete()
        SectorEmpresa.objects.filter(pk=sector.pk).delete()

        respuesta = admin_client.post(
            _restaurar_url(creado["nombre"]), {"confirmacion": creado["nombre"]}, format="json",
        )

        assert respuesta.status_code == 200, respuesta.data
        seguridad = respuesta.data["respaldo_seguridad"]
        assert seguridad.startswith("backup_seguridad_")
        assert (backups_dir / seguridad).is_file()
        # El respaldo de seguridad es completo y se tomó antes de restaurar (sin la empresa).
        modelos = {r["model"] for r in json.loads((backups_dir / seguridad).read_text(encoding="utf-8"))}
        assert "accounts.usuario" in modelos
        assert Empresa.objects.filter(codigo_bbv="RST").exists()
        assert SectorEmpresa.objects.filter(pk=sector.pk).exists()
        fila = BitacoraSistema.objects.get(accion="RESPALDO_RESTAURADO")
        assert fila.valor_nuevo["respaldo_seguridad"] == seguridad
        assert fila.id_registro == creado["nombre"]

    def test_la_bitacora_no_se_restaura(self, backups_dir, admin_client, sector):
        from apps.audit.models import BitacoraSistema

        creado = admin_client.post(
            reverse("backups-list"), {"tipo": "parcial", "modulos": ["bitacora", "empresas_sectores"]},
            format="json",
        ).data
        registros = json.loads((backups_dir / creado["nombre"]).read_text(encoding="utf-8"))
        respaldadas = [r for r in registros if r["model"] == "audit.bitacorasistema"]
        assert respaldadas
        # Se "altera" la copia: si la restauración la cargara, reescribiría la fila original.
        for registro in respaldadas:
            registro["fields"]["descripcion"] = "ALTERADA"
        (backups_dir / creado["nombre"]).write_text(json.dumps(registros), encoding="utf-8")

        respuesta = admin_client.post(
            _restaurar_url(creado["nombre"]), {"confirmacion": creado["nombre"]}, format="json",
        )

        assert respuesta.status_code == 200, respuesta.data
        assert respuesta.data["excluidos_bitacora"] == len(respaldadas)
        assert not BitacoraSistema.objects.filter(descripcion="ALTERADA").exists()

    def test_restaurar_rechaza_path_traversal(self, backups_dir, admin_client, tmp_path):
        (tmp_path / "secreto.json").write_text("[]", encoding="utf-8")
        respuesta = admin_client.post(
            _restaurar_url("../secreto.json"), {"confirmacion": "secreto.json"}, format="json",
        )
        assert respuesta.status_code == 400

    def test_restaurar_inexistente_responde_404(self, backups_dir, admin_client):
        nombre = "backup_19000101_000000.json"
        respuesta = admin_client.post(_restaurar_url(nombre), {"confirmacion": nombre}, format="json")
        assert respuesta.status_code == 404

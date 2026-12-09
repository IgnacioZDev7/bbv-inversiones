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

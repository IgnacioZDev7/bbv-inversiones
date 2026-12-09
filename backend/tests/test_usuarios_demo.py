"""Pruebas del comando crear_usuarios_demo."""
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command

from apps.accounts.models import Usuario
from tests.claves_prueba import clave_corta, clave_segura

CLAVE = clave_segura()
ROLES = ("Administrador", "Analista", "Auditor", "Inversionista")
VARIABLES = {
    "DEMO_PASSWORD_ADMINISTRADOR": CLAVE,
    "DEMO_PASSWORD_ANALISTA": CLAVE,
    "DEMO_PASSWORD_AUDITOR": CLAVE,
    "DEMO_PASSWORD_INVERSIONISTA": CLAVE,
}


def _sin_variables_demo():
    return mock.patch.dict("os.environ", {k: "" for k in VARIABLES})


@pytest.mark.django_db
class TestCrearUsuariosDemo:

    def test_crea_un_usuario_por_rol_con_su_grupo(self):
        Group.objects.get_or_create(name="Inversionista")
        call_command("crear_usuarios_demo", password=CLAVE)
        for rol, prefijo in zip(ROLES, ("admin", "analista", "auditor", "inversionista")):
            usuario = Usuario.objects.get(email=f"{prefijo}.demo@gedecon.test")
            assert list(usuario.groups.values_list("name", flat=True)) == [rol]
            assert usuario.activo and usuario.is_active
            assert usuario.check_password(CLAVE)

    def test_crea_los_grupos_si_faltan(self):
        Group.objects.all().delete()
        call_command("crear_usuarios_demo", password=CLAVE)
        assert set(Group.objects.values_list("name", flat=True)) >= set(ROLES)

    def test_es_idempotente_y_reactiva(self):
        call_command("crear_usuarios_demo", password=CLAVE)
        Usuario.objects.filter(email="auditor.demo@gedecon.test").update(activo=False, is_active=False)
        call_command("crear_usuarios_demo", password=CLAVE)
        assert Usuario.objects.filter(email__endswith=".demo@gedecon.test").count() == 4
        auditor = Usuario.objects.get(email="auditor.demo@gedecon.test")
        assert auditor.activo and auditor.is_active

    def test_toma_las_claves_de_variables_de_entorno(self):
        with mock.patch.dict("os.environ", VARIABLES):
            call_command("crear_usuarios_demo")
        assert Usuario.objects.get(email="analista.demo@gedecon.test").check_password(CLAVE)

    def test_sin_clave_falla(self):
        with _sin_variables_demo(), pytest.raises(CommandError):
            call_command("crear_usuarios_demo")
        assert not Usuario.objects.filter(email__endswith=".demo@gedecon.test").exists()

    def test_clave_debil_falla(self):
        with pytest.raises(CommandError):
            call_command("crear_usuarios_demo", password=clave_corta())

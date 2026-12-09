"""Documentación de la API solo para administradores, emails del dashboard,
bloqueo de usuarios con activo=False y logger 'seguridad'."""
import logging
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from tests.claves_prueba import clave_segura

CLAVE = clave_segura()
CLAVE_INCORRECTA = clave_segura()


def _usuario(username, grupo=None, **extra):
    usuario = Usuario.objects.create_user(
        username=username, email=f"{username}@example.com", password=CLAVE, nombre=username, **extra
    )
    if grupo:
        usuario.groups.set([Group.objects.get_or_create(name=grupo)[0]])
    return usuario


def _cliente_jwt(usuario):
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(usuario).access_token}")
    return cliente


# ──────────────────────────────────────────────────────────────
# Documentación de la API
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestDocumentacionSoloAdministrador:

    @pytest.mark.parametrize("ruta", ["/api/schema/", "/api/docs/", "/api/redoc/"])
    def test_anonimo_no_accede(self, ruta):
        assert APIClient().get(ruta).status_code in (401, 403)

    @pytest.mark.parametrize("rol", ["Inversionista", "Analista", "Auditor"])
    def test_otros_roles_reciben_403(self, rol):
        usuario = _usuario(f"doc_{rol.lower()}", rol)
        assert _cliente_jwt(usuario).get("/api/docs/").status_code == 403

    @pytest.mark.parametrize("ruta", ["/api/schema/", "/api/docs/", "/api/redoc/"])
    def test_administrador_accede(self, ruta):
        admin = _usuario("doc_admin", "Administrador")
        assert _cliente_jwt(admin).get(ruta).status_code == 200


# ──────────────────────────────────────────────────────────────
# Emails en el dashboard y su exportación
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestEmailsDashboard:

    def _emails(self, usuario):
        datos = _cliente_jwt(usuario).get("/api/dashboard/").json()
        return [u["email"] for u in datos["ultimos_usuarios"]]

    def test_administrador_ve_los_emails(self):
        admin = _usuario("dash_admin", "Administrador")
        assert "dash_admin@example.com" in self._emails(admin)

    @pytest.mark.parametrize("rol", ["Analista", "Auditor", "Inversionista"])
    def test_otros_roles_ven_emails_enmascarados(self, rol):
        usuario = _usuario(f"dash_{rol.lower()}", rol)
        emails = self._emails(usuario)
        assert emails and all("***@" in e for e in emails)
        assert f"dash_{rol.lower()}@example.com" not in emails

    def test_exportacion_enmascara_para_no_administradores(self):
        analista = _usuario("dash_exporta", "Analista")
        respuesta = _cliente_jwt(analista).get("/api/reports/export/dashboard/", {"formato": "csv"})
        assert respuesta.status_code == 200
        assert "dash_exporta@example.com" not in respuesta.content.decode("utf-8-sig")

    def test_exportacion_completa_para_administrador(self):
        admin = _usuario("dash_admin_exp", "Administrador")
        respuesta = _cliente_jwt(admin).get("/api/reports/export/dashboard/", {"formato": "csv"})
        assert "dash_admin_exp@example.com" in respuesta.content.decode("utf-8-sig")


# ──────────────────────────────────────────────────────────────
# Usuario.activo=False
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestUsuarioDesactivado:

    def _login(self, email, clave=CLAVE):
        return APIClient().post("/api/auth/login/", {"email": email, "password": clave}, format="json")

    def test_login_con_correo_activo_funciona(self):
        _usuario("activo_ok")
        respuesta = self._login("activo_ok@example.com")
        assert respuesta.status_code == 200
        assert respuesta.json()["access"]

    def test_login_con_correo_desactivado_responde_400(self):
        _usuario("desactivado", activo=False)
        respuesta = self._login("desactivado@example.com")
        assert respuesta.status_code == 400
        assert "access" not in respuesta.json()

    def test_jwt_de_usuario_desactivado_no_autentica(self):
        usuario = _usuario("jwt_previo")
        cliente = _cliente_jwt(usuario)
        assert cliente.get("/api/accounts/me/").status_code == 200
        Usuario.objects.filter(pk=usuario.pk).update(activo=False)
        assert cliente.get("/api/accounts/me/").status_code == 401

    def test_refresh_de_usuario_desactivado_falla(self):
        usuario = _usuario("refresh_previo")
        refresh = str(RefreshToken.for_user(usuario))
        Usuario.objects.filter(pk=usuario.pk).update(activo=False)
        respuesta = APIClient().post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        assert respuesta.status_code == 401

    def test_login_con_google_de_usuario_desactivado_responde_400(self):
        usuario = _usuario("google_off", activo=False, oauth_google=True)
        with mock.patch(
            "dj_rest_auth.registration.serializers.SocialLoginSerializer.validate",
            return_value={"user": usuario},
        ):
            respuesta = APIClient().post("/api/auth/google/", {"access_token": "x"}, format="json")
        assert respuesta.status_code == 400
        assert "access" not in respuesta.json()

    def test_login_con_google_de_usuario_activo_entrega_tokens(self):
        usuario = _usuario("google_on", oauth_google=True)
        with mock.patch(
            "dj_rest_auth.registration.serializers.SocialLoginSerializer.validate",
            return_value={"user": usuario},
        ):
            respuesta = APIClient().post("/api/auth/google/", {"access_token": "x"}, format="json")
        assert respuesta.status_code == 200
        assert respuesta.json()["access"]


# ──────────────────────────────────────────────────────────────
# Logger 'seguridad'
# ──────────────────────────────────────────────────────────────

@pytest.fixture
def caplog(caplog):
    """El logger 'seguridad' no propaga a la raíz: se le engancha el handler de caplog."""
    logger = logging.getLogger("seguridad")
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


@pytest.mark.django_db
class TestLoggerSeguridad:

    def test_registra_login_correcto_y_fallido(self, caplog):
        _usuario("log_login")
        with caplog.at_level(logging.INFO, logger="seguridad"):
            APIClient().post("/api/auth/login/", {"email": "log_login@example.com", "password": CLAVE_INCORRECTA},
                             format="json")
            APIClient().post("/api/auth/login/", {"email": "log_login@example.com", "password": CLAVE},
                             format="json")
        mensajes = [r.getMessage() for r in caplog.records if r.name == "seguridad"]
        assert any("Login fallido" in m and "log_login@example.com" in m for m in mensajes)
        assert any("Login correcto" in m for m in mensajes)
        assert not any(CLAVE in m or CLAVE_INCORRECTA in m for m in mensajes)

    def test_registra_accesos_denegados(self, caplog):
        inversionista = _usuario("log_403", "Inversionista")
        with caplog.at_level(logging.WARNING, logger="seguridad"):
            APIClient().get("/api/accounts/me/")
            _cliente_jwt(inversionista).get("/api/docs/")
        mensajes = [r.getMessage() for r in caplog.records if r.name == "seguridad"]
        assert any("Acceso denegado 401" in m for m in mensajes)
        assert any("Acceso denegado 403" in m for m in mensajes)

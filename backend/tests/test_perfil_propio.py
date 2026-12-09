"""Página "Mi perfil": foto y contraseña del propio usuario.

- `tiene_password` dice si la cuenta tiene contraseña utilizable (las cuentas
  creadas solo con Google no la tienen).
- `me/establecer_password` permite crear una contraseña SOLO a quien no tiene
  una; quien ya tiene contraseña debe cambiarla pidiendo la actual.
- `me/foto` sube, devuelve y borra la foto de perfil, con validación de tipo
  y tamaño.
"""
import io
import shutil
import tempfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from tests.claves_prueba import clave_corta, clave_segura


@pytest.fixture
def media_temporal():
    directorio = tempfile.mkdtemp()
    with override_settings(MEDIA_ROOT=directorio):
        yield directorio
    shutil.rmtree(directorio, ignore_errors=True)


def _cliente(usuario):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


def _png(tamano=(8, 8)):
    buffer = io.BytesIO()
    Image.new("RGB", tamano, color=(30, 90, 160)).save(buffer, format="PNG")
    return SimpleUploadedFile("foto.png", buffer.getvalue(), content_type="image/png")


@pytest.fixture
def usuario_con_clave(db):
    return Usuario.objects.create_user(username="conclave", email="conclave@ejemplo.com", password=clave_segura())


@pytest.fixture
def usuario_google(db):
    usuario = Usuario.objects.create_user(username="solo_google", email="google@ejemplo.com")
    usuario.set_unusable_password()
    usuario.oauth_google = True
    usuario.save()
    return usuario


@pytest.mark.django_db
class TestTienePassword:
    def test_cuenta_con_contrasena(self, usuario_con_clave):
        respuesta = _cliente(usuario_con_clave).get("/api/accounts/me/")
        assert respuesta.status_code == 200
        assert respuesta.data["tiene_password"] is True

    def test_cuenta_solo_google(self, usuario_google):
        respuesta = _cliente(usuario_google).get("/api/accounts/me/")
        assert respuesta.data["tiene_password"] is False


@pytest.mark.django_db
class TestEstablecerPassword:
    url = "/api/usuarios/me/establecer_password/"

    def test_cuenta_google_crea_su_contrasena(self, usuario_google):
        clave = clave_segura()
        respuesta = _cliente(usuario_google).post(self.url, {"password1": clave, "password2": clave})
        assert respuesta.status_code == 200
        usuario_google.refresh_from_db()
        assert usuario_google.check_password(clave)

    def test_rechaza_si_ya_tiene_contrasena(self, usuario_con_clave):
        clave = clave_segura()
        respuesta = _cliente(usuario_con_clave).post(self.url, {"password1": clave, "password2": clave})
        assert respuesta.status_code == 400
        usuario_con_clave.refresh_from_db()
        assert not usuario_con_clave.check_password(clave)

    def test_rechaza_si_no_coinciden(self, usuario_google):
        respuesta = _cliente(usuario_google).post(
            self.url, {"password1": clave_segura(), "password2": clave_segura()}
        )
        assert respuesta.status_code == 400
        usuario_google.refresh_from_db()
        assert not usuario_google.has_usable_password()

    def test_aplica_validadores_de_contrasena(self, usuario_google):
        corta = clave_corta()
        respuesta = _cliente(usuario_google).post(self.url, {"password1": corta, "password2": corta})
        assert respuesta.status_code == 400

    def test_exige_autenticacion(self, db):
        assert APIClient().post(self.url, {}).status_code == 401


@pytest.mark.django_db
class TestFotoPerfil:
    url = "/api/usuarios/me/foto/"

    def test_sube_y_descarga_la_foto(self, usuario_con_clave, media_temporal):
        cliente = _cliente(usuario_con_clave)
        subida = cliente.post(self.url, {"foto": _png()}, format="multipart")
        assert subida.status_code == 200
        assert subida.data["tiene_foto"] is True

        descarga = cliente.get(self.url)
        assert descarga.status_code == 200
        assert descarga["Content-Type"].startswith("image/")

    def test_sin_foto_responde_404(self, usuario_con_clave, media_temporal):
        assert _cliente(usuario_con_clave).get(self.url).status_code == 404

    def test_rechaza_archivo_que_no_es_imagen(self, usuario_con_clave, media_temporal):
        falso = SimpleUploadedFile("foto.png", b"no soy una imagen", content_type="image/png")
        respuesta = _cliente(usuario_con_clave).post(self.url, {"foto": falso}, format="multipart")
        assert respuesta.status_code == 400

    def test_rechaza_imagen_demasiado_grande(self, usuario_con_clave, media_temporal):
        with override_settings(FOTO_PERFIL_MAX_BYTES=10):
            respuesta = _cliente(usuario_con_clave).post(self.url, {"foto": _png()}, format="multipart")
        assert respuesta.status_code == 400

    def test_borra_la_foto(self, usuario_con_clave, media_temporal):
        cliente = _cliente(usuario_con_clave)
        cliente.post(self.url, {"foto": _png()}, format="multipart")
        assert cliente.delete(self.url).status_code == 204
        usuario_con_clave.refresh_from_db()
        assert not usuario_con_clave.foto_perfil

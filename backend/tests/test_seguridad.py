"""Pruebas de los controles de seguridad previos al despliegue.

Cubren: configuración desde variables de entorno (SECRET_KEY, DEBUG, hosts,
CORS, CSRF, cabeceras HTTPS), limitación de peticiones (throttling),
exposición de datos personales en /api/usuarios/, aislamiento de los recursos
de cada usuario (IDOR), ciclo de vida de los JWT y validación de imágenes
biométricas.
"""
import io
import json
import subprocess
import sys
from datetime import timedelta
from unittest import mock

import pytest
from django.conf import settings
from django.contrib.auth.models import Group
from django.core.exceptions import ImproperlyConfigured
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import resolve, reverse
from PIL import Image
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.analytics.models import RecomendacionIA, SimulacionFinanciera
from apps.financials.models import Empresa, SectorEmpresa
from core import entorno

CAMPOS_PRIVADOS = {"ci", "celular", "fecha_nacimiento", "password"}


# ──────────────────────────────────────────────────────────────
# Utilidades
# ──────────────────────────────────────────────────────────────

def _crear_usuario(username, grupo=None, **extra):
    datos = {
        "email": f"{username}@example.com",
        "password": "clave-de-prueba-123",
        "nombre": username.capitalize(),
        "apellido_paterno": "Prueba",
        "ci": f"CI-{username}",
        "celular": "70000000",
        "fecha_nacimiento": "1990-01-01",
    }
    datos.update(extra)
    usuario = Usuario.objects.create_user(username=username, **datos)
    if grupo:
        usuario.groups.set([Group.objects.get_or_create(name=grupo)[0]])
    return usuario


def _cliente(usuario=None):
    cliente = APIClient()
    if usuario is not None:
        cliente.force_authenticate(user=usuario)
    return cliente


def _imagen(formato="PNG", nombre="imagen.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color="white").save(buffer, format=formato)
    tipo = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif"}[formato]
    return SimpleUploadedFile(nombre, buffer.getvalue(), content_type=tipo)


def _settings_en_subproceso(entorno_extra, expresion):
    """Importa core.settings en un proceso limpio con el entorno dado.

    Devuelve (codigo_salida, stdout, stderr). `expresion` debe producir un
    objeto serializable a JSON a partir de `s` (el módulo de settings).
    """
    import os

    variables = os.environ.copy()
    variables.update(entorno_extra)
    variables["DJANGO_SETTINGS_MODULE"] = "core.settings"
    codigo = (
        "import json\n"
        "from django.conf import settings as s\n"
        f"print(json.dumps({expresion}, default=str))\n"
    )
    proceso = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=str(settings.BASE_DIR),
        env=variables,
        capture_output=True,
        text=True,
        timeout=120,
    )
    return proceso.returncode, proceso.stdout, proceso.stderr


@pytest.fixture
def admin(db):
    return _crear_usuario("admin_seg", grupo="Administrador")


@pytest.fixture
def usuario_a(db):
    return _crear_usuario("usuario_a", grupo="Inversionista")


@pytest.fixture
def usuario_b(db):
    return _crear_usuario("usuario_b", grupo="Inversionista")


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Sector seguridad")
    return Empresa.objects.create(nombre="Empresa seguridad", codigo_bbv="SEGU", sector=sector)


# ──────────────────────────────────────────────────────────────
# 1-3. Configuración desde el entorno
# ──────────────────────────────────────────────────────────────

class TestLecturaDelEntorno:

    def test_leer_bool_interpreta_valores_habituales(self):
        assert entorno.leer_bool("X", False, {"X": "True"}) is True
        assert entorno.leer_bool("X", False, {"X": "1"}) is True
        assert entorno.leer_bool("X", True, {"X": "false"}) is False
        assert entorno.leer_bool("X", True, {"X": "0"}) is False
        assert entorno.leer_bool("X", True, {}) is True

    def test_leer_lista_separa_por_comas_y_descarta_vacios(self):
        assert entorno.leer_lista("X", ["a"], {"X": " uno.com , dos.com ,"}) == ["uno.com", "dos.com"]
        assert entorno.leer_lista("X", ["a"], {}) == ["a"]

    def test_leer_entero_usa_defecto_si_falta(self):
        assert entorno.leer_entero("X", 30, {}) == 30
        assert entorno.leer_entero("X", 30, {"X": "15"}) == 15

    def test_secret_key_desde_variable(self):
        assert entorno.resolver_secret_key(False, {"DJANGO_SECRET_KEY": "clave-real"}) == "clave-real"

    def test_secret_key_ausente_sin_debug_falla(self):
        with pytest.raises(ImproperlyConfigured):
            entorno.resolver_secret_key(False, {})
        with pytest.raises(ImproperlyConfigured):
            entorno.resolver_secret_key(False, {"DJANGO_SECRET_KEY": "   "})

    def test_secret_key_ausente_en_debug_usa_clave_insegura_de_desarrollo(self):
        clave = entorno.resolver_secret_key(True, {})
        assert clave == entorno.CLAVE_INSEGURA_DESARROLLO
        assert "insecure" in clave


class TestSettingsDesdeEntorno:

    def test_settings_sin_secret_key_en_produccion_no_arranca(self):
        codigo, _, stderr = _settings_en_subproceso(
            {"DJANGO_DEBUG": "False", "DJANGO_SECRET_KEY": ""}, "s.SECRET_KEY"
        )
        assert codigo != 0
        assert "ImproperlyConfigured" in stderr
        assert "DJANGO_SECRET_KEY" in stderr

    def test_settings_en_produccion_activan_https_y_leen_el_entorno(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {
                "DJANGO_DEBUG": "False",
                "DJANGO_SECRET_KEY": "clave-de-prueba-para-produccion-0123456789-abcdefghij",
                "DJANGO_ALLOWED_HOSTS": "api.ejemplo.com",
                "DJANGO_CORS_ALLOWED_ORIGINS": "https://app.ejemplo.com",
                "DJANGO_CSRF_TRUSTED_ORIGINS": "https://app.ejemplo.com",
                "FRONTEND_URL": "https://app.ejemplo.com",
            },
            "{k: getattr(s, k) for k in ["
            "'DEBUG', 'ALLOWED_HOSTS', 'CORS_ALLOWED_ORIGINS', 'CORS_ALLOW_ALL_ORIGINS',"
            "'CSRF_TRUSTED_ORIGINS', 'FRONTEND_URL', 'SECURE_SSL_REDIRECT',"
            "'SECURE_PROXY_SSL_HEADER', 'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE',"
            "'SECURE_HSTS_SECONDS', 'SECURE_HSTS_PRELOAD', 'SECURE_CONTENT_TYPE_NOSNIFF',"
            "'X_FRAME_OPTIONS', 'SECURE_REFERRER_POLICY', 'REST_AUTH']}",
        )
        assert codigo == 0, stderr
        valores = json.loads(stdout)
        assert valores["DEBUG"] is False
        assert valores["ALLOWED_HOSTS"] == ["api.ejemplo.com"]
        assert valores["CORS_ALLOWED_ORIGINS"] == ["https://app.ejemplo.com"]
        assert valores["CORS_ALLOW_ALL_ORIGINS"] is False
        assert valores["CSRF_TRUSTED_ORIGINS"] == ["https://app.ejemplo.com"]
        assert valores["FRONTEND_URL"] == "https://app.ejemplo.com"
        assert valores["SECURE_SSL_REDIRECT"] is True
        assert valores["SECURE_PROXY_SSL_HEADER"] == ["HTTP_X_FORWARDED_PROTO", "https"]
        assert valores["SESSION_COOKIE_SECURE"] is True
        assert valores["CSRF_COOKIE_SECURE"] is True
        assert valores["SECURE_HSTS_SECONDS"] == 3600
        assert valores["SECURE_HSTS_PRELOAD"] is False
        assert valores["SECURE_CONTENT_TYPE_NOSNIFF"] is True
        assert valores["X_FRAME_OPTIONS"] == "DENY"
        assert valores["SECURE_REFERRER_POLICY"] == "same-origin"
        assert valores["REST_AUTH"]["JWT_AUTH_SECURE"] is True

    def test_redireccion_https_desactivable_por_entorno(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {
                "DJANGO_DEBUG": "False",
                "DJANGO_SECRET_KEY": "clave-de-prueba-para-produccion-0123456789-abcdefghij",
                "DJANGO_SECURE_SSL_REDIRECT": "False",
            },
            "s.SECURE_SSL_REDIRECT",
        )
        assert codigo == 0, stderr
        assert json.loads(stdout) is False

    def test_settings_en_desarrollo_tienen_valores_locales(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {"DJANGO_DEBUG": "True", "DJANGO_SECRET_KEY": ""},
            "{k: getattr(s, k) for k in ['DEBUG', 'ALLOWED_HOSTS', 'CORS_ALLOWED_ORIGINS',"
            "'CORS_ALLOW_ALL_ORIGINS', 'SECURE_SSL_REDIRECT', 'SESSION_COOKIE_SECURE',"
            "'FRONTEND_URL', 'SECRET_KEY']}",
        )
        assert codigo == 0, stderr
        valores = json.loads(stdout)
        assert valores["DEBUG"] is True
        assert "localhost" in valores["ALLOWED_HOSTS"]
        assert "127.0.0.1" in valores["ALLOWED_HOSTS"]
        assert "http://localhost:5173" in valores["CORS_ALLOWED_ORIGINS"]
        assert valores["CORS_ALLOW_ALL_ORIGINS"] is False
        assert valores["SECURE_SSL_REDIRECT"] is False
        assert valores["SESSION_COOKIE_SECURE"] is False
        assert valores["FRONTEND_URL"] == "http://localhost:5173"
        assert valores["SECRET_KEY"] == entorno.CLAVE_INSEGURA_DESARROLLO

    def test_callback_url_de_google_sale_de_settings(self):
        from apps.accounts.views import GoogleLogin

        with override_settings(FRONTEND_URL="https://app.ejemplo.com"):
            assert GoogleLogin().callback_url == "https://app.ejemplo.com"


# ──────────────────────────────────────────────────────────────
# 4. Limitación de peticiones
# ──────────────────────────────────────────────────────────────

ALCANCES_ESPERADOS = {
    "anon", "user", "login", "token_refresh", "chat", "biometria",
    "simulacion", "proyeccion_reentrenar", "dj_rest_auth",
}


class TestConfiguracionThrottling:

    def test_tasas_definidas_para_todos_los_alcances(self):
        tasas = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        assert ALCANCES_ESPERADOS <= set(tasas)
        assert tasas["proyeccion_reentrenar"] == "3/hour"

    def test_clases_de_throttling_globales(self):
        clases = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
        assert "rest_framework.throttling.AnonRateThrottle" in clases
        assert "rest_framework.throttling.UserRateThrottle" in clases
        assert "rest_framework.throttling.ScopedRateThrottle" in clases

    def test_cache_configurada_explicitamente(self):
        assert settings.CACHES["default"]["BACKEND"] == "django.core.cache.backends.locmem.LocMemCache"

    @pytest.mark.parametrize("url, alcance", [
        ("/api/auth/google/", "login"),
        ("/api/auth/login/", "login"),
        ("/api/auth/token/refresh/", "token_refresh"),
        ("/api/chat/", "chat"),
        ("/api/biometrics/verify/", "biometria"),
        ("/api/biometrics/liveness/", "biometria"),
        ("/api/biometrics/validate-document/", "biometria"),
        ("/api/biometrics/verify-poses/", "biometria"),
        ("/api/proyeccion/reentrenar/", "proyeccion_reentrenar"),
    ])
    def test_alcance_de_cada_vista(self, url, alcance):
        assert resolve(url).func.view_class.throttle_scope == alcance

    def test_alcance_de_la_simulacion(self):
        assert resolve("/api/simulator/execute/").func.initkwargs["throttle_scope"] == "simulacion"


@pytest.mark.django_db
class TestThrottlingEnEjecucion:

    def test_login_google_excede_limite_devuelve_429(self):
        from apps.accounts.views import GoogleLogin

        cliente = _cliente()
        # Ruta literal: allauth registra otra vista con el mismo nombre 'google_login'.
        url = "/api/auth/google/"
        with mock.patch.object(GoogleLogin, "post", lambda self, request, *a, **k: Response({})):
            codigos = [cliente.post(url, {}, format="json").status_code for _ in range(11)]
        assert codigos[:10] == [200] * 10
        assert codigos[10] == 429

    def test_login_con_contrasena_excede_limite_devuelve_429(self):
        cliente = _cliente()
        url = reverse("rest_login")
        datos = {"email": "nadie@example.com", "password": "incorrecta"}
        codigos = [cliente.post(url, datos, format="json").status_code for _ in range(11)]
        assert 429 not in codigos[:10]
        assert codigos[10] == 429

    def test_refresh_excede_limite_devuelve_429(self):
        cliente = _cliente()
        url = reverse("token_refresh")
        codigos = [
            cliente.post(url, {"refresh": "token-invalido"}, format="json").status_code
            for _ in range(21)
        ]
        assert set(codigos[:20]) == {401}
        assert codigos[20] == 429

    def test_chat_excede_limite_devuelve_429(self, usuario_a):
        cliente = _cliente(usuario_a)
        with mock.patch("api.views.chat.chat_with_gemini", return_value="respuesta"):
            codigos = [
                cliente.post("/api/chat/", {"message": "hola"}, format="json").status_code
                for _ in range(21)
            ]
        assert codigos[:20] == [200] * 20
        assert codigos[20] == 429


# ──────────────────────────────────────────────────────────────
# 5. Datos personales en /api/usuarios/
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestDatosPersonalesUsuarios:

    @pytest.mark.parametrize("quien", ["usuario_a", "admin"])
    def test_listado_no_expone_datos_personales(self, request, quien, usuario_b):
        cliente = _cliente(request.getfixturevalue(quien))
        respuesta = cliente.get(reverse("usuario-list"), {"page_size": 100})
        assert respuesta.status_code == 200
        assert respuesta.data["results"]
        for fila in respuesta.data["results"]:
            assert not CAMPOS_PRIVADOS & set(fila), fila

    def test_detalle_de_otro_usuario_oculta_datos_a_no_admin(self, usuario_a, usuario_b):
        respuesta = _cliente(usuario_a).get(reverse("usuario-detail", args=[usuario_b.pk]))
        assert respuesta.status_code == 200
        assert not CAMPOS_PRIVADOS & set(respuesta.data)

    def test_detalle_de_otro_usuario_visible_para_admin(self, admin, usuario_b):
        respuesta = _cliente(admin).get(reverse("usuario-detail", args=[usuario_b.pk]))
        assert respuesta.status_code == 200
        assert respuesta.data["ci"] == usuario_b.ci
        assert respuesta.data["celular"] == usuario_b.celular
        assert "password" not in respuesta.data

    def test_detalle_propio_conserva_sus_datos(self, usuario_a):
        respuesta = _cliente(usuario_a).get(reverse("usuario-detail", args=[usuario_a.pk]))
        assert respuesta.status_code == 200
        assert respuesta.data["ci"] == usuario_a.ci

    @pytest.mark.parametrize("url", ["/api/accounts/me/", "/api/usuarios/me/"])
    def test_perfil_propio_conserva_sus_datos(self, usuario_a, url):
        respuesta = _cliente(usuario_a).get(url)
        assert respuesta.status_code == 200
        assert respuesta.data["ci"] == usuario_a.ci
        assert respuesta.data["celular"] == usuario_a.celular
        assert "password" not in respuesta.data

    def test_no_admin_no_puede_modificar_a_otro_usuario(self, usuario_a, usuario_b):
        respuesta = _cliente(usuario_a).patch(
            reverse("usuario-detail", args=[usuario_b.pk]), {"nombre": "X"}, format="json"
        )
        assert respuesta.status_code == 403


# ──────────────────────────────────────────────────────────────
# 6. Recursos propios de cada usuario (IDOR)
# ──────────────────────────────────────────────────────────────

def _simulacion(usuario):
    return SimulacionFinanciera.objects.create(
        usuario=usuario, nombre_simulacion=f"Sim {usuario.username}",
        parametros={"monto": 100}, resultado={"ok": True},
    )


def _recomendacion(usuario, empresa):
    return RecomendacionIA.objects.create(
        usuario=usuario, empresa=empresa, recomendacion="Comprar",
        justificacion="Prueba", score=50,
    )


@pytest.mark.django_db
class TestAislamientoDeRecursos:

    def test_simulaciones_solo_lista_las_propias(self, usuario_a, usuario_b):
        propia = _simulacion(usuario_a)
        _simulacion(usuario_b)
        respuesta = _cliente(usuario_a).get(reverse("simulacion-list"))
        assert respuesta.status_code == 200
        ids = [fila["id_simulacion"] for fila in respuesta.data["results"]]
        assert ids == [propia.pk]

    @pytest.mark.parametrize("metodo", ["get", "patch", "delete"])
    def test_simulacion_ajena_devuelve_404(self, usuario_a, usuario_b, metodo):
        ajena = _simulacion(usuario_b)
        url = reverse("simulacion-detail", args=[ajena.pk])
        respuesta = getattr(_cliente(usuario_a), metodo)(url, {"nombre_simulacion": "X"}, format="json")
        assert respuesta.status_code == 404
        assert SimulacionFinanciera.objects.filter(pk=ajena.pk, nombre_simulacion="Sim usuario_b").exists()

    def test_crear_simulacion_la_asigna_al_usuario_autenticado(self, usuario_a, usuario_b):
        respuesta = _cliente(usuario_a).post(
            reverse("simulacion-list"),
            {"usuario": usuario_b.pk, "nombre_simulacion": "Mia", "parametros": {}, "resultado": {}},
            format="json",
        )
        assert respuesta.status_code == 201
        assert SimulacionFinanciera.objects.get(pk=respuesta.data["id_simulacion"]).usuario == usuario_a

    def test_recomendaciones_solo_lista_las_propias(self, usuario_a, usuario_b, empresa):
        propia = _recomendacion(usuario_a, empresa)
        _recomendacion(usuario_b, empresa)
        respuesta = _cliente(usuario_a).get(reverse("recomendacion-list"))
        assert respuesta.status_code == 200
        ids = [fila["id_recomendacion"] for fila in respuesta.data["results"]]
        assert ids == [propia.pk]

    def test_recomendacion_ajena_devuelve_404(self, usuario_a, usuario_b, empresa):
        ajena = _recomendacion(usuario_b, empresa)
        respuesta = _cliente(usuario_a).get(reverse("recomendacion-detail", args=[ajena.pk]))
        assert respuesta.status_code == 404


# ──────────────────────────────────────────────────────────────
# 7. JWT
# ──────────────────────────────────────────────────────────────

class TestConfiguracionJWT:

    def test_duraciones_y_rotacion(self):
        jwt = settings.SIMPLE_JWT
        assert jwt["ACCESS_TOKEN_LIFETIME"] == timedelta(minutes=30)
        assert jwt["REFRESH_TOKEN_LIFETIME"] == timedelta(days=7)
        assert jwt["ROTATE_REFRESH_TOKENS"] is True
        assert jwt["BLACKLIST_AFTER_ROTATION"] is True


@pytest.mark.django_db
class TestCicloDeVidaJWT:

    def test_refresh_rota_y_el_anterior_queda_invalidado(self, usuario_a):
        cliente = _cliente()
        url = reverse("token_refresh")
        original = str(RefreshToken.for_user(usuario_a))

        primera = cliente.post(url, {"refresh": original}, format="json")
        assert primera.status_code == 200
        assert primera.data["refresh"] != original

        reutilizado = cliente.post(url, {"refresh": original}, format="json")
        assert reutilizado.status_code == 401

        segunda = cliente.post(url, {"refresh": primera.data["refresh"]}, format="json")
        assert segunda.status_code == 200

    def test_logout_invalida_el_refresh(self, usuario_a):
        cliente = _cliente()
        refresh = str(RefreshToken.for_user(usuario_a))

        salida = cliente.post(reverse("rest_logout"), {"refresh": refresh}, format="json")
        assert salida.status_code == 200

        respuesta = cliente.post(reverse("token_refresh"), {"refresh": refresh}, format="json")
        assert respuesta.status_code == 401


# ──────────────────────────────────────────────────────────────
# 8. Imágenes biométricas
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestImagenesBiometricas:

    def test_png_valido_se_procesa(self, usuario_a):
        with mock.patch("api.views.biometrics.detect_liveness", return_value={"alive": True}) as servicio:
            respuesta = _cliente(usuario_a).post(
                "/api/biometrics/liveness/", {"selfie_image": _imagen("PNG")}, format="multipart"
            )
        assert respuesta.status_code == 200
        servicio.assert_called_once()

    def test_formato_no_admitido_se_rechaza(self, usuario_a):
        with mock.patch("api.views.biometrics.detect_liveness") as servicio:
            respuesta = _cliente(usuario_a).post(
                "/api/biometrics/liveness/",
                {"selfie_image": _imagen("GIF", "selfie.gif")},
                format="multipart",
            )
        assert respuesta.status_code == 400
        assert "selfie_image" in respuesta.data
        servicio.assert_not_called()

    def test_archivo_que_no_es_imagen_se_rechaza(self, usuario_a):
        falso = SimpleUploadedFile("selfie.jpg", b"esto no es una imagen", content_type="image/jpeg")
        with mock.patch("api.views.biometrics.detect_liveness") as servicio:
            respuesta = _cliente(usuario_a).post(
                "/api/biometrics/liveness/", {"selfie_image": falso}, format="multipart"
            )
        assert respuesta.status_code == 400
        servicio.assert_not_called()

    def test_imagen_demasiado_grande_se_rechaza(self):
        from rest_framework.exceptions import ValidationError

        from api.serializers.biometrics import TAMANO_MAXIMO_IMAGEN, validar_imagen_biometrica

        grande = mock.Mock(size=TAMANO_MAXIMO_IMAGEN + 1)
        grande.image.format = "PNG"
        with pytest.raises(ValidationError):
            validar_imagen_biometrica(grande, "La selfie")

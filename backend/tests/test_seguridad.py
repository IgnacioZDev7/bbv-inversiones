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


# Variables del sistema operativo que el intérprete necesita para arrancar
# (SYSTEMROOT es obligatoria en Windows). Ninguna configura la aplicación.
VARIABLES_DEL_SISTEMA = ("SYSTEMROOT", "PATH", "TEMP", "TMP", "HOME", "USERPROFILE")

# Configuración mínima válida con DEBUG=False.
ENTORNO_PRODUCCION = {
    "DJANGO_DEBUG": "False",
    "DJANGO_SECRET_KEY": "clave-de-prueba-para-produccion-0123456789-abcdefghij",
    "DJANGO_ALLOWED_HOSTS": "api.ejemplo.com",
    "DJANGO_CORS_ALLOWED_ORIGINS": "https://app.ejemplo.com",
    "DRF_NUM_PROXIES": "1",
}


def _settings_en_subproceso(entorno_extra, expresion, preambulo=""):
    """Importa core.settings en un proceso limpio con un entorno controlado.

    El entorno se arma desde cero: no hereda las variables del desarrollador
    y DJANGO_SIN_DOTENV=1 evita que se cargue backend/.env. Devuelve
    (codigo_salida, stdout, stderr). `expresion` debe producir un objeto
    serializable a JSON a partir de `s` (el módulo de settings).
    """
    import os

    variables = {nombre: os.environ[nombre] for nombre in VARIABLES_DEL_SISTEMA if nombre in os.environ}
    variables.update({
        "DJANGO_SETTINGS_MODULE": "core.settings",
        "DJANGO_SIN_DOTENV": "1",
        "PYTHONIOENCODING": "utf-8",
    })
    variables.update(entorno_extra)
    codigo = (
        "import json\n"
        f"{preambulo}"
        "from django.conf import settings as s\n"
        f"print(json.dumps({expresion}, default=str))\n"
    )
    proceso = subprocess.run(
        [sys.executable, "-c", codigo],
        cwd=str(settings.BASE_DIR),
        env=variables,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    return proceso.returncode, proceso.stdout, proceso.stderr


# Sustituye load_dotenv para detectar si core.settings intenta leer backend/.env.
PREAMBULO_DOTENV_PROHIBIDO = (
    "import dotenv\n"
    "def _prohibido(*args, **kwargs):\n"
    "    raise AssertionError('load_dotenv no debe llamarse')\n"
    "dotenv.load_dotenv = _prohibido\n"
)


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

    def test_lista_obligatoria_desde_variable(self):
        assert entorno.leer_lista_obligatoria("X", ["local"], False, {"X": "uno.com"}) == ["uno.com"]

    def test_lista_obligatoria_en_debug_usa_el_valor_de_desarrollo(self):
        assert entorno.leer_lista_obligatoria("X", ["local"], True, {}) == ["local"]

    @pytest.mark.parametrize("valor", [None, "", " , "])
    def test_lista_obligatoria_ausente_sin_debug_falla(self, valor):
        variables = {} if valor is None else {"X": valor}
        with pytest.raises(ImproperlyConfigured, match="X"):
            entorno.leer_lista_obligatoria("X", ["local"], False, variables)

    def test_num_proxies_desde_variable(self):
        assert entorno.leer_num_proxies(False, {"DRF_NUM_PROXIES": "0"}) == 0
        assert entorno.leer_num_proxies(False, {"DRF_NUM_PROXIES": "2"}) == 2

    def test_num_proxies_ausente_en_debug_es_none(self):
        assert entorno.leer_num_proxies(True, {}) is None

    def test_num_proxies_ausente_sin_debug_falla(self):
        with pytest.raises(ImproperlyConfigured, match="DRF_NUM_PROXIES"):
            entorno.leer_num_proxies(False, {})

    @pytest.mark.parametrize("valor", ["-1", "uno", "1.5"])
    def test_num_proxies_invalido_falla(self, valor):
        with pytest.raises(ImproperlyConfigured, match="DRF_NUM_PROXIES"):
            entorno.leer_num_proxies(True, {"DRF_NUM_PROXIES": valor})


class TestSettingsDesdeEntorno:

    def test_settings_sin_secret_key_en_produccion_no_arranca(self):
        codigo, _, stderr = _settings_en_subproceso({"DJANGO_DEBUG": "False"}, "s.SECRET_KEY")
        assert codigo != 0
        assert "ImproperlyConfigured" in stderr
        assert "DJANGO_SECRET_KEY" in stderr

    def test_settings_en_produccion_activan_https_y_leen_el_entorno(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {
                **ENTORNO_PRODUCCION,
                "DJANGO_CSRF_TRUSTED_ORIGINS": "https://app.ejemplo.com",
                "FRONTEND_URL": "https://app.ejemplo.com",
            },
            "{k: getattr(s, k) for k in ["
            "'DEBUG', 'ALLOWED_HOSTS', 'CORS_ALLOWED_ORIGINS', 'CORS_ALLOW_ALL_ORIGINS',"
            "'CSRF_TRUSTED_ORIGINS', 'FRONTEND_URL', 'SECURE_SSL_REDIRECT',"
            "'SECURE_PROXY_SSL_HEADER', 'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE',"
            "'SECURE_HSTS_SECONDS', 'SECURE_HSTS_PRELOAD', 'SECURE_CONTENT_TYPE_NOSNIFF',"
            "'X_FRAME_OPTIONS', 'SECURE_REFERRER_POLICY', 'REST_AUTH', 'REST_FRAMEWORK',"
            "'SECURE_REDIRECT_EXEMPT']}",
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
        assert valores["REST_FRAMEWORK"]["NUM_PROXIES"] == 1
        assert valores["SECURE_REDIRECT_EXEMPT"] == [r"^api/salud/$"]

    def test_redireccion_https_desactivable_por_entorno(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {**ENTORNO_PRODUCCION, "DJANGO_SECURE_SSL_REDIRECT": "False"},
            "s.SECURE_SSL_REDIRECT",
        )
        assert codigo == 0, stderr
        assert json.loads(stdout) is False

    def test_settings_en_desarrollo_tienen_valores_locales(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {"DJANGO_DEBUG": "True"},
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

    @pytest.mark.parametrize("variable", [
        "DJANGO_ALLOWED_HOSTS", "DJANGO_CORS_ALLOWED_ORIGINS", "DRF_NUM_PROXIES",
    ])
    def test_produccion_sin_variable_obligatoria_no_arranca(self, variable):
        incompleto = {k: v for k, v in ENTORNO_PRODUCCION.items() if k != variable}
        codigo, _, stderr = _settings_en_subproceso(incompleto, "s.DEBUG")
        assert codigo != 0
        assert "ImproperlyConfigured" in stderr
        assert variable in stderr

    @pytest.mark.parametrize("valor", ["-1", "uno"])
    def test_produccion_con_num_proxies_invalido_no_arranca(self, valor):
        codigo, _, stderr = _settings_en_subproceso(
            {**ENTORNO_PRODUCCION, "DRF_NUM_PROXIES": valor}, "s.DEBUG"
        )
        assert codigo != 0
        assert "DRF_NUM_PROXIES" in stderr

    def test_subproceso_no_hereda_el_entorno_del_desarrollador(self, monkeypatch):
        monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "heredado.ejemplo.com")
        codigo, stdout, stderr = _settings_en_subproceso({"DJANGO_DEBUG": "True"}, "s.ALLOWED_HOSTS")
        assert codigo == 0, stderr
        assert json.loads(stdout) == ["localhost", "127.0.0.1"]

    def test_django_sin_dotenv_omite_la_carga_del_env(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {"DJANGO_DEBUG": "True"}, "s.DEBUG", preambulo=PREAMBULO_DOTENV_PROHIBIDO
        )
        assert codigo == 0, stderr
        assert json.loads(stdout) is True

    def test_sin_django_sin_dotenv_se_carga_el_env(self):
        codigo, _, stderr = _settings_en_subproceso(
            {"DJANGO_DEBUG": "True", "DJANGO_SIN_DOTENV": ""}, "s.DEBUG",
            preambulo=PREAMBULO_DOTENV_PROHIBIDO,
        )
        assert codigo != 0
        assert "load_dotenv no debe llamarse" in stderr

    def test_settings_de_pruebas_activan_debug_sin_depender_del_env(self):
        codigo, stdout, stderr = _settings_en_subproceso(
            {"DJANGO_SETTINGS_MODULE": "core.settings_pruebas"}, "s.DEBUG"
        )
        assert codigo == 0, stderr
        assert json.loads(stdout) is True

    def test_settings_de_pruebas_ignoran_debug_false_del_env(self):
        # Simula un backend/.env con DJANGO_DEBUG=False (load_dotenv no sobrescribe).
        env_con_debug_false = (
            "import dotenv, os\n"
            "def _env_simulado(*args, **kwargs):\n"
            "    os.environ.setdefault('DJANGO_DEBUG', 'False')\n"
            "    return True\n"
            "dotenv.load_dotenv = _env_simulado\n"
        )
        codigo, stdout, stderr = _settings_en_subproceso(
            {"DJANGO_SETTINGS_MODULE": "core.settings_pruebas", "DJANGO_SIN_DOTENV": ""},
            "s.DEBUG",
            preambulo=env_con_debug_false,
        )
        assert codigo == 0, stderr
        assert json.loads(stdout) is True

    def test_pytest_usa_los_settings_de_pruebas(self):
        # settings.DEBUG no sirve aquí: el runner de pruebas de Django lo fuerza a False.
        assert settings.SETTINGS_MODULE == "core.settings_pruebas"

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

    def test_listado_no_expone_datos_personales(self, admin, usuario_b):
        respuesta = _cliente(admin).get(reverse("usuario-list"), {"page_size": 100})
        assert respuesta.status_code == 200
        assert respuesta.data["results"]
        for fila in respuesta.data["results"]:
            assert not CAMPOS_PRIVADOS & set(fila), fila

    def test_listado_prohibido_a_no_admin(self, usuario_a, usuario_b):
        # Gestionar usuarios es solo del Administrador (matriz de permisos).
        respuesta = _cliente(usuario_a).get(reverse("usuario-list"))
        assert respuesta.status_code == 403

    def test_detalle_de_otro_usuario_prohibido_a_no_admin(self, usuario_a, usuario_b):
        respuesta = _cliente(usuario_a).get(reverse("usuario-detail", args=[usuario_b.pk]))
        assert respuesta.status_code == 403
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


# ──────────────────────────────────────────────────────────────
# 9. Perfil propio y cambio de contraseña
# ──────────────────────────────────────────────────────────────

CLAVE_ORIGINAL = "clave-de-prueba-123"
CLAVE_NUEVA_SEGURA = "Nueva-clave-segura-2026"


@pytest.mark.django_db
class TestPerfilPropio:

    URL_ME = "/api/usuarios/me/"

    @pytest.mark.parametrize("url", ["/api/usuarios/me/", "/api/usuarios/me/completar_perfil/"])
    def test_no_cambia_contrasena_username_email_ni_activo(self, usuario_a, url):
        respuesta = _cliente(usuario_a).patch(
            url,
            {
                "password": "otra-clave-cualquiera-987",
                "username": "intruso",
                "email": "intruso@example.com",
                "activo": False,
                "is_staff": True,
                "is_superuser": True,
            },
            format="json",
        )
        assert respuesta.status_code in (200, 400)
        usuario_a.refresh_from_db()
        assert usuario_a.check_password(CLAVE_ORIGINAL)
        assert usuario_a.username == "usuario_a"
        assert usuario_a.email == "usuario_a@example.com"
        assert usuario_a.activo is True
        assert usuario_a.is_staff is False
        assert usuario_a.is_superuser is False

    def test_actualiza_los_campos_de_perfil(self, usuario_a):
        datos = {
            "nombre": "Nuevo",
            "apellido_paterno": "Pérez",
            "apellido_materno": "Gómez",
            "ci": "CI-nuevo",
            "celular": "71111111",
            "fecha_nacimiento": "1995-05-05",
        }
        respuesta = _cliente(usuario_a).patch(self.URL_ME, datos, format="json")
        assert respuesta.status_code == 200
        assert "password" not in respuesta.data
        usuario_a.refresh_from_db()
        for campo, valor in datos.items():
            assert str(getattr(usuario_a, campo)) == valor

    def test_get_me_conserva_el_formato_de_respuesta(self, usuario_a):
        respuesta = _cliente(usuario_a).get(self.URL_ME)
        assert respuesta.status_code == 200
        for campo in ("id_usuario", "username", "email", "ci", "activo", "group_names", "profile_complete"):
            assert campo in respuesta.data
        assert "password" not in respuesta.data

    def test_auth_user_no_permite_cambiar_username(self, usuario_a):
        respuesta = _cliente(usuario_a).patch("/api/auth/user/", {"username": "intruso"}, format="json")
        assert respuesta.status_code in (200, 400)
        usuario_a.refresh_from_db()
        assert usuario_a.username == "usuario_a"


@pytest.mark.django_db
class TestCambioDeContrasena:

    URL = "/api/auth/password/change/"

    def _cambiar(self, usuario, **datos):
        cuerpo = {"new_password1": CLAVE_NUEVA_SEGURA, "new_password2": CLAVE_NUEVA_SEGURA, **datos}
        return _cliente(usuario).post(self.URL, cuerpo, format="json")

    def test_exige_la_contrasena_actual(self, usuario_a):
        respuesta = self._cambiar(usuario_a)
        assert respuesta.status_code == 400
        assert "old_password" in respuesta.data
        usuario_a.refresh_from_db()
        assert usuario_a.check_password(CLAVE_ORIGINAL)

    def test_rechaza_contrasena_actual_incorrecta(self, usuario_a):
        respuesta = self._cambiar(usuario_a, old_password="incorrecta")
        assert respuesta.status_code == 400
        usuario_a.refresh_from_db()
        assert usuario_a.check_password(CLAVE_ORIGINAL)

    def test_aplica_los_validadores_de_contrasena(self, usuario_a):
        respuesta = self._cambiar(
            usuario_a, old_password=CLAVE_ORIGINAL, new_password1="12345678", new_password2="12345678"
        )
        assert respuesta.status_code == 400
        usuario_a.refresh_from_db()
        assert usuario_a.check_password(CLAVE_ORIGINAL)

    def test_cambio_valido(self, usuario_a):
        respuesta = self._cambiar(usuario_a, old_password=CLAVE_ORIGINAL)
        assert respuesta.status_code == 200
        usuario_a.refresh_from_db()
        assert usuario_a.check_password(CLAVE_NUEVA_SEGURA)


@pytest.mark.django_db
class TestContrasenaAlAdministrarUsuarios:

    def test_crear_usuario_con_contrasena_debil_falla(self, admin):
        respuesta = _cliente(admin).post(
            reverse("usuario-list"),
            {"username": "nuevo", "email": "nuevo@example.com", "password": "123"},
            format="json",
        )
        assert respuesta.status_code == 400
        assert "password" in respuesta.data
        assert not Usuario.objects.filter(username="nuevo").exists()

    def test_crear_usuario_con_contrasena_valida(self, admin):
        respuesta = _cliente(admin).post(
            reverse("usuario-list"),
            {"username": "nuevo", "email": "nuevo@example.com", "password": CLAVE_NUEVA_SEGURA},
            format="json",
        )
        assert respuesta.status_code == 201
        assert Usuario.objects.get(username="nuevo").check_password(CLAVE_NUEVA_SEGURA)

    def test_actualizar_usuario_con_contrasena_debil_falla(self, admin, usuario_b):
        respuesta = _cliente(admin).patch(
            reverse("usuario-detail", args=[usuario_b.pk]), {"password": "123"}, format="json"
        )
        assert respuesta.status_code == 400
        usuario_b.refresh_from_db()
        assert usuario_b.check_password(CLAVE_ORIGINAL)


# ──────────────────────────────────────────────────────────────
# 10. Endpoint de salud
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestSalud:

    URL = "/api/salud/"

    def test_responde_ok_sin_autenticacion(self):
        respuesta = _cliente().get(self.URL)
        assert respuesta.status_code == 200
        assert respuesta.json() == {"estado": "ok"}

    def test_no_tiene_limite_de_peticiones(self):
        cliente = _cliente()
        codigos = {cliente.get(self.URL).status_code for _ in range(70)}
        assert codigos == {200}

    def test_base_de_datos_no_disponible_devuelve_503(self):
        from django.db import OperationalError

        with mock.patch("api.views.salud.connection") as conexion:
            conexion.cursor.side_effect = OperationalError("sin conexión")
            respuesta = _cliente().get(self.URL)
        assert respuesta.status_code == 503
        assert respuesta.json()["estado"] == "error"

    def test_exenta_de_la_redireccion_https(self):
        with override_settings(SECURE_SSL_REDIRECT=True):
            assert _cliente().get(self.URL).status_code == 200
            assert _cliente().get("/api/empresas/").status_code == 301

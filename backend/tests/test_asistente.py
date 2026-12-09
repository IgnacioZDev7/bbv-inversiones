"""Asistente GEDECON: respaldo determinístico con datos reales y Ollama opcional."""
from decimal import Decimal
from unittest import mock

import pytest
import requests
from django.contrib.auth.models import Group
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.analytics.models import CatalogoIndicador, IndicadorFinanciero, ValorIndicador
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from services.ai import asistente
from tests.claves_prueba import clave_segura

# Valores de prueba elegidos para que ninguno coincida con otro por casualidad.
TRIMESTRES = {
    (2026, 2): {"LIQUIDEZ_CORRIENTE": "1.37", "ENDEUDAMIENTO": "0.58", "TOTAL_ACTIVO": "81234.50",
                "TOTAL_PASIVO": "47116.01", "TOTAL_PATRIMONIO": "34118.49"},
    (2026, 3): {"LIQUIDEZ_CORRIENTE": "1.42", "ENDEUDAMIENTO": "0.55", "TOTAL_ACTIVO": "86543.21",
                "TOTAL_PASIVO": "47598.77", "TOTAL_PATRIMONIO": "38944.44"},
}


def _reporte(empresa, gestion, trimestre, valores):
    reporte = ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, tipo_periodo="TRIMESTRAL", trimestre=trimestre,
        url_pdf=f"https://ejemplo.com/{empresa.codigo_bbv}-{gestion}-{trimestre}.pdf",
        estado_procesamiento="PROCESADO", unidad="MILES_BS",
    )
    indicador = IndicadorFinanciero.objects.create(reporte=reporte)
    for codigo, valor in valores.items():
        catalogo, _ = CatalogoIndicador.objects.get_or_create(codigo=codigo, defaults={"nombre": codigo})
        ValorIndicador.objects.create(indicador=indicador, catalogo_indicador=catalogo, valor=Decimal(valor))
    return reporte


@pytest.fixture
def datos(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial Prueba")
    empresa = Empresa.objects.create(nombre="Droguería Inti Prueba", codigo_bbv="DIPX", sector=sector)
    for (gestion, trimestre), valores in TRIMESTRES.items():
        _reporte(empresa, gestion, trimestre, valores)
    return empresa


@pytest.fixture
def usuario(db):
    usuario = Usuario.objects.create_user(username="chat_user", email="chat_user@example.com",
                                          password=clave_segura())
    usuario.groups.set([Group.objects.get_or_create(name="Inversionista")[0]])
    return usuario


def _numeros_permitidos():
    """Cifras de los datos de prueba, más las derivadas que la plantilla puede citar."""
    permitidos = set()
    for (gestion, trimestre), valores in TRIMESTRES.items():
        permitidos |= {str(gestion), str(trimestre)}
        for valor in valores.values():
            permitidos |= asistente.numeros(asistente.formato_numero(Decimal(valor)))
    return permitidos


# ──────────────────────────────────────────────────────────────
# Plantilla
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestPlantilla:

    def test_detecta_por_codigo_y_por_nombre_sin_acentos(self, datos):
        assert asistente.detectar_empresas("¿cómo está dipx?") == [datos]
        assert asistente.detectar_empresas("liquidez de drogueria inti prueba") == [datos]

    def test_detecta_con_error_de_tipeo(self, datos):
        assert asistente.detectar_empresas("y la droguerya inti?") == [datos]

    def test_la_plantilla_no_contiene_cifras_ajenas_a_los_datos(self, datos):
        respuesta = asistente.armar_plantilla("¿Cómo está la liquidez de DIPX?")
        assert "2026-T3" in respuesta
        assert asistente.formato_numero(Decimal("1.42")) in respuesta
        # Variación y puntaje son derivados: se calculan aparte para el conjunto permitido.
        contexto = asistente.datos_empresa(datos)
        permitidos = _numeros_permitidos() | asistente.numeros(asistente.texto_derivados(contexto))
        ajenas = asistente.numeros(respuesta) - permitidos
        assert not ajenas, ajenas

    def test_sin_empresa_ofrece_ejemplos(self, datos):
        respuesta = asistente.armar_plantilla("hola, ¿qué puedes hacer?")
        assert "DIPX" in respuesta

    def test_por_sector_da_datos_agregados(self, datos):
        respuesta = asistente.armar_plantilla("¿cómo está el sector industrial prueba?")
        assert "Industrial Prueba" in respuesta
        assert "DIPX" in respuesta

    def test_precio_de_la_accion_responde_no_tengo_ese_dato(self, datos):
        respuesta = asistente.responder("¿Cuál es el precio de la acción de DIPX?")
        assert "no tengo ese dato" in respuesta["reply"].lower()
        assert respuesta["fuente"] == "plantilla"


# ──────────────────────────────────────────────────────────────
# Ollama opcional
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestOllama:

    @override_settings(OLLAMA_BASE_URL="")
    def test_sin_ollama_usa_la_plantilla(self, datos):
        with mock.patch("services.ai.asistente.requests.post") as post:
            respuesta = asistente.responder("liquidez de DIPX")
        post.assert_not_called()
        assert respuesta["fuente"] == "plantilla"
        assert "2026-T3" in respuesta["reply"]

    @pytest.mark.parametrize("error", [requests.ConnectionError, requests.Timeout])
    @override_settings(OLLAMA_BASE_URL="http://ollama.invalido:11434")
    def test_ollama_inalcanzable_usa_la_plantilla(self, datos, error):
        with mock.patch("services.ai.asistente.requests.post", side_effect=error("sin red")):
            respuesta = asistente.responder("liquidez de DIPX")
        assert respuesta["fuente"] == "plantilla"
        assert "2026-T3" in respuesta["reply"]

    @override_settings(OLLAMA_BASE_URL="http://ollama.local:11434")
    def test_ollama_con_cifras_inventadas_se_descarta(self, datos):
        falsa = mock.Mock(status_code=200)
        falsa.json.return_value = {"message": {"content": "La liquidez de DIPX es 9,99 en 2026-T3."}}
        with mock.patch("services.ai.asistente.requests.post", return_value=falsa):
            respuesta = asistente.responder("liquidez de DIPX")
        assert respuesta["fuente"] == "plantilla"

    @override_settings(OLLAMA_BASE_URL="http://ollama.local:11434")
    def test_ollama_con_cifras_del_contexto_se_usa(self, datos):
        texto = f"En 2026-T3 la liquidez corriente de DIPX fue {asistente.formato_numero(Decimal('1.42'))}."
        falsa = mock.Mock(status_code=200)
        falsa.json.return_value = {"message": {"content": texto}}
        with mock.patch("services.ai.asistente.requests.post", return_value=falsa) as post:
            respuesta = asistente.responder("liquidez de DIPX")
        assert respuesta == {"reply": texto, "fuente": "ollama"}
        cuerpo = post.call_args.kwargs["json"]
        assert cuerpo["stream"] is False
        assert post.call_args.args[0] == "http://ollama.local:11434/api/chat"


# ──────────────────────────────────────────────────────────────
# Endpoint
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestEndpointChat:

    def test_responde_con_fuente(self, datos, usuario):
        cliente = APIClient()
        cliente.force_authenticate(user=usuario)
        respuesta = cliente.post("/api/chat/", {"message": "liquidez de DIPX"}, format="json")
        assert respuesta.status_code == 200
        cuerpo = respuesta.json()
        assert cuerpo["fuente"] == "plantilla"
        assert cuerpo["reply"] and cuerpo["conversation_id"]

    @pytest.mark.parametrize("cuerpo", [{}, {"message": ""}, {"message": "   "}, {"message": "x" * 2001}])
    def test_mensaje_invalido_responde_400(self, usuario, cuerpo):
        cliente = APIClient()
        cliente.force_authenticate(user=usuario)
        assert cliente.post("/api/chat/", cuerpo, format="json").status_code == 400

    def test_anonimo_responde_401(self):
        assert APIClient().post("/api/chat/", {"message": "hola"}, format="json").status_code == 401

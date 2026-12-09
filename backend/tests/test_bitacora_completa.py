"""Bitácora completa: rol y módulo de cada evento, consultas importantes,
accesos denegados (401/403), filtros por rol y módulo y ordenamiento."""
import json

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.audit.registro import modulo_de, rol_principal
from apps.financials.models import Empresa, SectorEmpresa
from tests.claves_prueba import clave_segura

Accion = BitacoraSistema.Accion
Modulo = BitacoraSistema.Modulo

AGENTE = "Navegador-bitacora/2.0"
URL = "/api/auditoria/"


def _crear_usuario(username, *grupos):
    usuario = Usuario.objects.create_user(
        username=username, email=f"{username}@example.com", password=clave_segura(), nombre=username,
    )
    usuario.groups.set([Group.objects.get_or_create(name=g)[0] for g in grupos])
    return usuario


def _cliente(usuario=None):
    cliente = APIClient(HTTP_USER_AGENT=AGENTE)
    if usuario is not None:
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(usuario).access_token}")
    return cliente


@pytest.fixture
def admin_user(db):
    return _crear_usuario("admin_bc", "Administrador")


@pytest.fixture
def analista(db):
    return _crear_usuario("analista_bc", "Analista")


@pytest.fixture
def auditor(db):
    return _crear_usuario("auditor_bc", "Auditor")


@pytest.fixture
def inversionista(db):
    return _crear_usuario("inversor_bc", "Inversionista")


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Energía")
    return Empresa.objects.create(nombre="Eléctrica Andina", codigo_bbv="ELA", sector=sector)


@pytest.mark.django_db
class TestRolYModulo:

    def test_rol_principal_respeta_la_jerarquia(self, db):
        usuario = _crear_usuario("multirol", "Inversionista", "Auditor", "Administrador")
        assert rol_principal(usuario) == "Administrador"
        usuario.groups.set([Group.objects.get(name="Inversionista"), Group.objects.get(name="Auditor")])
        assert rol_principal(usuario) == "Auditor"
        assert rol_principal(_crear_usuario("sinrol")) == ""
        assert rol_principal(None) == ""

    def test_modulo_por_accion_y_por_tabla(self):
        assert modulo_de("LOGIN", "usuario") == "autenticacion"
        assert modulo_de("ALTA", "empresa") == "empresas"
        assert modulo_de("MODIFICACION", "reporte_financiero") == "reportes"
        assert modulo_de("EXPORTACION", "bitacora_sistema") == "exportacion"
        assert modulo_de("RESPALDO_GENERADO", "respaldo") == "respaldos"
        assert modulo_de("PROCESO", "tabla_desconocida") == "sistema"

    def test_alta_de_empresa_lleva_rol_modulo_ip_y_user_agent(self, analista, empresa):
        respuesta = _cliente(analista).post(
            "/api/empresas/", {"nombre": "Beta", "codigo_bbv": "BET", "sector": empresa.sector_id}, format="json",
        )
        assert respuesta.status_code == 201
        fila = BitacoraSistema.objects.get(accion=Accion.ALTA, tabla="empresa", id_registro=str(respuesta.data["id_empresa"]))
        assert fila.usuario == analista
        assert fila.rol == "Analista"
        assert fila.modulo == Modulo.EMPRESAS
        assert fila.ip
        assert fila.user_agent == AGENTE
        assert fila.fecha is not None

    def test_login_y_logout_con_jwt_quedan_en_autenticacion(self, db):
        clave = clave_segura()
        usuario = Usuario.objects.create_user(username="sesion_bc", email="sesion_bc@example.com",
                                              password=clave, nombre="Sesión")
        usuario.groups.add(Group.objects.get_or_create(name="Inversionista")[0])
        login = APIClient(HTTP_USER_AGENT=AGENTE).post(
            "/api/auth/login/", {"email": usuario.email, "password": clave}, format="json",
        )
        assert login.status_code == 200
        refresh = RefreshToken.for_user(usuario)
        cliente = APIClient(HTTP_USER_AGENT=AGENTE)
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
        assert cliente.post("/api/auth/logout/", {"refresh": str(refresh)}, format="json").status_code == 200

        [entrada] = BitacoraSistema.objects.filter(accion=Accion.LOGIN, usuario=usuario)
        [salida] = BitacoraSistema.objects.filter(accion=Accion.LOGOUT, usuario=usuario)
        for fila in (entrada, salida):
            assert fila.modulo == Modulo.AUTENTICACION
            assert fila.rol == "Inversionista"
            assert fila.user_agent == AGENTE


@pytest.mark.django_db
class TestConsultas:

    def test_ficha_de_empresa_registra_consulta(self, inversionista, empresa):
        respuesta = _cliente(inversionista).get(f"/api/empresas/{empresa.pk}/")
        assert respuesta.status_code == 200
        [fila] = BitacoraSistema.objects.filter(accion=Accion.CONSULTA)
        assert fila.tabla == "empresa"
        assert fila.id_registro == str(empresa.pk)
        assert fila.modulo == Modulo.EMPRESAS
        assert fila.rol == "Inversionista"
        assert fila.user_agent == AGENTE

    def test_el_listado_no_registra_consulta(self, inversionista, empresa):
        assert _cliente(inversionista).get("/api/empresas/").status_code == 200
        assert not BitacoraSistema.objects.filter(accion=Accion.CONSULTA).exists()

    def test_historico_de_indicadores_registra_consulta(self, analista, empresa):
        respuesta = _cliente(analista).get("/api/indicadores/historico/", {"empresa": empresa.pk})
        assert respuesta.status_code == 200
        [fila] = BitacoraSistema.objects.filter(accion=Accion.CONSULTA)
        assert fila.modulo == Modulo.INDICADORES
        assert fila.id_registro == str(empresa.pk)

    def test_proyeccion_de_empresa_y_sector_registran_consulta(self, inversionista, empresa, monkeypatch):
        from api.views import proyeccion as vista

        monkeypatch.setattr(vista.servicio, "version_activa", lambda: object())
        monkeypatch.setattr(vista.servicio, "respuesta_empresa", lambda version, emp: {"empresa": emp.codigo_bbv})
        monkeypatch.setattr(vista.servicio, "respuesta_sector", lambda version, sec: {"sector": sec.nombre})
        cliente = _cliente(inversionista)
        assert cliente.get(f"/api/proyeccion/empresas/{empresa.codigo_bbv}/").status_code == 200
        assert cliente.get(f"/api/proyeccion/sectores/{empresa.sector_id}/").status_code == 200
        filas = BitacoraSistema.objects.filter(accion=Accion.CONSULTA).order_by("id_bitacora")
        assert [(f.tabla, f.modulo) for f in filas] == [
            ("empresa", Modulo.PROYECCION), ("sector_empresa", Modulo.PROYECCION),
        ]

    def test_proyeccion_inexistente_no_registra_consulta(self, inversionista, monkeypatch):
        from api.views import proyeccion as vista

        monkeypatch.setattr(vista.servicio, "version_activa", lambda: object())
        assert _cliente(inversionista).get("/api/proyeccion/empresas/NOEXISTE/").status_code == 404
        assert not BitacoraSistema.objects.filter(accion=Accion.CONSULTA).exists()


@pytest.mark.django_db
class TestAccesoDenegado:

    def test_anonimo_401_queda_registrado_sin_usuario(self, db):
        assert APIClient(HTTP_USER_AGENT=AGENTE).get(URL).status_code == 401
        [fila] = BitacoraSistema.objects.filter(accion=Accion.ACCESO_DENEGADO)
        assert fila.usuario is None
        assert fila.rol == ""
        assert fila.modulo == Modulo.BITACORA
        assert fila.valor_nuevo == {"codigo": 401, "metodo": "GET", "ruta": URL}
        assert fila.user_agent == AGENTE

    def test_403_registra_usuario_y_rol_sin_el_token(self, analista):
        cliente = _cliente(analista)
        token = cliente._credentials["HTTP_AUTHORIZATION"].split()[1]
        assert cliente.get("/api/backups/").status_code == 403
        [fila] = BitacoraSistema.objects.filter(accion=Accion.ACCESO_DENEGADO)
        assert fila.usuario == analista
        assert fila.rol == "Analista"
        assert fila.modulo == Modulo.RESPALDOS
        texto = json.dumps([fila.valor_nuevo, fila.descripcion, fila.user_agent])
        assert token not in texto
        assert "Bearer" not in texto

    def test_token_invalido_401_no_guarda_el_token(self, db):
        cliente = APIClient(HTTP_USER_AGENT=AGENTE)
        cliente.credentials(HTTP_AUTHORIZATION="Bearer token-invalido-de-prueba")
        assert cliente.get("/api/empresas/").status_code == 401
        [fila] = BitacoraSistema.objects.filter(accion=Accion.ACCESO_DENEGADO)
        assert "token-invalido-de-prueba" not in json.dumps([fila.valor_nuevo, fila.descripcion])
        assert fila.modulo == Modulo.EMPRESAS


@pytest.mark.django_db
class TestFiltrosYOrden:

    @pytest.fixture
    def filas(self, admin_user, analista):
        from apps.audit.registro import registrar_evento

        registrar_evento("PROCESO", "prueba_orden", "1", usuario=admin_user, descripcion="b")
        registrar_evento("ALTA", "empresa", "2", usuario=analista)
        registrar_evento("CONSULTA", "empresa", "3", usuario=analista, modulo="proyeccion")

    def _resultados(self, consultor, **params):
        respuesta = _cliente(consultor).get(URL, params)
        assert respuesta.status_code == 200, respuesta.data
        return respuesta.data["results"]

    def test_filtro_por_rol(self, auditor, filas):
        resultados = self._resultados(auditor, rol="Analista")
        assert {r["id_registro"] for r in resultados} == {"2", "3"}
        assert all(r["rol"] == "Analista" for r in resultados)

    def test_filtro_por_modulo(self, auditor, filas):
        [fila] = self._resultados(auditor, modulo="proyeccion")
        assert fila["id_registro"] == "3"
        assert fila["modulo_display"] == "Proyección"

    def test_modulo_invalido_responde_400(self, auditor):
        assert _cliente(auditor).get(URL, {"modulo": "inventado"}).status_code == 400

    def test_ordenamiento_por_accion_y_usuario(self, auditor, filas):
        acciones = [r["accion"] for r in self._resultados(auditor, tabla="empresa", ordering="accion")]
        assert acciones == sorted(acciones)
        usuarios = [r["usuario_nombre"] for r in self._resultados(auditor, ordering="-usuario", page_size=100)]
        assert usuarios == sorted(usuarios, reverse=True)

    def test_ordenamiento_fuera_de_la_lista_blanca_se_ignora(self, auditor, filas):
        resultados = self._resultados(auditor, ordering="descripcion,ip")
        fechas = [r["fecha"] for r in resultados]
        assert fechas == sorted(fechas, reverse=True)

    def test_opciones_incluye_roles_y_modulos(self, auditor):
        datos = _cliente(auditor).get(URL + "opciones/").data
        assert [r["valor"] for r in datos["roles"]] == ["Administrador", "Analista", "Auditor", "Inversionista"]
        assert {m["valor"] for m in datos["modulos"]} == {
            "autenticacion", "empresas", "proyeccion", "indicadores", "reportes",
            "exportacion", "respaldos", "usuarios", "bitacora", "sistema",
        }
        assert {"ACCESO_DENEGADO", "CONSULTA", "EXPORTACION", "RESPALDO_RESTAURADO"} <= {
            a["valor"] for a in datos["acciones"]
        }

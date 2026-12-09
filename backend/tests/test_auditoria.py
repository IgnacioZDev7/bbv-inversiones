"""Pruebas de la bitácora de auditoría (BitacoraSistema).

Cubren: altas, bajas y modificaciones de los modelos auditados (con el
usuario, el origen, la IP y los valores anterior/nuevo), los eventos de
seguridad (inicio y cierre de sesión, intentos fallidos, cambio de rol y de
contraseña), la inmutabilidad de la bitácora, el contexto del usuario en hilos
y comandos, y el endpoint de consulta /api/auditoria/.
"""
import json
import threading
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

import pytest
from django.contrib import admin
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from api.views.auditoria import BitacoraFilter
from apps.accounts.models import Direccion, PerfilUsuario, Usuario
from apps.analytics import proyeccion as servicio_proyeccion
from apps.analytics.models import VersionModeloProyeccion
from apps.audit import senales
from apps.audit.contexto import contexto_actual, contexto_auditoria
from apps.audit.middleware import AuditoriaMiddleware
from apps.audit.models import BitacoraSistema, BitacoraInmutableError
from apps.audit.registro import registrar_evento, serializar_valor
from apps.financials.models import CuentaReporte, Empresa, ReporteFinanciero, SectorEmpresa
from apps.processing.models import ProcesoCarga
from tests.claves_prueba import clave_segura

Accion = BitacoraSistema.Accion
Origen = BitacoraSistema.Origen

CLAVE = clave_segura()
CLAVE_NUEVA = clave_segura()
CLAVE_INCORRECTA = clave_segura()
AGENTE = "Navegador-de-prueba/1.0"


# ──────────────────────────────────────────────────────────────
# Utilidades
# ──────────────────────────────────────────────────────────────

def _crear_usuario(username, grupo=None):
    usuario = Usuario.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=CLAVE,
        nombre=username.capitalize(),
        apellido_paterno="Prueba",
    )
    if grupo:
        usuario.groups.set([Group.objects.get_or_create(name=grupo)[0]])
    return usuario


def _cliente_jwt(usuario=None):
    """Cliente con un JWT real en la cabecera Authorization (sin force_authenticate)."""
    cliente = APIClient(HTTP_USER_AGENT=AGENTE)
    if usuario is not None:
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return cliente


def _filas(**filtros):
    return list(BitacoraSistema.objects.filter(**filtros).order_by("id_bitacora"))


def _todo_el_json():
    """Todos los valores guardados en la bitácora, como texto, para buscar fugas."""
    return json.dumps(
        list(BitacoraSistema.objects.values("valor_anterior", "valor_nuevo", "descripcion")),
        default=str,
    )


@pytest.fixture
def grupos(db):
    for nombre in ("Administrador", "Analista", "Auditor", "Inversionista"):
        Group.objects.get_or_create(name=nombre)


@pytest.fixture
def admin_user(grupos):
    return _crear_usuario("admin_aud", "Administrador")


@pytest.fixture
def auditor(grupos):
    return _crear_usuario("auditor_aud", "Auditor")


@pytest.fixture
def analista(grupos):
    return _crear_usuario("analista_aud", "Analista")


@pytest.fixture
def inversionista(grupos):
    return _crear_usuario("inversor_aud", "Inversionista")


@pytest.fixture
def sector(db):
    return SectorEmpresa.objects.create(nombre="Industrial")


@pytest.fixture
def empresa(sector):
    return Empresa.objects.create(nombre="Industrias Sur", codigo_bbv="ISU", sector=sector)


# ──────────────────────────────────────────────────────────────
# 1. Altas, bajas y modificaciones vía API
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestCambiosDeRegistrosViaApi:

    def test_alta_de_empresa_con_jwt_registra_al_usuario_y_el_valor_nuevo(self, admin_user, sector):
        respuesta = _cliente_jwt(admin_user).post(
            "/api/empresas/",
            {"nombre": "Nueva SA", "codigo_bbv": "NSA", "sector": sector.pk},
            format="json",
            REMOTE_ADDR="10.1.2.3",
        )
        assert respuesta.status_code == 201
        id_empresa = respuesta.data["id_empresa"]

        [fila] = _filas(tabla="empresa", accion=Accion.ALTA)
        assert fila.usuario == admin_user
        assert fila.usuario_nombre == "admin_aud"
        assert fila.id_registro == str(id_empresa)
        assert fila.origen == Origen.API
        assert fila.ip == "10.1.2.3"
        assert fila.user_agent == AGENTE
        assert fila.valor_anterior is None
        assert fila.valor_nuevo["nombre"] == "Nueva SA"
        assert fila.valor_nuevo["codigo_bbv"] == "NSA"
        assert fila.valor_nuevo["sector"] == sector.pk
        assert fila.fecha is not None

    def test_modificacion_guarda_solo_los_campos_cambiados(self, admin_user, empresa):
        respuesta = _cliente_jwt(admin_user).patch(
            f"/api/empresas/{empresa.pk}/", {"nombre": "Industrias del Sur"}, format="json"
        )
        assert respuesta.status_code == 200

        [fila] = _filas(tabla="empresa", accion=Accion.MODIFICACION)
        assert fila.usuario == admin_user
        assert fila.id_registro == str(empresa.pk)
        assert fila.valor_anterior == {"nombre": "Industrias Sur"}
        assert fila.valor_nuevo == {"nombre": "Industrias del Sur"}

    def test_modificacion_sin_cambios_reales_no_registra(self, admin_user, empresa):
        respuesta = _cliente_jwt(admin_user).patch(
            f"/api/empresas/{empresa.pk}/", {"nombre": "Industrias Sur"}, format="json"
        )
        assert respuesta.status_code == 200
        assert _filas(tabla="empresa", accion=Accion.MODIFICACION) == []

    def test_baja_guarda_la_instantanea_anterior(self, admin_user, empresa):
        respuesta = _cliente_jwt(admin_user).delete(f"/api/empresas/{empresa.pk}/")
        assert respuesta.status_code == 204

        [fila] = _filas(tabla="empresa", accion=Accion.BAJA)
        assert fila.usuario == admin_user
        assert fila.id_registro == str(empresa.pk)
        assert fila.valor_nuevo is None
        assert fila.valor_anterior["nombre"] == "Industrias Sur"
        assert fila.valor_anterior["codigo_bbv"] == "ISU"

    def test_el_usuario_del_bearer_token_no_queda_anonimo(self, analista):
        respuesta = _cliente_jwt(analista).post("/api/sectores/", {"nombre": "Servicios"}, format="json")
        assert respuesta.status_code == 201
        [fila] = _filas(tabla="sector_empresa", accion=Accion.ALTA, id_registro=str(respuesta.data["id_sector"]))
        assert fila.usuario_id == analista.pk

    def test_baja_en_cascada_registra_los_reportes_auditados(self, admin_user, empresa):
        ReporteFinanciero.objects.create(
            empresa=empresa, gestion=2026, trimestre=3, tipo_periodo="TRIMESTRAL", url_pdf="https://x.bo/a.pdf"
        )
        _cliente_jwt(admin_user).delete(f"/api/empresas/{empresa.pk}/")
        [fila] = _filas(tabla="reporte_financiero", accion=Accion.BAJA)
        assert fila.usuario == admin_user
        assert fila.valor_anterior["gestion"] == 2026


# ──────────────────────────────────────────────────────────────
# 2. Usuarios: contraseñas, roles y sesiones
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestEventosDeUsuarios:

    def test_alta_de_usuario_no_guarda_la_contrasena(self, grupos):
        usuario = _crear_usuario("nuevo_aud")
        [fila] = _filas(tabla="usuario", accion=Accion.ALTA, id_registro=str(usuario.pk))
        assert "password" not in fila.valor_nuevo
        assert "last_login" not in fila.valor_nuevo
        assert fila.valor_nuevo["username"] == "nuevo_aud"
        assert usuario.password not in _todo_el_json()

    def test_cambio_de_contrasena_se_registra_sin_valores(self, inversionista):
        hash_anterior = inversionista.password
        respuesta = _cliente_jwt(inversionista).post(
            "/api/auth/password/change/",
            {"old_password": CLAVE, "new_password1": CLAVE_NUEVA, "new_password2": CLAVE_NUEVA},
            format="json",
        )
        assert respuesta.status_code == 200
        inversionista.refresh_from_db()

        [fila] = _filas(accion=Accion.CAMBIO_CONTRASENA)
        assert fila.usuario == inversionista
        assert fila.tabla == "usuario"
        assert fila.id_registro == str(inversionista.pk)
        assert fila.valor_anterior is None
        assert fila.valor_nuevo is None
        # Ni el hash viejo ni el nuevo, ni la clave en claro, aparecen en la bitácora.
        texto = _todo_el_json()
        for secreto in (hash_anterior, inversionista.password, CLAVE, CLAVE_NUEVA):
            assert secreto not in texto
        # El cambio de contraseña no genera además una MODIFICACION con el campo password.
        for fila_mod in _filas(tabla="usuario", accion=Accion.MODIFICACION):
            assert "password" not in (fila_mod.valor_nuevo or {})

    def test_rehash_de_contrasena_al_iniciar_sesion_no_es_un_cambio(self, inversionista):
        # Hash con un algoritmo que no es el preferido: check_password lo
        # reemplaza (setter de Django: save(update_fields=["password"]) con
        # _password en None).
        Usuario.objects.filter(pk=inversionista.pk).update(password=make_password(CLAVE, hasher="pbkdf2_sha1"))
        inversionista.refresh_from_db()
        hash_anterior = inversionista.password
        antes = BitacoraSistema.objects.count()

        assert inversionista.check_password(CLAVE)

        inversionista.refresh_from_db()
        assert inversionista.password != hash_anterior
        assert not inversionista.password.startswith("pbkdf2_sha1$")
        assert _filas(accion=Accion.CAMBIO_CONTRASENA) == []
        assert BitacoraSistema.objects.count() == antes

    def test_set_password_con_update_fields_es_un_cambio_de_contrasena(self, inversionista):
        inversionista.set_password(CLAVE_NUEVA)
        inversionista.save(update_fields=["password"])
        [fila] = _filas(accion=Accion.CAMBIO_CONTRASENA)
        assert fila.id_registro == str(inversionista.pk)
        assert CLAVE_NUEVA not in _todo_el_json()
        assert inversionista.password not in _todo_el_json()

    def test_grupos_sin_cambios_no_registran_cambio_de_rol_aunque_la_base_ordene_distinto(self, inversionista):
        # Python ordena las mayúsculas antes que las minúsculas; la intercalación
        # de la base puede no hacerlo. Ambos lados se comparan ordenados en Python.
        inversionista.groups.set([Group.objects.create(name="alfa"), Group.objects.create(name="Beta")])
        antes = BitacoraSistema.objects.filter(accion=Accion.CAMBIO_ROL).count()
        senales._registrar_cambio_de_rol(inversionista.pk, ["alfa", "Beta"])
        assert BitacoraSistema.objects.filter(accion=Accion.CAMBIO_ROL).count() == antes

    def test_cambio_de_grupo_registra_un_solo_cambio_de_rol(self, admin_user, inversionista):
        respuesta = _cliente_jwt(admin_user).post(
            f"/api/usuarios/{inversionista.pk}/cambiar-grupo/", {"nombre_grupo": "Analista"}, format="json"
        )
        assert respuesta.status_code == 200

        [fila] = _filas(accion=Accion.CAMBIO_ROL, id_registro=str(inversionista.pk), usuario=admin_user)
        assert fila.tabla == "usuario"
        assert fila.valor_anterior == {"grupos": ["Inversionista"]}
        assert fila.valor_nuevo == {"grupos": ["Analista"]}

    def test_cambio_de_grupo_sin_contexto_se_registra_como_comando(self, inversionista):
        inversionista.groups.add(Group.objects.get(name="Auditor"))
        fila = _filas(accion=Accion.CAMBIO_ROL, id_registro=str(inversionista.pk))[-1]
        assert fila.usuario is None
        assert fila.origen == Origen.COMANDO
        assert fila.valor_anterior == {"grupos": ["Inversionista"]}
        assert fila.valor_nuevo == {"grupos": ["Auditor", "Inversionista"]}

    def test_modificacion_de_usuario_ignora_last_login(self, inversionista):
        inversionista.last_login = timezone.now()
        inversionista.save()
        assert _filas(tabla="usuario", accion=Accion.MODIFICACION) == []

    def test_login_exitoso_registra_al_usuario(self, inversionista):
        respuesta = APIClient(HTTP_USER_AGENT=AGENTE).post(
            "/api/auth/login/", {"email": inversionista.email, "password": CLAVE}, format="json"
        )
        assert respuesta.status_code == 200
        [fila] = _filas(accion=Accion.LOGIN)
        assert fila.usuario == inversionista
        assert fila.origen == Origen.API
        assert fila.user_agent == AGENTE
        assert fila.ip

    def test_login_fallido_no_guarda_la_contrasena(self, inversionista):
        respuesta = APIClient().post(
            "/api/auth/login/", {"email": inversionista.email, "password": CLAVE_INCORRECTA}, format="json"
        )
        assert respuesta.status_code == 400
        [fila] = _filas(accion=Accion.LOGIN_FALLIDO)
        assert fila.usuario is None
        assert inversionista.email in fila.descripcion
        assert CLAVE_INCORRECTA not in _todo_el_json()

    def test_logout_con_jwt_registra_al_usuario(self, inversionista):
        refresh = RefreshToken.for_user(inversionista)
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
        respuesta = cliente.post("/api/auth/logout/", {"refresh": str(refresh)}, format="json")
        assert respuesta.status_code == 200
        [fila] = _filas(accion=Accion.LOGOUT)
        assert fila.usuario == inversionista

    def test_eliminar_al_usuario_conserva_su_nombre_en_la_bitacora(self, admin_user):
        respuesta = _cliente_jwt(admin_user).post("/api/sectores/", {"nombre": "Minería"}, format="json")
        admin_user.delete()
        [fila] = _filas(tabla="sector_empresa", accion=Accion.ALTA, id_registro=str(respuesta.data["id_sector"]))
        assert fila.usuario is None
        assert fila.usuario_nombre == "admin_aud"

    def test_eliminar_un_usuario_con_filas_previas_no_choca_con_la_inmutabilidad(self, admin_user, analista):
        _cliente_jwt(analista).post("/api/sectores/", {"nombre": "Energía"}, format="json")
        filas_del_analista = [f.pk for f in _filas(usuario=analista)]
        assert filas_del_analista
        total = BitacoraSistema.objects.count()

        respuesta = _cliente_jwt(admin_user).delete(f"/api/usuarios/{analista.pk}/")

        assert respuesta.status_code == 204
        connection.check_constraints()
        # Las filas previas siguen ahí: solo pierden la FK y conservan el nombre.
        for fila in BitacoraSistema.objects.filter(pk__in=filas_del_analista):
            assert fila.usuario_id is None
            assert fila.usuario_nombre == "analista_aud"
        assert BitacoraSistema.objects.count() > total
        [baja] = _filas(tabla="usuario", accion=Accion.BAJA, id_registro=str(analista.pk))
        assert baja.usuario == admin_user

    def test_el_usuario_que_se_elimina_a_si_mismo_no_deja_la_fk_colgando(self, inversionista):
        id_usuario = inversionista.pk
        with contexto_auditoria(usuario=inversionista, origen=Origen.ADMIN):
            inversionista.delete()

        # Con la FK diferida, una fila que apunte al usuario borrado fallaría al confirmar.
        connection.check_constraints()
        [baja] = _filas(tabla="usuario", accion=Accion.BAJA, id_registro=str(id_usuario))
        assert baja.usuario_id is None
        assert baja.usuario_nombre == "inversor_aud"
        # Las bajas en cascada (perfil) tampoco referencian al usuario borrado.
        [perfil] = _filas(tabla=PerfilUsuario._meta.db_table, accion=Accion.BAJA)
        assert perfil.usuario_id is None
        assert perfil.usuario_nombre == "inversor_aud"


# ──────────────────────────────────────────────────────────────
# 2b. Datos personales protegidos
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestDatosPersonales:

    CI = "9988776LP"
    CELULAR = "71234567"
    NACIMIENTO = date(1987, 11, 23)

    def _sin_fugas(self, *valores):
        texto = _todo_el_json()
        for valor in valores:
            assert str(valor) not in texto

    def test_alta_y_baja_de_usuario_omiten_ci_celular_y_fecha_de_nacimiento(self, grupos):
        usuario = _crear_usuario("personal_aud")
        usuario.ci, usuario.celular, usuario.fecha_nacimiento = self.CI, self.CELULAR, self.NACIMIENTO
        usuario.save()
        id_usuario = usuario.pk
        usuario.delete()

        [alta] = _filas(tabla="usuario", accion=Accion.ALTA, id_registro=str(id_usuario))
        [baja] = _filas(tabla="usuario", accion=Accion.BAJA, id_registro=str(id_usuario))
        for campo in ("ci", "celular", "fecha_nacimiento"):
            assert campo not in alta.valor_nuevo
            assert campo not in baja.valor_anterior
        assert baja.valor_anterior["username"] == "personal_aud"
        self._sin_fugas(self.CI, self.CELULAR, self.NACIMIENTO.isoformat())

    def test_modificacion_de_datos_personales_registra_el_campo_sin_valores(self, grupos):
        usuario = _crear_usuario("personal_aud")
        usuario.ci, usuario.celular, usuario.nombre = self.CI, self.CELULAR, "Otro nombre"
        usuario.save()

        [fila] = _filas(tabla="usuario", accion=Accion.MODIFICACION)
        assert fila.valor_anterior == {"nombre": "Personal_aud"}
        assert fila.valor_nuevo == {"nombre": "Otro nombre"}
        assert "ci" in fila.descripcion and "celular" in fila.descripcion
        self._sin_fugas(self.CI, self.CELULAR)

    def test_direccion_no_guarda_el_domicilio(self, grupos):
        usuario = _crear_usuario("personal_aud")
        direccion = Direccion.objects.create(
            usuario=usuario, zona="Zona Calacoto", calle="Calle Bolívar", numero="742-B", referencia="Portón azul"
        )
        direccion.calle = "Avenida Ballivián"
        direccion.save()
        direccion.delete()

        [alta] = _filas(tabla=Direccion._meta.db_table, accion=Accion.ALTA)
        [mod] = _filas(tabla=Direccion._meta.db_table, accion=Accion.MODIFICACION)
        [baja] = _filas(tabla=Direccion._meta.db_table, accion=Accion.BAJA)
        for campo in ("zona", "calle", "numero", "referencia"):
            assert campo not in alta.valor_nuevo
            assert campo not in baja.valor_anterior
        assert alta.valor_nuevo["usuario"] == usuario.pk
        assert mod.valor_anterior == {} and mod.valor_nuevo == {}
        assert "calle" in mod.descripcion
        # El número lleva letra: un "742" suelto podía aparecer dentro de un id autoincremental.
        self._sin_fugas("Calacoto", "Bolívar", "Ballivián", "742-B", "Portón azul")

    def test_perfil_no_guarda_la_biografia(self, grupos):
        usuario = _crear_usuario("personal_aud")
        perfil = PerfilUsuario.objects.get(usuario=usuario)
        perfil.biografia = "Vivo con mi familia en Sopocachi"
        perfil.save()

        [mod] = _filas(tabla=PerfilUsuario._meta.db_table, accion=Accion.MODIFICACION)
        assert "biografia" in mod.descripcion
        assert "biografia" not in (mod.valor_nuevo or {})
        [alta] = _filas(tabla=PerfilUsuario._meta.db_table, accion=Accion.ALTA)
        assert "biografia" not in alta.valor_nuevo
        self._sin_fugas("Sopocachi")


# ──────────────────────────────────────────────────────────────
# 3. Alcance: modelos auditados, serialización y secretos
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestAlcanceYSerializacion:

    def test_modelos_derivados_no_se_auditan(self, empresa):
        reporte = ReporteFinanciero.objects.create(
            empresa=empresa, gestion=2026, trimestre=2, tipo_periodo="TRIMESTRAL", url_pdf="https://x.bo/b.pdf"
        )
        antes = BitacoraSistema.objects.count()
        CuentaReporte.objects.create(reporte=reporte, codigo="1000000", nombre="Activo", valor=Decimal("10.50"))
        ProcesoCarga.objects.create(empresa=empresa, reporte=reporte, tipo_proceso="descarga", estado="exitoso")
        assert BitacoraSistema.objects.count() == antes
        assert not BitacoraSistema.objects.filter(tabla__in=["cuenta_reporte", "proceso_carga"]).exists()

    def test_cambios_sin_peticion_quedan_como_comando_sin_usuario(self, sector):
        Empresa.objects.create(nombre="Desde shell", codigo_bbv="SHL", sector=sector)
        [fila] = _filas(tabla="empresa", accion=Accion.ALTA)
        assert fila.usuario is None
        assert fila.origen == Origen.COMANDO
        assert fila.ip is None

    def test_reporte_no_compara_ni_copia_los_datos_extraidos(self, empresa):
        reporte = ReporteFinanciero.objects.create(
            empresa=empresa, gestion=2026, trimestre=1, tipo_periodo="TRIMESTRAL", url_pdf="https://x.bo/c.pdf",
            datos_extraidos_json={"cuentas": ["x" * 50] * 200, "total_activo": 100},
        )
        [alta] = _filas(tabla="reporte_financiero", accion=Accion.ALTA)
        assert "datos_extraidos_json" not in alta.valor_nuevo

        reporte.datos_extraidos_json = {"cuentas": ["x" * 50] * 200, "total_activo": 250}
        reporte.estado_procesamiento = "PROCESADO"
        reporte.fecha_publicacion = timezone.localdate()
        with CaptureQueriesContext(connection) as consultas:
            reporte.save()

        lecturas = [c["sql"] for c in consultas.captured_queries if c["sql"].lstrip().upper().startswith("SELECT")]
        assert lecturas, "pre_save debe leer la fila previa"
        assert all("datos_extraidos_json" not in sql for sql in lecturas)
        [fila] = _filas(tabla="reporte_financiero", accion=Accion.MODIFICACION)
        assert fila.valor_anterior == {"estado_procesamiento": "PENDIENTE", "fecha_publicacion": None}
        assert fila.valor_nuevo == {
            "estado_procesamiento": "PROCESADO", "fecha_publicacion": timezone.localdate().isoformat(),
        }

        # Cambiar solo los datos extraídos no genera una modificación.
        reporte.datos_extraidos_json = {"total_activo": 999}
        reporte.save()
        assert len(_filas(tabla="reporte_financiero", accion=Accion.MODIFICACION)) == 1

    def test_json_pequeno_solo_guarda_las_claves_cambiadas(self):
        version = VersionModeloProyeccion.objects.create(
            etiqueta="2026-T2", receta="mlp", fecha_entrenamiento=timezone.now(), datos_hasta="2026-T2",
            snapshot_sha256="b" * 64, metricas={"mae": 0.05, "rmse": 0.07}, pesos=b"",
        )
        version.metricas = {"mae": 0.04, "rmse": 0.07}
        version.save()
        [fila] = _filas(tabla="version_modelo_proyeccion", accion=Accion.MODIFICACION)
        assert fila.valor_anterior == {"metricas": {"mae": 0.05}}
        assert fila.valor_nuevo == {"metricas": {"mae": 0.04}}

    def test_serializacion_segura_de_tipos(self):
        import uuid
        from datetime import date, datetime

        assert serializar_valor(Decimal("12.50")) == "12.50"
        assert serializar_valor(date(2026, 9, 30)) == "2026-09-30"
        assert serializar_valor(datetime(2026, 9, 30, 10, 0)).startswith("2026-09-30T10:00")
        assert serializar_valor(uuid.UUID(int=1)) == "00000000-0000-0000-0000-000000000001"
        assert serializar_valor(b"\x00\x01") == "[binario: 2 bytes]"
        assert serializar_valor({"a": Decimal("1.5"), "b": [date(2026, 1, 1)]}) == {"a": "1.5", "b": ["2026-01-01"]}

    def test_version_del_modelo_omite_pesos_y_json_pesados(self, admin_user):
        version = VersionModeloProyeccion.objects.create(
            etiqueta="2026-T3", receta="mlp", fecha_entrenamiento=timezone.now(), datos_hasta="2026-T3",
            snapshot_sha256="a" * 64, estado=VersionModeloProyeccion.Estado.CANDIDATA,
            metricas={"mae": 0.03}, pesos=b"pesos-secretos", proyecciones={"empresas": {"DIN": {}}},
            validacion={"empresas": {}}, escalador={"centro": [0]}, bandas={"1": {}},
        )
        [alta] = _filas(tabla="version_modelo_proyeccion", accion=Accion.ALTA)
        for campo in ("pesos", "proyecciones", "validacion", "escalador", "bandas"):
            assert campo not in alta.valor_nuevo
        assert alta.valor_nuevo["metricas"] == {"mae": 0.03}
        assert alta.valor_nuevo["estado"] == "CANDIDATA"

        version.estado = VersionModeloProyeccion.Estado.ACTIVA
        version.activada_por = admin_user
        version.motivo_decision = "Mejor MAE"
        version.save(update_fields=["estado", "activada_por", "motivo_decision"])
        [mod] = _filas(tabla="version_modelo_proyeccion", accion=Accion.MODIFICACION)
        assert mod.valor_anterior == {"estado": "CANDIDATA", "activada_por": None, "motivo_decision": ""}
        assert mod.valor_nuevo == {"estado": "ACTIVA", "activada_por": admin_user.pk, "motivo_decision": "Mejor MAE"}


# ──────────────────────────────────────────────────────────────
# 4. Inmutabilidad
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestInmutabilidad:

    @pytest.fixture
    def fila(self, sector):
        return BitacoraSistema.objects.get(tabla="sector_empresa", accion=Accion.ALTA)

    def test_no_se_puede_modificar_una_fila(self, fila):
        fila.descripcion = "alterada"
        with pytest.raises(BitacoraInmutableError):
            fila.save()

    def test_no_se_puede_eliminar_una_fila(self, fila):
        with pytest.raises(BitacoraInmutableError):
            fila.delete()

    def test_no_se_puede_modificar_ni_eliminar_en_bloque(self, fila):
        with pytest.raises(BitacoraInmutableError):
            BitacoraSistema.objects.filter(pk=fila.pk).update(descripcion="alterada")
        with pytest.raises(BitacoraInmutableError):
            BitacoraSistema.objects.filter(pk=fila.pk).delete()
        fila.refresh_from_db()
        assert fila.descripcion != "alterada"

    def test_admin_de_django_es_solo_lectura(self, admin_user, fila):
        modelo_admin = admin.site._registry[BitacoraSistema]
        peticion = RequestFactory().get("/admin/")
        peticion.user = Usuario.objects.create_superuser("super_aud", "super@example.com", CLAVE)
        assert modelo_admin.has_add_permission(peticion) is False
        assert modelo_admin.has_change_permission(peticion, fila) is False
        assert modelo_admin.has_delete_permission(peticion, fila) is False
        assert modelo_admin.has_view_permission(peticion, fila) is True


# ──────────────────────────────────────────────────────────────
# 5. Contexto: middleware, hilos, comandos y pipeline
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestContexto:

    def test_middleware_distingue_admin_y_api(self):
        vistos = []
        middleware = AuditoriaMiddleware(lambda peticion: vistos.append(contexto_actual()) or "ok")
        fabrica = RequestFactory()
        middleware(fabrica.get("/admin/financials/", HTTP_USER_AGENT=AGENTE))
        middleware(fabrica.get("/api/empresas/"))
        assert [c["origen"] for c in vistos] == [Origen.ADMIN, Origen.API]
        assert vistos[0]["user_agent"] == AGENTE
        # Fuera de la petición el contexto vuelve al de comando.
        assert contexto_actual()["origen"] == Origen.COMANDO

    def test_el_contexto_se_propaga_al_hilo_del_reentrenamiento(self, admin_user, monkeypatch):
        vistos = []
        listo = threading.Event()

        def falso_reentrenamiento(id_ejecucion, id_usuario):
            vistos.append(contexto_actual())
            listo.set()

        monkeypatch.setattr(servicio_proyeccion, "ejecutar_reentrenamiento", falso_reentrenamiento)
        with contexto_auditoria(usuario=admin_user, origen=Origen.API):
            servicio_proyeccion._lanzar_en_hilo(1, admin_user.pk)
        assert listo.wait(5)
        assert vistos[0]["usuario"] == admin_user

    def test_el_reentrenamiento_registra_la_version_con_quien_lo_lanzo(self, admin_user, monkeypatch):
        from tests.test_proyeccion_api import _datos_version

        evaluacion = {"puntaje_retadora": 0.03, "puntaje_campeona": None}
        monkeypatch.setattr(servicio_proyeccion, "_entrenar_retadora", lambda campeona: (_datos_version(), evaluacion))
        ejecucion = servicio_proyeccion.crear_ejecucion()
        servicio_proyeccion.ejecutar_reentrenamiento(ejecucion.pk, admin_user.pk, cerrar_conexion=False)

        filas = _filas(tabla="version_modelo_proyeccion")
        assert filas, "el reentrenamiento debe dejar rastro de la versión creada"
        for fila in filas:
            assert fila.usuario == admin_user
            assert fila.origen == Origen.PIPELINE

    def test_run_pipeline_registra_un_evento_resumen(self, empresa):
        resultado = {"success": True, "report_id": 1}
        with mock.patch("apps.financials.management.commands.run_pipeline.FinancialPipeline") as clase:
            clase.return_value.procesar_reporte.return_value = resultado
            call_command("run_pipeline", gestion=2026, trimestre=3, stdout=mock.MagicMock())
        [fila] = _filas(accion=Accion.PROCESO)
        assert fila.origen == Origen.PIPELINE
        assert fila.usuario is None
        assert fila.valor_nuevo["gestion"] == 2026
        assert fila.valor_nuevo["trimestre"] == 3
        assert fila.valor_nuevo["exitos"] == 1
        assert fila.valor_nuevo["fallos"] == 0
        assert fila.valor_nuevo["estado"] == "completado"

    def test_run_pipeline_registra_el_evento_aunque_falle_y_relanza_el_error(self, empresa):
        with mock.patch("apps.financials.management.commands.run_pipeline.FinancialPipeline") as clase:
            clase.return_value.procesar_reporte.side_effect = RuntimeError("sin conexión a la BBV")
            with pytest.raises(RuntimeError, match="sin conexión a la BBV"):
                call_command("run_pipeline", gestion=2026, trimestre=3, stdout=mock.MagicMock())
        [fila] = _filas(accion=Accion.PROCESO)
        assert fila.origen == Origen.PIPELINE
        assert fila.valor_nuevo["estado"] == "error"
        assert fila.valor_nuevo["gestion"] == 2026
        assert fila.valor_nuevo["trimestre"] == 3
        assert "RuntimeError" in fila.descripcion

    def test_registrar_evento_manual(self, admin_user):
        with contexto_auditoria(usuario=admin_user, origen=Origen.PIPELINE):
            fila = registrar_evento(Accion.PROCESO, "reporte_financiero", descripcion="Prueba")
        assert fila.usuario == admin_user
        assert fila.origen == Origen.PIPELINE


# ──────────────────────────────────────────────────────────────
# 6. API /api/auditoria/
# ──────────────────────────────────────────────────────────────

URL = "/api/auditoria/"


@pytest.mark.django_db
class TestApiPermisos:

    def test_anonimo_recibe_401(self):
        assert APIClient().get(URL).status_code == 401

    @pytest.mark.parametrize("fixture", ["analista", "inversionista"])
    def test_otros_roles_reciben_403(self, request, fixture):
        usuario = request.getfixturevalue(fixture)
        assert _cliente_jwt(usuario).get(URL).status_code == 403
        assert _cliente_jwt(usuario).get(URL + "opciones/").status_code == 403

    @pytest.mark.parametrize("fixture", ["admin_user", "auditor"])
    def test_administrador_y_auditor_pueden_consultar(self, request, fixture):
        usuario = request.getfixturevalue(fixture)
        respuesta = _cliente_jwt(usuario).get(URL)
        assert respuesta.status_code == 200
        assert {"count", "next", "previous", "results"} <= set(respuesta.data)

    def test_no_hay_endpoints_de_escritura(self, admin_user, sector):
        fila = BitacoraSistema.objects.first()
        cliente = _cliente_jwt(admin_user)
        assert cliente.post(URL, {"accion": "ALTA"}, format="json").status_code == 405
        assert cliente.put(f"{URL}{fila.pk}/", {}, format="json").status_code == 405
        assert cliente.patch(f"{URL}{fila.pk}/", {}, format="json").status_code == 405
        assert cliente.delete(f"{URL}{fila.pk}/").status_code == 405
        assert BitacoraSistema.objects.filter(pk=fila.pk).exists()


@pytest.mark.django_db
class TestApiConsulta:

    @pytest.fixture
    def datos(self, admin_user, analista, sector):
        cliente = _cliente_jwt(analista)
        alta = cliente.post("/api/empresas/", {"nombre": "Alfa", "codigo_bbv": "ALF", "sector": sector.pk},
                            format="json")
        id_empresa = alta.data["id_empresa"]
        cliente.patch(f"/api/empresas/{id_empresa}/", {"nombre": "Alfa Bolivia"}, format="json")
        _cliente_jwt(admin_user).delete(f"/api/empresas/{id_empresa}/")
        return {"id_empresa": id_empresa}

    def _resultados(self, consultor, **params):
        respuesta = _cliente_jwt(consultor).get(URL, params)
        assert respuesta.status_code == 200, respuesta.data
        return respuesta.data["results"]

    def test_ordenado_por_fecha_descendente(self, auditor, datos):
        resultados = self._resultados(auditor, tabla="empresa")
        assert [r["accion"] for r in resultados] == ["BAJA", "MODIFICACION", "ALTA"]
        fechas = [r["fecha"] for r in resultados]
        assert fechas == sorted(fechas, reverse=True)

    def test_forma_de_cada_fila(self, auditor, datos, analista):
        fila = self._resultados(auditor, tabla="empresa", accion="ALTA")[0]
        for campo in ("id_bitacora", "fecha", "usuario", "usuario_nombre", "accion", "accion_display",
                      "tabla", "id_registro", "origen", "origen_display", "ip", "user_agent", "descripcion"):
            assert campo in fila
        assert fila["usuario"] == analista.pk
        assert fila["usuario_nombre"] == "analista_aud"

    def test_filtro_por_accion_y_registro(self, auditor, datos):
        resultados = self._resultados(auditor, accion="MODIFICACION", registro=str(datos["id_empresa"]))
        assert len(resultados) == 1
        assert resultados[0]["tabla"] == "empresa"

    def test_filtro_por_usuario_id_y_texto(self, auditor, datos, admin_user):
        por_id = self._resultados(auditor, tabla="empresa", usuario=str(admin_user.pk))
        assert [r["accion"] for r in por_id] == ["BAJA"]
        por_texto = self._resultados(auditor, tabla="empresa", usuario="analista")
        assert {r["accion"] for r in por_texto} == {"ALTA", "MODIFICACION"}

    def test_filtro_por_rango_de_fechas(self, auditor, datos):
        hoy = timezone.localdate()
        assert self._resultados(auditor, tabla="empresa", desde=hoy.isoformat(), hasta=hoy.isoformat())
        manana = (hoy + timedelta(days=1)).isoformat()
        assert self._resultados(auditor, tabla="empresa", desde=manana) == []
        ayer = (hoy - timedelta(days=1)).isoformat()
        assert self._resultados(auditor, tabla="empresa", hasta=ayer) == []

    def test_fecha_invalida_responde_400(self, auditor):
        assert _cliente_jwt(auditor).get(URL, {"desde": "no-es-fecha"}).status_code == 400

    def test_filtro_por_fechas_respeta_los_limites_del_dia_local(self, auditor):
        zona = timezone.get_default_timezone()
        momentos = {
            "antes": datetime(2026, 3, 9, 23, 59, 59, tzinfo=zona),
            "inicio": datetime(2026, 3, 10, 0, 0, 0, tzinfo=zona),
            "fin": datetime(2026, 3, 10, 23, 59, 59, 999999, tzinfo=zona),
            "despues": datetime(2026, 3, 11, 0, 0, 0, tzinfo=zona),
        }
        for nombre, momento in momentos.items():
            BitacoraSistema.objects.create(fecha=momento, accion=Accion.PROCESO, tabla="prueba_fechas",
                                           id_registro=nombre)
        resultados = self._resultados(auditor, tabla="prueba_fechas", desde="2026-03-10", hasta="2026-03-10")
        assert {r["id_registro"] for r in resultados} == {"inicio", "fin"}
        resultados = self._resultados(auditor, tabla="prueba_fechas", desde="2026-03-11")
        assert {r["id_registro"] for r in resultados} == {"despues"}
        resultados = self._resultados(auditor, tabla="prueba_fechas", hasta="2026-03-09")
        assert {r["id_registro"] for r in resultados} == {"antes"}

    def test_filtro_por_fechas_compara_la_columna_sin_convertirla(self):
        filtro = BitacoraFilter({"desde": "2026-03-10", "hasta": "2026-03-10"}, queryset=BitacoraSistema.objects.all())
        sql = str(filtro.qs.query).upper()
        # Sin conversión de la columna (AT TIME ZONE / ::date) se puede usar el índice de fecha.
        assert "AT TIME ZONE" not in sql
        assert "::DATE" not in sql

    def test_hasta_en_la_fecha_maxima_no_aplica_limite_superior(self, auditor, datos):
        # 9999-12-31 + 1 día desborda date: el filtro debe quedar sin límite superior.
        resultados = self._resultados(auditor, tabla="empresa", hasta="9999-12-31")
        assert {r["accion"] for r in resultados} == {"ALTA", "MODIFICACION", "BAJA"}

    def test_rango_completo_con_fechas_extremas(self, auditor, datos):
        resultados = self._resultados(auditor, tabla="empresa", desde="0001-01-01", hasta="9999-12-31")
        assert {r["accion"] for r in resultados} == {"ALTA", "MODIFICACION", "BAJA"}

    @pytest.mark.parametrize("zona", ["America/La_Paz", "Asia/Tokyo"])
    def test_desde_en_la_fecha_minima_no_aplica_limite_inferior(self, auditor, datos, zona, settings):
        # Con una zona horaria al este de UTC, 0001-01-01 00:00 local cae antes
        # del primer instante representable en UTC: sin límite inferior.
        settings.TIME_ZONE = zona
        resultados = self._resultados(auditor, tabla="empresa", desde="0001-01-01")
        assert {r["accion"] for r in resultados} == {"ALTA", "MODIFICACION", "BAJA"}

    def test_desde_minimo_fuera_del_rango_utc_no_filtra_por_fecha(self, settings):
        # 0001-01-01 00:00 en Asia/Tokyo (+09:18:59 en esa época) no existe en UTC.
        settings.TIME_ZONE = "Asia/Tokyo"
        filtro = BitacoraFilter({"desde": "0001-01-01"}, queryset=BitacoraSistema.objects.all())
        assert "WHERE" not in str(filtro.qs.query)

    def test_filtro_con_fechas_extremas_no_filtra_por_fecha(self, settings):
        settings.TIME_ZONE = "Asia/Tokyo"
        filtro = BitacoraFilter({"desde": "0001-01-01", "hasta": "9999-12-31"},
                                queryset=BitacoraSistema.objects.all())
        assert "WHERE" not in str(filtro.qs.query)

    def test_hasta_en_el_penultimo_dia_sigue_filtrando(self):
        filtro = BitacoraFilter({"hasta": "9999-12-30"}, queryset=BitacoraSistema.objects.all())
        assert "WHERE" in str(filtro.qs.query)

    def test_usuario_con_digitos_no_decimales_no_da_500(self, auditor):
        respuesta = _cliente_jwt(auditor).get(URL, {"usuario": "²"})
        assert respuesta.status_code == 200
        assert respuesta.data["results"] == []

    def test_texto_libre(self, auditor, datos):
        resultados = self._resultados(auditor, texto="sector_emp")
        assert resultados and all(r["tabla"] == "sector_empresa" for r in resultados)
        registrar_evento(Accion.PROCESO, "reporte_financiero", descripcion="Pipeline de reportes 2026-T3")
        [fila] = self._resultados(auditor, texto="pipeline de REPORTES")
        assert fila["accion"] == "PROCESO"
        assert self._resultados(auditor, texto="no-existe-en-ningun-lado") == []

    def test_detalle_con_diferencias(self, auditor, datos):
        [mod] = self._resultados(auditor, tabla="empresa", accion="MODIFICACION")
        respuesta = _cliente_jwt(auditor).get(f"{URL}{mod['id_bitacora']}/")
        assert respuesta.status_code == 200
        assert respuesta.data["valor_anterior"] == {"nombre": "Alfa"}
        assert respuesta.data["valor_nuevo"] == {"nombre": "Alfa Bolivia"}
        assert respuesta.data["cambios"] == [{"campo": "nombre", "anterior": "Alfa", "nuevo": "Alfa Bolivia"}]

    def test_opciones_para_los_filtros(self, auditor, datos):
        respuesta = _cliente_jwt(auditor).get(URL + "opciones/")
        assert respuesta.status_code == 200
        assert "empresa" in respuesta.data["tablas"]
        valores = {a["valor"] for a in respuesta.data["acciones"]}
        assert {"ALTA", "BAJA", "MODIFICACION", "LOGIN", "CAMBIO_ROL"} <= valores
        assert {o["valor"] for o in respuesta.data["origenes"]} == {"api", "admin", "comando", "pipeline"}

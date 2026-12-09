"""Matriz de permisos por rol: una prueba por celda (fila × rol).

Filas (cada una con uno o más endpoints reales y representativos):

| Fila             | Admin | Analista | Inversionista | Auditor |
| ver              | sí    | sí       | sí            | sí      |
| exportar         | sí    | sí       | sí            | sí      |
| crear_editar     | sí    | sí       | no            | no      |
| borrar           | sí    | no       | no            | no      |
| pipeline         | sí    | sí       | no            | no      |
| auditoria        | sí    | no       | no            | sí      |
| usuarios_backups | sí    | no       | no            | no      |
| reentrenar       | sí    | no       | no            | no      |

Columnas extra: un usuario autenticado sin rol (solo lectura: ver y
exportar) y un cliente sin sesión (siempre 401). Lo prohibido responde 403.

Ninguna prueba dispara trabajo real: el pipeline, el recálculo de
indicadores, el hilo del reentrenamiento y el listado de respaldos se
reemplazan por dobles.
"""
from dataclasses import dataclass
from typing import Callable, Optional
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.analytics import proyeccion as servicio_proyeccion
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa

ADMINISTRADOR = "Administrador"
ANALISTA = "Analista"
INVERSIONISTA = "Inversionista"
AUDITOR = "Auditor"
SIN_ROL = "SinRol"
ANONIMO = "Anonimo"

ROLES = (ADMINISTRADOR, ANALISTA, INVERSIONISTA, AUDITOR)
COLUMNAS = ROLES + (SIN_ROL, ANONIMO)

# Quién puede usar cada fila. ANONIMO nunca: recibe 401.
PERMITIDOS = {
    "ver": {ADMINISTRADOR, ANALISTA, INVERSIONISTA, AUDITOR, SIN_ROL},
    "exportar": {ADMINISTRADOR, ANALISTA, INVERSIONISTA, AUDITOR, SIN_ROL},
    "crear_editar": {ADMINISTRADOR, ANALISTA},
    "borrar": {ADMINISTRADOR},
    "pipeline": {ADMINISTRADOR, ANALISTA},
    "auditoria": {ADMINISTRADOR, AUDITOR},
    "usuarios_backups": {ADMINISTRADOR},
    "reentrenar": {ADMINISTRADOR},
}


@dataclass(frozen=True)
class Caso:
    """Un endpoint concreto que representa a una fila de la matriz."""

    nombre: str
    fila: str
    metodo: str
    ruta: str  # con marcadores {empresa}, {sector}, {sector_libre}, {reporte}, {otro_usuario}, {ejecucion}
    esperado: int  # código exacto para los roles permitidos
    datos: Optional[Callable[[dict], dict]] = None


CASOS = (
    # Ver datos y proyección
    Caso("ver_empresas", "ver", "get", "/api/empresas/", 200),
    Caso("ver_sectores", "ver", "get", "/api/sectores/", 200),
    Caso("ver_reportes", "ver", "get", "/api/reportes/", 200),
    Caso("ver_indicadores", "ver", "get", "/api/indicadores/", 200),
    Caso("ver_analytics", "ver", "get", "/api/dashboard/", 200),
    Caso("ver_proyeccion", "ver", "get", "/api/proyeccion/versiones/", 200),
    # Exportar
    Caso("exportar_reportes", "exportar", "get", "/api/reports/export/?formato=csv", 200),
    Caso("exportar_dashboard", "exportar", "get", "/api/reports/export/dashboard/?formato=csv", 200),
    # Crear y editar empresas, sectores y reportes; cambiar estado
    Caso("crear_empresa", "crear_editar", "post", "/api/empresas/", 201,
         lambda c: {"nombre": "Nueva SA", "codigo_bbv": "NSA", "sector": c["sector"]}),
    Caso("editar_empresa", "crear_editar", "patch", "/api/empresas/{empresa}/", 200,
         lambda c: {"nombre": "Empresa Matriz Editada"}),
    Caso("crear_sector", "crear_editar", "post", "/api/sectores/", 201,
         lambda c: {"nombre": "Servicios"}),
    Caso("editar_sector", "crear_editar", "patch", "/api/sectores/{sector}/", 200,
         lambda c: {"nombre": "Industrial editado"}),
    Caso("crear_reporte", "crear_editar", "post", "/api/reportes/", 201,
         lambda c: {"empresa": c["empresa"], "gestion": 2025, "trimestre": 4,
                    "tipo_periodo": "TRIMESTRAL", "url_pdf": "https://x.bo/nuevo.pdf"}),
    Caso("editar_reporte", "crear_editar", "patch", "/api/reportes/{reporte}/", 200,
         lambda c: {"url_pdf": "https://x.bo/editado.pdf"}),
    Caso("cambiar_estado_reporte", "crear_editar", "patch", "/api/reportes/{reporte}/", 200,
         lambda c: {"estado_procesamiento": "REVISION"}),
    # Borrar empresas, sectores y reportes
    Caso("borrar_empresa", "borrar", "delete", "/api/empresas/{empresa}/", 204),
    Caso("borrar_sector", "borrar", "delete", "/api/sectores/{sector_libre}/", 204),
    # Los reportes no se borran por la API (trazabilidad): ni el Administrador; 405.
    Caso("borrar_reporte", "borrar", "delete", "/api/reportes/{reporte}/", 405),
    # Pipeline: disparar descarga y procesamiento, recalcular indicadores
    Caso("pipeline_actualizar_reportes", "pipeline", "post", "/api/empresas/{empresa}/actualizar-reportes/", 200,
         lambda c: {"gestion": 2026, "trimestre": 3}),
    Caso("pipeline_recalcular_indicadores", "pipeline", "post", "/api/indicadores/recalcular/?empresa={empresa}", 200),
    # Bitácora de auditoría
    Caso("ver_auditoria", "auditoria", "get", "/api/auditoria/", 200),
    Caso("ver_auditoria_opciones", "auditoria", "get", "/api/auditoria/opciones/", 200),
    # Usuarios y respaldos
    Caso("listar_usuarios", "usuarios_backups", "get", "/api/usuarios/", 200),
    Caso("cambiar_grupo_usuario", "usuarios_backups", "post", "/api/usuarios/{otro_usuario}/cambiar-grupo/", 200,
         lambda c: {"nombre_grupo": ANALISTA}),
    Caso("listar_backups", "usuarios_backups", "get", "/api/backups/", 200),
    # Reentrenamiento del modelo y su seguimiento
    Caso("reentrenar_modelo", "reentrenar", "post", "/api/proyeccion/reentrenar/", 202),
    Caso("seguimiento_reentrenamiento", "reentrenar", "get", "/api/proyeccion/reentrenamientos/{ejecucion}/", 200),
)

PARAMETROS = [
    pytest.param(caso, columna, id=f"{caso.nombre}-{columna}")
    for caso in CASOS
    for columna in COLUMNAS
]


def _crear_usuario(username, grupo=None):
    # Sin contraseña (no se hashea): las pruebas autentican con force_authenticate.
    usuario = Usuario.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=None,
        nombre=username.capitalize(),
        apellido_paterno="Prueba",
    )
    # set() reemplaza el grupo Inversionista que la señal post_save asigna a
    # todo usuario nuevo; sin grupo, se vacía para probar al usuario sin rol.
    usuario.groups.set([Group.objects.get_or_create(name=grupo)[0]] if grupo else [])
    return usuario


@pytest.fixture
def sin_trabajo_real(monkeypatch):
    """Reemplaza todo lo que lanzaría trabajo real (red, entrenamiento, disco)."""
    pipeline = mock.MagicMock()
    pipeline.return_value.procesar_reporte.return_value = {"success": True}
    motor = mock.MagicMock()
    motor.return_value.process_report.return_value = None
    lanzar_hilo = mock.MagicMock()
    monkeypatch.setattr("api.views.financials.FinancialPipeline", pipeline)
    monkeypatch.setattr("api.views.analytics.AnalysisEngine", motor)
    monkeypatch.setattr("api.views.backups.list_backups", lambda: [])
    monkeypatch.setattr(servicio_proyeccion, "torch_disponible", lambda: True)
    monkeypatch.setattr(servicio_proyeccion, "_lanzar_en_hilo", lanzar_hilo)
    return {"pipeline": pipeline, "motor": motor, "lanzar_hilo": lanzar_hilo}


@pytest.fixture
def contexto(db, sin_trabajo_real):
    usuarios = {rol: _crear_usuario(f"matriz_{rol.lower()}", rol) for rol in ROLES}
    usuarios[SIN_ROL] = _crear_usuario("matriz_sin_rol")
    assert not usuarios[SIN_ROL].groups.exists()
    otro_usuario = _crear_usuario("matriz_objetivo", INVERSIONISTA)

    sector = SectorEmpresa.objects.create(nombre="Industrial")
    sector_libre = SectorEmpresa.objects.create(nombre="Sin empresas")
    empresa = Empresa.objects.create(nombre="Empresa Matriz", codigo_bbv="MTZ", sector=sector)
    reporte = ReporteFinanciero.objects.create(
        empresa=empresa, gestion=2026, trimestre=2, tipo_periodo="TRIMESTRAL", url_pdf="https://x.bo/m.pdf"
    )
    # Ejecución ya terminada: sirve para el seguimiento sin bloquear un nuevo reentrenamiento.
    ejecucion = servicio_proyeccion.crear_ejecucion()
    servicio_proyeccion._cerrar_ejecucion(ejecucion.pk, servicio_proyeccion.ESTADO_EXITOSO, {"mensaje": "prueba"})
    return {
        "usuarios": usuarios,
        "ids": {
            "empresa": empresa.pk,
            "sector": sector.pk,
            "sector_libre": sector_libre.pk,
            "reporte": reporte.pk,
            "otro_usuario": otro_usuario.pk,
            "ejecucion": ejecucion.pk,
        },
    }


def _peticion(caso, columna, contexto):
    cliente = APIClient()
    if columna != ANONIMO:
        cliente.force_authenticate(user=contexto["usuarios"][columna])
    ruta = caso.ruta.format(**contexto["ids"])
    datos = caso.datos(contexto["ids"]) if caso.datos else None
    return getattr(cliente, caso.metodo)(ruta, datos, format="json")


@pytest.mark.django_db
@pytest.mark.parametrize("caso, columna", PARAMETROS)
def test_matriz_de_permisos(caso, columna, contexto):
    respuesta = _peticion(caso, columna, contexto)

    if columna == ANONIMO:
        assert respuesta.status_code == 401
    elif columna in PERMITIDOS[caso.fila]:
        assert respuesta.status_code == caso.esperado, getattr(respuesta, "data", respuesta)
    else:
        assert respuesta.status_code == 403, getattr(respuesta, "data", respuesta)


@pytest.mark.django_db
@pytest.mark.parametrize("columna", [c for c in COLUMNAS if c != ADMINISTRADOR])
def test_reentrenar_prohibido_no_lanza_el_hilo(columna, contexto, sin_trabajo_real):
    caso = next(c for c in CASOS if c.nombre == "reentrenar_modelo")
    _peticion(caso, columna, contexto)
    sin_trabajo_real["lanzar_hilo"].assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize("columna", [c for c in COLUMNAS if c not in PERMITIDOS["pipeline"]])
def test_pipeline_prohibido_no_procesa_nada(columna, contexto, sin_trabajo_real):
    for nombre in ("pipeline_actualizar_reportes", "pipeline_recalcular_indicadores"):
        caso = next(c for c in CASOS if c.nombre == nombre)
        _peticion(caso, columna, contexto)
    sin_trabajo_real["pipeline"].assert_not_called()
    sin_trabajo_real["motor"].assert_not_called()


# ──────────────────────────────────────────────────────────────
# Endpoints fuera de la matriz (criterio más restrictivo)
# ──────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestEndpointsAmbiguos:

    def test_detalle_de_usuario_propio_si_detalle_ajeno_no(self, contexto):
        inversionista = contexto["usuarios"][INVERSIONISTA]
        cliente = APIClient()
        cliente.force_authenticate(user=inversionista)
        assert cliente.get(f"/api/usuarios/{inversionista.pk}/").status_code == 200
        assert cliente.get(f"/api/usuarios/{contexto['ids']['otro_usuario']}/").status_code == 403

    def test_perfil_propio_sigue_disponible_sin_rol(self, contexto):
        cliente = APIClient()
        cliente.force_authenticate(user=contexto["usuarios"][SIN_ROL])
        assert cliente.get("/api/usuarios/me/").status_code == 200
        assert cliente.get("/api/accounts/me/").status_code == 200

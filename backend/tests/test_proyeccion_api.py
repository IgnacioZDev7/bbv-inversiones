"""Pruebas del versionado del modelo de proyección (campeona/retadora), del
reentrenamiento en segundo plano y de los endpoints de proyección."""
import json
from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.analytics import proyeccion as servicio
from apps.analytics.models import VersionModeloProyeccion
from apps.audit.models import EjecucionTarea
from apps.financials.models import Empresa, SectorEmpresa
from tests.claves_prueba import clave_segura

ACTIVA = VersionModeloProyeccion.Estado.ACTIVA
RETIRADA = VersionModeloProyeccion.Estado.RETIRADA
RECHAZADA = VersionModeloProyeccion.Estado.RECHAZADA


def _celda(nivel, variacion=0.01):
    return {
        "variacion_log": variacion, "variacion_pct": 1.005, "variacion_acumulada_pct": 1.005,
        "nivel_bs": nivel, "banda_inferior_bs": nivel * 0.9, "banda_superior_bs": nivel * 1.1,
    }


def _proyecciones():
    proyeccion = [
        {"h": h, "trimestre": t, "activo": _celda(1000.0 * h), "pasivo": _celda(400.0 * h),
         "patrimonio": _celda(600.0 * h)}
        for h, t in enumerate(("2026-T4", "2027-T1", "2027-T2", "2027-T3"), start=1)
    ]
    historia = [{"trimestre": "2026-T3", "activo": 990.0, "pasivo": 396.0, "patrimonio": 594.0}]
    return {
        "origen": "2026-T3",
        "horizonte": 4,
        "empresas": {
            "DIN": {"sector": "Industrial", "ultimo_trimestre": "2026-T3", "historia": historia,
                    "proyeccion": proyeccion, "motivo": None},
            "FAN": {"sector": "Industrial", "ultimo_trimestre": "2026-T3", "historia": historia,
                    "proyeccion": proyeccion, "motivo": None},
            "AGU": {"sector": "Industrial", "ultimo_trimestre": "2022-T1", "historia": historia,
                    "proyeccion": None, "motivo": "Dejó de publicar: último trimestre validado 2022-T1."},
        },
    }


def _validacion():
    fila = {
        "h": 1, "trimestre": "2026-T1", "predicho_bs": 100.0, "real_bs": 110.0, "error_abs_bs": 10.0,
        "error_pct": 9.09, "banda_inferior_bs": 90.0, "banda_superior_bs": 120.0, "dentro_banda": True,
        "variacion_predicha": 0.01, "variacion_real": 0.1, "naive_bs": 99.0, "naive_estacional_bs": 98.0,
    }
    return {
        "origen": "2025-T4",
        "fuente": "prueba",
        "trimestres": ["2026-T1", "2026-T2", "2026-T3", "2026-T4"],
        "metricas": {
            "mae_variacion": {"red": {"1": {"activo": 0.03}}, "naive": {"1": {"activo": 0.04}}},
            "mae_variacion_promedio": {"red": 0.03, "naive": 0.04, "naive_estacional": 0.05},
            "n_pares": {"1": {"activo": 1}},
            "cobertura_banda": {"global": {"cobertura": 1.0, "n": 1}, "por_horizonte": {}, "objetivo": 0.8},
        },
        "empresas": {"DIN": {"sector": "Industrial", "series": {"activo": [fila], "pasivo": [], "patrimonio": []}}},
    }


def _datos_version(datos_hasta="2026-T3"):
    return {
        "receta": "mlp_v6_o64",
        "fecha_entrenamiento": timezone.now(),
        "datos_hasta": datos_hasta,
        "snapshot_sha256": "a" * 64,
        "metricas": {"puntaje_validacion_interna": 0.05},
        "pesos": b"pesos",
        "escalador": {"centro": [0, 0, 0], "escala": [1, 1, 1]},
        "config": {"modelo": {"tipo": "mlp", "ventana": 6, "oculto": 64}, "sectores": ["Industrial"]},
        "bandas": {"1": {"activo": {"acumulado": [-0.1, 0.1], "n": 10}}},
        "proyecciones": _proyecciones(),
        "validacion": _validacion(),
    }


@pytest.fixture
def admin_user(db):
    grupo, _ = Group.objects.get_or_create(name="Administrador")
    usuario = Usuario.objects.create_user(
        username="admin_proy", email="admin_proy@example.com", password=clave_segura(), nombre="Admin",
    )
    usuario.groups.add(grupo)
    return usuario


@pytest.fixture
def analista_user(db):
    grupo, _ = Group.objects.get_or_create(name="Analista")
    usuario = Usuario.objects.create_user(
        username="analista_proy", email="analista_proy@example.com", password=clave_segura(),
        nombre="Analista",
    )
    usuario.groups.add(grupo)
    return usuario


def _cliente(usuario=None):
    cliente = APIClient()
    if usuario is not None:
        cliente.force_authenticate(user=usuario)
    return cliente


@pytest.fixture
def empresas(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial")
    otro = SectorEmpresa.objects.create(nombre="Comercio")
    Empresa.objects.create(nombre="Droguería INTI", codigo_bbv="DIN", sector=sector)
    Empresa.objects.create(nombre="FANCESA", codigo_bbv="FAN", sector=sector)
    Empresa.objects.create(nombre="Aguaí", codigo_bbv="AGU", sector=sector)
    Empresa.objects.create(nombre="Sin datos", codigo_bbv="ZZZ", sector=otro)
    return {"sector": sector, "otro": otro}


@pytest.fixture
def version_activa(db):
    return servicio.crear_version(_datos_version(), estado=ACTIVA, motivo="versión inicial")


# ---------------------------------------------------------------------------
# Modelo y decisión campeona/retadora
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_solo_puede_haber_una_version_activa(version_activa):
    with pytest.raises(IntegrityError), transaction.atomic():
        servicio.crear_version(_datos_version(), estado=ACTIVA, motivo="otra")


@pytest.mark.django_db
def test_crear_version_genera_etiqueta_unica(version_activa):
    assert version_activa.etiqueta == "v1-2026T3"
    otra = servicio.crear_version(_datos_version(), estado=RECHAZADA, motivo="x")
    assert otra.etiqueta == "v1-2026T3-r2"
    assert bytes(VersionModeloProyeccion.objects.get(pk=version_activa.pk).pesos) == b"pesos"


@pytest.mark.django_db
def test_retadora_que_mejora_se_activa_y_retira_a_la_campeona(version_activa, admin_user):
    evaluacion = {"puntaje_retadora": 0.040, "puntaje_campeona": 0.050, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3",
                  "ventana": ["2025-T4", "2026-T1", "2026-T2", "2026-T3"]}
    nueva = servicio.registrar_retadora(_datos_version(), evaluacion, admin_user, version_activa.pk)

    version_activa.refresh_from_db()
    assert nueva.estado == ACTIVA
    assert nueva.activada_por == admin_user
    assert nueva.entrenada_por == admin_user
    assert nueva.fecha_activacion is not None
    assert version_activa.estado == RETIRADA
    assert nueva.metricas["campeon_retador"]["puntaje_retadora"] == 0.040
    assert nueva.metricas["campeon_retador"]["version_campeona"] == version_activa.etiqueta
    assert "0.04000" in nueva.motivo_decision
    assert VersionModeloProyeccion.objects.filter(estado=ACTIVA).count() == 1


@pytest.mark.django_db
def test_retadora_peor_se_rechaza_y_la_campeona_sigue_activa(version_activa, admin_user):
    evaluacion = {"puntaje_retadora": 0.060, "puntaje_campeona": 0.050, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3", "ventana": []}
    nueva = servicio.registrar_retadora(_datos_version(), evaluacion, admin_user, version_activa.pk)

    version_activa.refresh_from_db()
    assert nueva.estado == RECHAZADA
    assert nueva.activada_por is None
    assert version_activa.estado == ACTIVA
    assert nueva.motivo_decision.startswith("Rechazada")


@pytest.mark.django_db
def test_retadora_empatada_se_activa(version_activa, admin_user):
    evaluacion = {"puntaje_retadora": 0.050, "puntaje_campeona": 0.050, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3", "ventana": []}
    assert servicio.registrar_retadora(_datos_version(), evaluacion, admin_user, version_activa.pk).estado == ACTIVA


@pytest.mark.django_db
def test_hay_activa_sin_puntaje_de_campeona_se_rechaza_sin_comparar(version_activa, admin_user):
    evaluacion = {"puntaje_retadora": 0.040, "puntaje_campeona": None, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3", "ventana": []}
    nueva = servicio.registrar_retadora(_datos_version(), evaluacion, admin_user, version_activa.pk)

    version_activa.refresh_from_db()
    assert nueva.estado == RECHAZADA
    assert nueva.activada_por is None
    assert version_activa.estado == ACTIVA
    assert "sin comparación" in nueva.motivo_decision
    assert nueva.metricas["campeon_retador"]["decision"] == "RECHAZADA"


@pytest.mark.django_db
def test_sin_version_activa_la_retadora_se_activa_sin_comparacion(admin_user):
    evaluacion = {"puntaje_retadora": 0.040, "puntaje_campeona": None, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3", "ventana": []}
    nueva = servicio.registrar_retadora(_datos_version(), evaluacion, admin_user, None)
    assert nueva.estado == ACTIVA
    assert nueva.activada_por == admin_user


@pytest.mark.django_db
def test_retadora_se_rechaza_si_la_activa_cambio_durante_el_entrenamiento(version_activa, admin_user,
                                                                          monkeypatch):
    evaluacion = {"puntaje_retadora": 0.010, "puntaje_campeona": 0.050, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3", "ventana": []}
    cambio = {}

    def entrenamiento_mientras_cambia_la_activa(campeona):
        VersionModeloProyeccion.objects.filter(pk=version_activa.pk).update(estado=RETIRADA)
        cambio["nueva_activa"] = servicio.crear_version(_datos_version(), estado=ACTIVA, motivo="manual")
        return _datos_version(), evaluacion

    monkeypatch.setattr(servicio, "_entrenar_retadora", entrenamiento_mientras_cambia_la_activa)
    ejecucion = servicio.crear_ejecucion()
    servicio.ejecutar_reentrenamiento(ejecucion.pk, admin_user.pk, cerrar_conexion=False)

    resultado = servicio.resultado_ejecucion(EjecucionTarea.objects.get(pk=ejecucion.pk))
    assert resultado["decision"] == "RECHAZADA"
    retadora = VersionModeloProyeccion.objects.get(pk=resultado["id_version"])
    assert retadora.estado == RECHAZADA
    assert "la versión activa cambió durante el entrenamiento" in retadora.motivo_decision
    assert VersionModeloProyeccion.objects.get(estado=ACTIVA).pk == cambio["nueva_activa"].pk


@pytest.mark.django_db
def test_hilo_tardio_no_pisa_una_ejecucion_ya_marcada_en_error(version_activa, admin_user, monkeypatch):
    evaluacion = {"puntaje_retadora": 0.040, "puntaje_campeona": 0.050, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3", "ventana": []}
    monkeypatch.setattr(servicio, "_entrenar_retadora", lambda campeona: (_datos_version(), evaluacion))
    ejecucion = servicio.crear_ejecucion()
    EjecucionTarea.objects.filter(pk=ejecucion.pk).update(
        estado=servicio.ESTADO_ERROR, fecha_fin=timezone.now(), resultado='{"error": "abandonada"}',
    )

    servicio.ejecutar_reentrenamiento(ejecucion.pk, admin_user.pk, cerrar_conexion=False)

    ejecucion.refresh_from_db()
    assert ejecucion.estado == servicio.ESTADO_ERROR
    assert servicio.resultado_ejecucion(ejecucion) == {"error": "abandonada"}


@pytest.mark.django_db
def test_si_el_hilo_no_arranca_la_ejecucion_queda_en_error_y_no_bloquea(admin_user, monkeypatch):
    def no_arranca(hilo):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(servicio.threading.Thread, "start", no_arranca)
    with pytest.raises(servicio.ReentrenamientoNoIniciado):
        servicio.iniciar_reentrenamiento(admin_user)

    ejecucion = EjecucionTarea.objects.get(tarea__nombre=servicio.TAREA_NOMBRE)
    assert ejecucion.estado == servicio.ESTADO_ERROR
    assert ejecucion.fecha_fin is not None
    assert "can't start new thread" in servicio.resultado_ejecucion(ejecucion)["error"]
    monkeypatch.undo()
    assert servicio.crear_ejecucion().estado == servicio.ESTADO_EN_PROCESO


@pytest.mark.django_db
def test_reentrenamiento_registra_resultado_en_la_ejecucion(version_activa, admin_user, monkeypatch):
    evaluacion = {"puntaje_retadora": 0.040, "puntaje_campeona": 0.050, "puntaje_naive": 0.06,
                  "n_pares": 120, "n_empresas": 10, "origen": "2025-T3", "ventana": []}
    recibido = {}

    def falso_entrenamiento(campeona):
        recibido["campeona"] = campeona
        return _datos_version(), evaluacion

    monkeypatch.setattr(servicio, "_entrenar_retadora", falso_entrenamiento)
    ejecucion = servicio.crear_ejecucion()
    servicio.ejecutar_reentrenamiento(ejecucion.pk, admin_user.pk, cerrar_conexion=False)

    ejecucion.refresh_from_db()
    assert ejecucion.estado == servicio.ESTADO_EXITOSO
    assert ejecucion.fecha_fin is not None
    resultado = servicio.resultado_ejecucion(ejecucion)
    assert resultado["decision"] == "ACTIVADA"
    assert recibido["campeona"]["config"] == version_activa.config
    assert VersionModeloProyeccion.objects.get(estado=ACTIVA).etiqueta == resultado["etiqueta"]


@pytest.mark.django_db
def test_reentrenamiento_fallido_queda_en_error(admin_user, monkeypatch):
    def falla(campeona):
        raise RuntimeError("sin datos")

    monkeypatch.setattr(servicio, "_entrenar_retadora", falla)
    ejecucion = servicio.crear_ejecucion()
    servicio.ejecutar_reentrenamiento(ejecucion.pk, admin_user.pk, cerrar_conexion=False)
    ejecucion.refresh_from_db()
    assert ejecucion.estado == servicio.ESTADO_ERROR
    assert "sin datos" in servicio.resultado_ejecucion(ejecucion)["error"]


@pytest.mark.django_db
def test_ejecucion_abandonada_no_bloquea_un_reentrenamiento_nuevo(db):
    vieja = servicio.crear_ejecucion()
    EjecucionTarea.objects.filter(pk=vieja.pk).update(
        fecha_inicio=timezone.now() - servicio.LIMITE_EJECUCION - timedelta(minutes=1),
    )
    nueva = servicio.crear_ejecucion()
    vieja.refresh_from_db()
    assert nueva.pk != vieja.pk
    assert vieja.estado == servicio.ESTADO_ERROR


@pytest.mark.django_db
def test_no_se_crean_dos_ejecuciones_en_curso(db):
    servicio.crear_ejecucion()
    with pytest.raises(servicio.ReentrenamientoEnCurso):
        servicio.crear_ejecucion()


# ---------------------------------------------------------------------------
# Aviso de las bandas: sale de las métricas de la propia versión
# ---------------------------------------------------------------------------

RUTA_METRICAS_V1 = (Path(__file__).resolve().parents[1] / "ml_models" / "proyeccion" / "produccion"
                    / "v1-2026T3" / "metricas.json")


def _version_con_metricas(validacion, metricas, estado=ACTIVA):
    datos = {**_datos_version(), "validacion": validacion, "metricas": metricas}
    return servicio.crear_version(datos, estado=estado, motivo="prueba")


@pytest.mark.django_db
def test_aviso_usa_la_cobertura_medida_por_la_version():
    validacion = {**_validacion(), "metricas": {"cobertura_banda": {
        "objetivo": 0.8, "global": {"cobertura": 0.55, "n": 200}, "por_horizonte": {}}}}
    version = _version_con_metricas(validacion, {"puntaje_validacion_interna": 0.05})

    aviso = servicio.aviso_bandas(version)
    assert "80 %" in aviso
    assert "55 %" in aviso and "200" in aviso
    assert "2025-T4" in aviso
    assert "4 trimestres" in aviso
    assert "75,8" not in aviso and "63 %" not in aviso


@pytest.mark.django_db
def test_aviso_sin_metrica_de_cobertura_usa_texto_generico_sin_cifras():
    validacion = {**_validacion(), "metricas": {"mae_variacion_promedio": {"red": 0.03}}}
    version = _version_con_metricas(validacion, {})

    aviso = servicio.aviso_bandas(version)
    assert aviso == servicio.AVISO_BANDAS_GENERICO
    assert "%" not in aviso
    assert "4 trimestres" in aviso


@pytest.mark.django_db
def test_aviso_de_la_version_inicial_v1_trae_sus_cifras_reales():
    """Cifras guardadas por registrar_proyeccion_produccion para v1-2026T3:
    validación 2026 (desde 2025-T4) 64,5 % de 372 y ventana reciente
    2025-T4..2026-T3 70,4 % de 456, contra el 80 % objetivo."""
    metricas = json.loads(RUTA_METRICAS_V1.read_text(encoding="utf-8"))
    validacion = {**_validacion(), "metricas": {"cobertura_banda": {
        "objetivo": metricas["calibracion"]["cobertura_objetivo"],
        "global": metricas["validacion_2026"]["cobertura_banda"], "por_horizonte": {}}}}
    version = _version_con_metricas(validacion, metricas)

    aviso = servicio.aviso_bandas(version)
    assert "80 %" in aviso
    assert "64,5 %" in aviso and "372" in aviso
    assert "70,4 %" in aviso and "456" in aviso and "2025-T4..2026-T3" in aviso


# ---------------------------------------------------------------------------
# Endpoints: permisos
# ---------------------------------------------------------------------------

LECTURAS = [
    ("proyeccion-empresa", {"codigo": "DIN"}),
    ("proyeccion-validacion", {}),
    ("proyeccion-validacion-empresa", {"codigo": "DIN"}),
    ("proyeccion-versiones", {}),
]


@pytest.mark.django_db
@pytest.mark.parametrize("nombre, kwargs", LECTURAS)
def test_lecturas_exigen_autenticacion(nombre, kwargs):
    assert _cliente().get(reverse(nombre, kwargs=kwargs)).status_code == 401


@pytest.mark.django_db
def test_sector_exige_autenticacion(empresas):
    url = reverse("proyeccion-sector", kwargs={"id_sector": empresas["sector"].pk})
    assert _cliente().get(url).status_code == 401


@pytest.mark.django_db
def test_reentrenar_anonimo_401_y_no_administrador_403(analista_user):
    url = reverse("proyeccion-reentrenar")
    assert _cliente().post(url).status_code == 401
    assert _cliente(analista_user).post(url).status_code == 403


@pytest.mark.django_db
def test_estado_de_reentrenamiento_solo_administrador(analista_user):
    ejecucion = servicio.crear_ejecucion()
    url = reverse("proyeccion-reentrenamiento", kwargs={"id_ejecucion": ejecucion.pk})
    assert _cliente(analista_user).get(url).status_code == 403


# ---------------------------------------------------------------------------
# Endpoints: sin versión activa
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("nombre, kwargs", [n for n in LECTURAS if n[0] != "proyeccion-versiones"])
def test_sin_version_activa_responde_404_con_mensaje(nombre, kwargs, analista_user, empresas):
    respuesta = _cliente(analista_user).get(reverse(nombre, kwargs=kwargs))
    assert respuesta.status_code == 404
    assert "versión activa" in respuesta.json()["error"]


@pytest.mark.django_db
def test_versiones_sin_registros_devuelve_lista_vacia(analista_user):
    respuesta = _cliente(analista_user).get(reverse("proyeccion-versiones"))
    assert respuesta.status_code == 200
    assert respuesta.json() == []


# ---------------------------------------------------------------------------
# Endpoints: datos de la versión activa
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_proyeccion_de_empresa_sale_de_la_version_activa(analista_user, empresas, version_activa):
    respuesta = _cliente(analista_user).get(reverse("proyeccion-empresa", kwargs={"codigo": "din"}))
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["empresa"] == {"codigo": "DIN", "nombre": "Droguería INTI", "sector": "Industrial"}
    assert cuerpo["version"]["etiqueta"] == "v1-2026T3"
    assert cuerpo["version"]["datos_hasta"] == "2026-T3"
    assert cuerpo["aviso"] == servicio.aviso_bandas(version_activa)
    assert "100 %" in cuerpo["aviso"] and "80 %" in cuerpo["aviso"]
    assert cuerpo["unidad"] == "Bs"
    assert cuerpo["ultimo_trimestre"] == "2026-T3"
    assert len(cuerpo["proyeccion"]) == 4
    assert cuerpo["proyeccion"][0]["activo"]["nivel_bs"] == 1000.0
    assert cuerpo["historia"][0]["trimestre"] == "2026-T3"
    assert cuerpo["motivo_sin_proyeccion"] is None


@pytest.mark.django_db
def test_empresa_que_dejo_de_publicar_devuelve_motivo(analista_user, empresas, version_activa):
    cuerpo = _cliente(analista_user).get(reverse("proyeccion-empresa", kwargs={"codigo": "AGU"})).json()
    assert cuerpo["proyeccion"] is None
    assert cuerpo["motivo_sin_proyeccion"].startswith("Dejó de publicar")


@pytest.mark.django_db
def test_empresa_inexistente_o_fuera_del_modelo_404(analista_user, empresas, version_activa):
    cliente = _cliente(analista_user)
    assert cliente.get(reverse("proyeccion-empresa", kwargs={"codigo": "NOEXISTE"})).status_code == 404
    respuesta = cliente.get(reverse("proyeccion-empresa", kwargs={"codigo": "ZZZ"}))
    assert respuesta.status_code == 404
    assert "error" in respuesta.json()


@pytest.mark.django_db
def test_proyeccion_por_sector(analista_user, empresas, version_activa):
    url = reverse("proyeccion-sector", kwargs={"id_sector": empresas["sector"].pk})
    cuerpo = _cliente(analista_user).get(url).json()
    assert cuerpo["sector"] == {"id_sector": empresas["sector"].pk, "nombre": "Industrial"}
    assert cuerpo["aviso"] == servicio.aviso_bandas(version_activa)
    codigos = [e["codigo"] for e in cuerpo["empresas"]]
    assert codigos == ["DIN", "FAN"]
    din = cuerpo["empresas"][0]
    assert din["nombre"] == "Droguería INTI"
    assert [p["trimestre"] for p in din["variaciones"]["activo"]] == ["2026-T4", "2027-T1", "2027-T2", "2027-T3"]
    assert din["variaciones"]["activo"][0] == {"h": 1, "trimestre": "2026-T4", "variacion_pct": 1.005,
                                               "variacion_acumulada_pct": 1.005}
    assert cuerpo["sin_proyeccion"] == [{"codigo": "AGU", "nombre": "Aguaí",
                                         "motivo": "Dejó de publicar: último trimestre validado 2022-T1."}]


@pytest.mark.django_db
def test_sector_inexistente_404(analista_user, version_activa):
    url = reverse("proyeccion-sector", kwargs={"id_sector": 999999})
    assert _cliente(analista_user).get(url).status_code == 404


@pytest.mark.django_db
def test_panel_de_validacion(analista_user, empresas, version_activa):
    cliente = _cliente(analista_user)
    agregado = cliente.get(reverse("proyeccion-validacion")).json()
    assert agregado["origen"] == "2025-T4"
    assert agregado["metricas"]["mae_variacion_promedio"]["red"] == 0.03
    assert agregado["empresas"] == [{"codigo": "DIN", "nombre": "Droguería INTI", "sector": "Industrial"}]
    assert agregado["version"]["etiqueta"] == "v1-2026T3"
    assert agregado["aviso"] == servicio.aviso_bandas(version_activa)

    detalle = cliente.get(reverse("proyeccion-validacion-empresa", kwargs={"codigo": "DIN"})).json()
    assert detalle["aviso"] == agregado["aviso"]
    assert detalle["empresa"]["codigo"] == "DIN"
    assert detalle["series"]["activo"][0]["dentro_banda"] is True
    assert cliente.get(reverse("proyeccion-validacion-empresa", kwargs={"codigo": "FAN"})).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("rol", ["Administrador", "Analista", "Inversionista", "Auditor"])
def test_lecturas_de_la_proyeccion_responden_200_para_los_cuatro_roles(rol, empresas, version_activa):
    usuario = Usuario.objects.create_user(
        username=f"proy_{rol.lower()}", email=f"proy_{rol.lower()}@example.com", password=None, nombre=rol,
    )
    usuario.groups.set([Group.objects.get_or_create(name=rol)[0]])
    cliente = _cliente(usuario)
    lecturas = LECTURAS + [("proyeccion-sector", {"id_sector": empresas["sector"].pk})]
    for nombre, kwargs in lecturas:
        respuesta = cliente.get(reverse(nombre, kwargs=kwargs))
        assert respuesta.status_code == 200, (nombre, rol, respuesta.content)


@pytest.mark.django_db
def test_listado_de_versiones_no_expone_pesos(analista_user, admin_user, version_activa):
    evaluacion = {"puntaje_retadora": 0.06, "puntaje_campeona": 0.05, "puntaje_naive": 0.06,
                  "n_pares": 1, "n_empresas": 1, "origen": "2025-T3", "ventana": []}
    servicio.registrar_retadora(_datos_version(), evaluacion, admin_user, version_activa.pk)
    cuerpo =_cliente(analista_user).get(reverse("proyeccion-versiones")).json()
    assert [v["estado"] for v in cuerpo] == ["RECHAZADA", "ACTIVA"]
    for version in cuerpo:
        assert "pesos" not in version and "proyecciones" not in version
    assert cuerpo[0]["entrenada_por"] == "Admin"
    assert cuerpo[1]["activada_por"] is None
    assert cuerpo[1]["motivo_decision"] == "versión inicial"


# ---------------------------------------------------------------------------
# Endpoints: reentrenamiento
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_reentrenar_lanza_en_segundo_plano_y_rechaza_duplicados(admin_user, monkeypatch):
    lanzados = []
    monkeypatch.setattr(servicio, "_lanzar_en_hilo", lambda *args: lanzados.append(args))
    cliente = _cliente(admin_user)

    respuesta = cliente.post(reverse("proyeccion-reentrenar"))
    assert respuesta.status_code == 202
    id_ejecucion = respuesta.json()["id_ejecucion"]
    assert lanzados == [(id_ejecucion, admin_user.pk)]

    duplicado = cliente.post(reverse("proyeccion-reentrenar"))
    assert duplicado.status_code == 409
    assert "error" in duplicado.json()

    estado = cliente.get(reverse("proyeccion-reentrenamiento", kwargs={"id_ejecucion": id_ejecucion})).json()
    assert estado["id_ejecucion"] == id_ejecucion
    assert estado["estado"] == servicio.ESTADO_EN_PROCESO
    assert estado["fecha_fin"] is None


@pytest.mark.django_db
def test_reentrenar_si_el_hilo_no_arranca_responde_error_y_libera(admin_user, monkeypatch):
    def no_arranca(*args):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(servicio, "torch_disponible", lambda: True)
    monkeypatch.setattr(servicio, "_lanzar_en_hilo", no_arranca)
    cliente = _cliente(admin_user)

    respuesta = cliente.post(reverse("proyeccion-reentrenar"))
    assert respuesta.status_code == 500
    assert "can't start new thread" in respuesta.json()["error"]
    assert not EjecucionTarea.objects.filter(estado=servicio.ESTADO_EN_PROCESO).exists()


@pytest.mark.django_db
def test_estado_de_reentrenamiento_inexistente_404(admin_user):
    url = reverse("proyeccion-reentrenamiento", kwargs={"id_ejecucion": 999999})
    assert _cliente(admin_user).get(url).status_code == 404

"""Asistente de carga del pipeline (P3): aprobación automática por regla,
verificación por cuenta con trazabilidad en la bitácora y cancelación."""
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.financials.models import CuentaReporte, Empresa, ReporteFinanciero, SectorEmpresa
from apps.processing.models import EjecucionPipeline
from services.ingestion import ejecuciones
from services.ingestion.pipeline import EjecucionCancelada

HOY = date(2026, 12, 9)
CUADRADO = {
    "total_activo_corriente": 600.0, "total_activo_no_corriente": 400.0, "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0, "total_pasivo_no_corriente": 100.0, "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}
# Pasivo y patrimonio con el signo invertido, como MSC 2025-T3.
SIGNO_INVERTIDO = {
    **CUADRADO,
    "total_pasivo_corriente": -300.0, "total_pasivo_no_corriente": -100.0, "total_pasivo": -400.0,
    "total_patrimonio": -600.0,
}
SUGERENCIA = {
    "descripcion": "Si se invierte el signo del pasivo y del patrimonio, se cumple la ecuación.",
    "valores_sugeridos": {
        "total_pasivo_corriente": 300.0, "total_pasivo_no_corriente": 100.0, "total_pasivo": 400.0,
        "total_patrimonio": 600.0,
    },
}


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    return Empresa.objects.create(nombre="Asistente", codigo_bbv="ASI", sector=sector)


@pytest.fixture
def analista(db):
    usuario = Usuario.objects.create_user(username="asis_analista", email="asis_analista@ejemplo.com")
    usuario.groups.add(Group.objects.get_or_create(name="Analista")[0])
    return usuario


@pytest.fixture
def cliente(analista):
    cliente = APIClient()
    cliente.force_authenticate(user=analista)
    return cliente


@pytest.fixture(autouse=True)
def sin_hilos(monkeypatch):
    monkeypatch.setattr(ejecuciones, "lanzar_en_hilo", lambda id_ejecucion: None)
    original = ejecuciones.periodo_publicado
    monkeypatch.setattr(ejecuciones, "periodo_publicado", lambda g, t, hoy=None: original(g, t, HOY))


def _reporte(empresa, gestion, trimestre, totales, estado="PROCESADO", cuentas=(), sugerencias=None):
    datos = {**totales, "observaciones": []}
    if sugerencias:
        datos["sugerencias"] = sugerencias
    reporte = ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
        url_pdf=f"https://ejemplo.com/{gestion}{trimestre}.pdf", estado_procesamiento=estado,
        datos_extraidos_json=datos,
    )
    for codigo, nombre, valor in cuentas:
        CuentaReporte.objects.create(reporte=reporte, codigo=codigo, nombre=nombre, valor=Decimal(str(valor)))
    return reporte


class PipelineFalso:
    """Crea el reporte PROCESADO con los totales indicados por periodo."""

    def __init__(self, totales):
        self.totales = totales
        self.reporte_creado = False
        self.reporte_actual = None

    def __call__(self, usuario=None):
        return self

    def procesar_reporte(self, empresa, gestion, trimestre, observador=None):
        for etapa in ("descarga", "extraccion", "limpieza", "validacion"):
            if observador.cancelado():
                raise EjecucionCancelada()
            observador.iniciar(etapa)
            observador.terminar(etapa)
        _reporte(empresa, gestion, trimestre, self.totales.get((gestion, trimestre), CUADRADO))
        return {"success": True}


def _url(reporte, accion):
    return f"/api/reportes/{reporte.pk}/revision/{accion}/"


def test_aprobacion_automatica_solo_aprueba_los_que_cuadran_sin_hallazgos(empresa, analista):
    # T1 cuadra y no tiene hallazgos; T2 duplica el activo (variación atípica);
    # T3 tiene un total faltante.
    atipico = {**CUADRADO, "total_activo": 2000.0, "total_activo_no_corriente": 1400.0, "total_patrimonio": 1600.0}
    faltante = {**CUADRADO, "total_pasivo_corriente": None}
    ejecucion, _ = ejecuciones.iniciar_ejecucion(
        empresa, [{"gestion": 2025, "trimestre": t} for t in (1, 2, 3)], usuario=analista, hoy=HOY,
    )
    ejecuciones.ejecutar(ejecucion.pk, crear_pipeline=PipelineFalso({(2025, 2): atipico, (2025, 3): faltante}))

    ejecucion.refresh_from_db()
    t1, t2, t3 = ejecucion.periodos
    assert (t1["estado"], t1["aprobado_por_regla"]) == ("procesado", True)
    assert (t2["estado"], t2["aprobado_por_regla"]) == ("verificar", False)
    assert (t3["estado"], t3["aprobado_por_regla"]) == ("verificar", False)
    estados = dict(ReporteFinanciero.objects.filter(empresa=empresa).values_list("trimestre", "estado_procesamiento"))
    # Los que requieren verificación quedan EN REVISIÓN (aparecen en la cola y en el badge).
    assert estados == {1: "PROCESADO", 2: "REVISION", 3: "REVISION"}
    aprobados = BitacoraSistema.objects.filter(accion="REVISION", descripcion__startswith="Aprobado por regla")
    assert [a.id_registro for a in aprobados] == [str(t1["id_reporte"])]
    assert aprobados.get().valor_nuevo["resultado"] == "APROBADO_POR_REGLA"


def test_sin_aprobacion_automatica_todos_quedan_para_verificar(empresa, analista):
    ejecucion, _ = ejecuciones.iniciar_ejecucion(
        empresa, [{"gestion": 2025, "trimestre": 1}], usuario=analista, aprobar_automatico=False, hoy=HOY,
    )
    ejecuciones.ejecutar(ejecucion.pk, crear_pipeline=PipelineFalso({}))
    ejecucion.refresh_from_db()
    assert ejecucion.periodos[0]["estado"] == "verificar"
    assert not BitacoraSistema.objects.filter(descripcion__startswith="Aprobado por regla").exists()


def test_aprobar_con_la_ecuacion_descuadrada_devuelve_400(empresa, cliente):
    # Activo 1000 − (Pasivo 400 + Patrimonio 500) = 100: fuera de la tolerancia de ±1.
    descuadrado = {**CUADRADO, "total_patrimonio": 500.0}
    reporte = _reporte(
        empresa, 2025, 3, descuadrado, estado="REVISION",
        cuentas=[("1010000", "Disponibilidades", 1000), ("2010000", "Deudas comerciales", 400),
                 ("3010000", "Capital pagado", 500)],
    )
    # Se resuelve todo sin corregir nada: la ecuación sigue descuadrada.
    detalle = cliente.get(f"/api/reportes/{reporte.pk}/revision/").json()
    assert detalle["ecuacion"]["cuadra"] is False
    ids = [c["id_cuenta"] for c in detalle["cuentas"]]
    assert cliente.post(_url(reporte, "decision"), {"accion": "CONFIRMAR", "ids_cuenta": ids}, format="json").status_code == 200
    for campo, fila in detalle["totales_verificacion"].items():
        if fila["confianza"] != "CONFIABLE":
            cliente.post(_url(reporte, "decision"), {"accion": "CONFIRMAR", "campo": campo}, format="json")

    respuesta = cliente.post(_url(reporte, "aprobar"), {}, format="json")
    assert respuesta.status_code == 400
    assert "ecuación contable no cuadra" in respuesta.json()["detail"]
    reporte.refresh_from_db()
    assert (reporte.estado_procesamiento, reporte.revision_resultado) == ("REVISION", None)

    # Corregido el total del patrimonio, cuadra y se aprueba.
    editar = {"accion": "EDITAR", "campo": "total_patrimonio", "valor": 600}
    assert cliente.post(_url(reporte, "decision"), editar, format="json").status_code == 200
    aprobado = cliente.post(_url(reporte, "aprobar"), {}, format="json")
    assert aprobado.status_code == 200, aprobado.content
    reporte.refresh_from_db()
    assert (reporte.estado_procesamiento, reporte.revision_resultado) == ("PROCESADO", "CORREGIDO")


def test_un_total_faltante_no_se_confirma_ni_permite_aprobar(empresa, cliente):
    # Sin patrimonio la ecuación no se puede evaluar: confirmar el total vacío no
    # lo resuelve y aprobar devuelve 400 aunque no queden cuentas pendientes.
    sin_patrimonio = {**CUADRADO, "total_patrimonio": None}
    reporte = _reporte(
        empresa, 2025, 2, sin_patrimonio, estado="REVISION",
        cuentas=[("1010000", "Disponibilidades", 1000), ("2010000", "Deudas comerciales", 400)],
    )
    detalle = cliente.get(f"/api/reportes/{reporte.pk}/revision/").json()
    ids = [c["id_cuenta"] for c in detalle["cuentas"]]
    assert cliente.post(_url(reporte, "decision"), {"accion": "CONFIRMAR", "ids_cuenta": ids}, format="json").status_code == 200

    confirmar_vacio = {"accion": "CONFIRMAR", "campo": "total_patrimonio"}
    assert cliente.post(_url(reporte, "decision"), confirmar_vacio, format="json").status_code == 400

    respuesta = cliente.post(_url(reporte, "aprobar"), {}, format="json")
    assert respuesta.status_code == 400
    reporte.refresh_from_db()
    assert reporte.estado_procesamiento == "REVISION"


def test_aprobar_con_cuentas_sin_resolver_devuelve_400(empresa, cliente):
    # Cuadra, pero la depreciación (activo negativo) es "Inconsistente" hasta que alguien decida.
    reporte = _reporte(
        empresa, 2025, 2, CUADRADO, estado="REVISION",
        cuentas=[("1010000", "Disponibilidades", 1100), ("1240", "Depreciación acumulada", -100),
                 ("2010000", "Deudas comerciales", 400), ("3010000", "Capital pagado", 600)],
    )
    detalle = cliente.get(f"/api/reportes/{reporte.pk}/revision/").json()
    confianza = {c["codigo"]: c["confianza"] for c in detalle["cuentas"]}
    assert confianza == {"1010000": "CONFIABLE", "1240": "INCONSISTENTE", "2010000": "CONFIABLE", "3010000": "CONFIABLE"}
    respuesta = cliente.post(_url(reporte, "aprobar"), {}, format="json")
    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "Quedan 1 cuentas sin resolver."
    depreciacion = reporte.cuentas.get(codigo="1240").pk
    assert cliente.post(_url(reporte, "decision"), {"accion": "CONFIRMAR", "id_cuenta": depreciacion}, format="json").status_code == 200
    assert cliente.post(_url(reporte, "aprobar"), {}, format="json").status_code == 200
    reporte.refresh_from_db()
    assert reporte.revision_resultado == "ACEPTADO"


def test_aplicar_sugerencia_en_bloque_corrige_totales_y_cuentas(empresa, cliente):
    reporte = _reporte(
        empresa, 2025, 3, SIGNO_INVERTIDO, estado="REVISION", sugerencias=[SUGERENCIA],
        cuentas=[("1010000", "Disponibilidades", 1000), ("2010000", "Deudas comerciales", -400),
                 ("3010000", "Capital pagado", -600)],
    )
    # La sugerencia corrige los totales y las cuentas de pasivo y patrimonio.
    assert cliente.post(_url(reporte, "decision"), {"accion": "APLICAR_SUGERENCIA", "indice": 0}, format="json").status_code == 200
    detalle = cliente.get(f"/api/reportes/{reporte.pk}/revision/").json()
    assert detalle["ecuacion"]["cuadra"] is True
    assert {c["codigo"]: c["valor"] for c in detalle["cuentas"]} == {"1010000": 1000.0, "2010000": 400.0, "3010000": 600.0}
    assert cliente.post(_url(reporte, "aprobar"), {}, format="json").status_code == 200


def test_cada_accion_de_verificacion_queda_en_la_bitacora(empresa, cliente):
    reporte = _reporte(
        empresa, 2025, 3, SIGNO_INVERTIDO, estado="REVISION", sugerencias=[SUGERENCIA],
        cuentas=[("1010000", "Disponibilidades", 700), ("1080000", "Inversiones permanentes", 300),
                 ("2010000", "Deudas comerciales", -400), ("3010000", "Capital pagado", -500),
                 ("3080000", "Resultados acumulados", -100)],
    )
    cuenta = {c.codigo: c.pk for c in reporte.cuentas.all()}
    acciones = [
        {"accion": "CONFIRMAR", "id_cuenta": cuenta["1010000"]},
        {"accion": "EDITAR", "id_cuenta": cuenta["1080000"], "valor": "300.50"},
        {"accion": "APLICAR_SIGNO", "id_cuenta": cuenta["2010000"]},
        {"accion": "DESCARTAR", "id_cuenta": cuenta["3080000"]},
        {"accion": "AGREGAR", "codigo": "3090000", "nombre": "Resultados de la gestión", "valor": "-100"},
        {"accion": "EDITAR", "campo": "total_pasivo", "valor": 400},
    ]
    for datos in acciones:
        respuesta = cliente.post(_url(reporte, "decision"), datos, format="json")
        assert respuesta.status_code == 200, (datos, respuesta.content)
    assert cliente.post(_url(reporte, "rechazar"), {"motivo": "PDF ilegible"}, format="json").status_code == 200

    eventos = list(
        BitacoraSistema.objects.filter(accion="REVISION", tabla="reporte_financiero", id_registro=str(reporte.pk))
        .order_by("fecha", "id_bitacora")
    )
    decisiones = [(e.valor_nuevo.get("decision"), e.valor_nuevo.get("cuenta")) for e in eventos]
    assert decisiones == [
        ("CONFIRMAR", "1010000 Disponibilidades"),
        ("EDITAR", "1080000 Inversiones permanentes"),
        ("APLICAR_SIGNO", "2010000 Deudas comerciales"),
        ("DESCARTAR", "3080000 Resultados acumulados"),
        ("AGREGAR", "3090000 Resultados de la gestión"),
        ("EDITAR", "total_pasivo"),
        ("RECHAZAR", None),
    ]
    assert all(e.usuario_nombre == "asis_analista" and e.fecha is not None for e in eventos)
    editar = eventos[1]
    assert (editar.valor_anterior["valor"], editar.valor_nuevo["valor"]) == (300.0, 300.5)
    assert (eventos[2].valor_anterior["valor"], eventos[2].valor_nuevo["valor"]) == (-400.0, 400.0)
    assert eventos[3].valor_nuevo["valor"] is None
    assert eventos[-1].valor_nuevo["motivo"] == "PDF ilegible"
    # La línea de tiempo del detalle de auditoría muestra esas decisiones.
    linea = cliente.get(f"/api/reportes/{reporte.pk}/linea_tiempo/").json()
    assert [e["decision"] for e in linea["eventos"] if e["decision"]] == [d for d, _ in decisiones]
    reporte.refresh_from_db()
    assert reporte.estado_procesamiento == "ERROR"
    editada = reporte.cuentas.get(codigo="1080000")
    assert (editada.estado_verificacion, editada.valor_original) == ("EDITADA", Decimal("300"))


def test_cancelar_en_el_paso_2_deja_la_ejecucion_cancelada(cliente, empresa):
    creada = cliente.post("/api/pipeline/ejecuciones/", {
        "empresa": empresa.pk, "periodos": [{"gestion": 2025, "trimestre": t} for t in (1, 2)],
    }, format="json").json()
    respuesta = cliente.post(f"/api/pipeline/ejecuciones/{creada['id_ejecucion']}/cancelar/")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "CANCELADO"

    ejecuciones.ejecutar(creada["id_ejecucion"], crear_pipeline=PipelineFalso({}))
    ejecucion = EjecucionPipeline.objects.get(pk=creada["id_ejecucion"])
    assert ejecucion.estado == EjecucionPipeline.CANCELADO
    assert {p["estado"] for p in ejecucion.periodos} == {"cancelado"}
    assert cliente.get(f"/api/pipeline/ejecuciones/{creada['id_ejecucion']}/").json()["estado"] == "CANCELADO"

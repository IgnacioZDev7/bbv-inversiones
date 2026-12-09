"""Datos de las gráficas de los paneles principales, según el rol.

| Sección    | Roles                         | Contenido                                        |
| auditoria  | Auditor, Administrador        | errores y hallazgos por trimestre, hallazgos por |
|            |                               | tipo, actividad de la bitácora por día y usuario |
| analisis   | Analista, Administrador       | cobertura por sector, procesados por trimestre,  |
|            |                               | empresas más consultadas                         |
| mercado    | todos                         | resumen por sector con el último reporte de cada |
|            |                               | empresa (mediana de endeudamiento y liquidez)    |
"""
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import median

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.audit.models import BitacoraSistema
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from core.permissions import ADMINISTRADOR, ANALISTA, AUDITOR
from services.ingestion.revision_humana import hallazgos_de_la_base

TRIMESTRES_EN_SERIE = 12
DIAS_ACTIVIDAD = 30
DIAS_CONSULTAS = 90
TOP_USUARIOS = 8
TOP_EMPRESAS = 6
SIN_SECTOR = "Sin sector"


def _periodo(gestion, trimestre):
    return f"{gestion}-T{trimestre}"


def _ultimos_periodos(periodos):
    """Los últimos N periodos (gestión, trimestre) presentes, en orden."""
    return sorted(set(periodos))[-TRIMESTRES_EN_SERIE:]


def _auditoria(ahora):
    reportes, por_periodo = hallazgos_de_la_base()
    hallazgos_por_periodo = Counter()
    por_tipo = Counter()
    for (_, gestion, trimestre), hallazgos in por_periodo.items():
        hallazgos_por_periodo[(gestion, trimestre)] += len(hallazgos)
        por_tipo.update(h.tipo for h in hallazgos)

    # Los que la BBV nunca publicó no son errores del pipeline.
    errores = Counter(
        (g, t) for g, t in ReporteFinanciero.objects.filter(estado_procesamiento="ERROR", trimestre__isnull=False)
        .exclude(diagnostico_error=ReporteFinanciero.DiagnosticoError.NO_PUBLICADO_BBV)
        .values_list("gestion", "trimestre")
    )
    periodos = _ultimos_periodos(list(hallazgos_por_periodo) + list(errores))

    desde = ahora - timedelta(days=DIAS_ACTIVIDAD)
    eventos = BitacoraSistema.objects.filter(fecha__gte=desde)
    por_dia = {
        f["dia"]: f["eventos"]
        for f in eventos.annotate(dia=TruncDate("fecha")).values("dia").annotate(eventos=Count("pk"))
    }
    dias = [(desde + timedelta(days=i + 1)).date() for i in range(DIAS_ACTIVIDAD)]
    por_usuario = (
        eventos.values("usuario_nombre").annotate(eventos=Count("pk")).order_by("-eventos")[:TOP_USUARIOS]
    )
    return {
        "hallazgos_por_trimestre": [
            {"periodo": _periodo(g, t), "hallazgos": hallazgos_por_periodo[(g, t)], "errores": errores[(g, t)]}
            for g, t in periodos
        ],
        "hallazgos_por_tipo": [{"tipo": tipo, "cantidad": n} for tipo, n in por_tipo.most_common()],
        "actividad_por_dia": [{"fecha": d.isoformat(), "eventos": por_dia.get(d, 0)} for d in dias],
        "actividad_por_usuario": [
            {"usuario": f["usuario_nombre"] or "Sistema", "eventos": f["eventos"]} for f in por_usuario
        ],
    }


def _analisis(ahora):
    cobertura = (
        SectorEmpresa.objects.filter(activo=True)
        .annotate(
            total_activas=Count("empresas", filter=Q(empresas__activa=True), distinct=True),
            con_datos=Count(
                "empresas",
                filter=Q(empresas__activa=True, empresas__reportes__estado_procesamiento="PROCESADO"),
                distinct=True,
            ),
        )
        .order_by("nombre")
    )
    procesados = Counter(
        (g, t) for g, t in ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO", trimestre__isnull=False)
        .values_list("gestion", "trimestre")
    )
    consultas = (
        BitacoraSistema.objects.filter(
            accion="CONSULTA", tabla=Empresa._meta.db_table, fecha__gte=ahora - timedelta(days=DIAS_CONSULTAS),
        )
        .exclude(id_registro="")
        .values("id_registro")
        .annotate(consultas=Count("pk"))
        .order_by("-consultas")[:TOP_EMPRESAS]
    )
    ids = [int(c["id_registro"]) for c in consultas if c["id_registro"].isdigit()]
    empresas = Empresa.objects.in_bulk(ids)
    return {
        "cobertura_por_sector": [
            {"sector": s.nombre, "empresas": s.total_activas, "con_datos": s.con_datos} for s in cobertura
        ],
        "procesados_por_trimestre": [
            {"periodo": _periodo(g, t), "cantidad": procesados[(g, t)]} for g, t in _ultimos_periodos(procesados)
        ],
        "mas_consultadas": [
            {
                "id_empresa": empresa.pk,
                "codigo_bbv": empresa.codigo_bbv,
                "nombre": empresa.nombre,
                "consultas": c["consultas"],
            }
            for c in consultas
            if c["id_registro"].isdigit() and (empresa := empresas.get(int(c["id_registro"])))
        ],
    }


def _razon(numerador, denominador):
    try:
        numerador, denominador = float(numerador), float(denominador)
    except (TypeError, ValueError):
        return None
    return numerador / denominador if denominador > 0 else None


def _mercado():
    ultimos = {}
    for reporte in (
        ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO", empresa__activa=True)
        .select_related("empresa__sector")
        .order_by("empresa_id", "-gestion", "-trimestre")
    ):
        ultimos.setdefault(reporte.empresa_id, reporte)

    por_sector = defaultdict(lambda: {"endeudamiento": [], "liquidez": [], "con_datos": 0})
    for reporte in ultimos.values():
        datos = reporte.datos_extraidos_json or {}
        sector = por_sector[reporte.empresa.sector.nombre if reporte.empresa.sector else SIN_SECTOR]
        sector["con_datos"] += 1
        endeudamiento = _razon(datos.get("total_pasivo"), datos.get("total_activo"))
        liquidez = _razon(datos.get("total_activo_corriente"), datos.get("total_pasivo_corriente"))
        if endeudamiento is not None:
            sector["endeudamiento"].append(endeudamiento)
        if liquidez is not None:
            sector["liquidez"].append(liquidez)

    empresas_por_sector = {
        nombre or SIN_SECTOR: n
        for nombre, n in Empresa.objects.filter(activa=True).values_list("sector__nombre").annotate(n=Count("pk"))
    }
    return {
        "por_sector": [
            {
                "sector": nombre,
                "empresas": empresas_por_sector.get(nombre, 0),
                "con_datos": por_sector[nombre]["con_datos"],
                "endeudamiento_mediana": _mediana(por_sector[nombre]["endeudamiento"]),
                "liquidez_mediana": _mediana(por_sector[nombre]["liquidez"]),
            }
            for nombre in sorted(set(empresas_por_sector) | set(por_sector))
        ],
    }


def _mediana(valores):
    return round(median(valores), 4) if valores else None


def paneles_para(usuario, ahora=None):
    ahora = ahora or timezone.now()
    roles = set(usuario.groups.values_list("name", flat=True))
    respuesta = {"mercado": _mercado()}
    if roles & {AUDITOR, ADMINISTRADOR}:
        respuesta["auditoria"] = _auditoria(ahora)
    if roles & {ANALISTA, ADMINISTRADOR}:
        respuesta["analisis"] = _analisis(ahora)
    return respuesta

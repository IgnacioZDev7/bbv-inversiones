from datetime import timedelta

from rest_framework.views import APIView
from apps.analytics.paneles import paneles_para
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Count, F
from django.utils import timezone
from apps.financials.models import Empresa, SectorEmpresa, ReporteFinanciero
from apps.accounts.models import Usuario
from core.permissions import ADMINISTRADOR, tiene_rol

DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
NO_PUBLICADO_BBV = ReporteFinanciero.DiagnosticoError.NO_PUBLICADO_BBV.value


def enmascarar_email(email):
    """"ana.perez@empresa.com" -> "a***@empresa.com"."""
    if not email:
        return email
    local, _, dominio = email.partition("@")
    return f"{local[:1]}***@{dominio}" if dominio else "***"


def build_dashboard_payload(mostrar_emails=False):
    """
    Arma el payload agregado del dashboard; la exportación lo reutiliza.

    Los emails de los últimos usuarios solo salen completos para el
    Administrador (mostrar_emails=True); para el resto, enmascarados.
    """
    # "Registradas" son todas; "activas" las marcadas como activa (las que
    # dejaron de publicar, como AGU y MSC, se desactivan en Empresas).
    total_empresas = Empresa.objects.count()
    empresas_activas = Empresa.objects.filter(activa=True).count()
    total_sectores = SectorEmpresa.objects.filter(activo=True).count()
    total_reportes = ReporteFinanciero.objects.count()
    total_usuarios = Usuario.objects.count()

    empresas_procesadas = (
        Empresa.objects.filter(reportes__estado_procesamiento="PROCESADO")
        .distinct()
        .count()
    )

    reportes_procesados = ReporteFinanciero.objects.filter(
        estado_procesamiento="PROCESADO"
    ).count()
    # Los reportes que la BBV nunca publicó (diagnóstico por HEAD) siguen en
    # ERROR en la base, pero no son fallas del pipeline: se cuentan aparte.
    errores = ReporteFinanciero.objects.filter(estado_procesamiento="ERROR")
    reportes_no_publicados_bbv = errores.filter(diagnostico_error=NO_PUBLICADO_BBV).count()
    reportes_con_error = errores.count() - reportes_no_publicados_bbv
    reportes_pendientes = ReporteFinanciero.objects.filter(
        estado_procesamiento="PENDIENTE"
    ).count()
    reportes_en_revision = ReporteFinanciero.objects.filter(
        estado_procesamiento="REVISION"
    ).count()

    ultimos_reportes_raw = list(
        ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO")
        .select_related("empresa")
        .order_by("-updated_at")[:10]
        .values("empresa__nombre", "gestion", "trimestre", "estado_procesamiento", "updated_at")
    )
    ultimos_reportes = [
        {
            "empresa_nombre": r["empresa__nombre"],
            "gestion": r["gestion"],
            "trimestre": r["trimestre"],
            "estado_procesamiento": r["estado_procesamiento"],
            "updated_at": r["updated_at"],
        }
        for r in ultimos_reportes_raw
    ]

    empresas_por_sector = [
        {"sector_nombre": r["nombre"], "count": r["count"]}
        for r in SectorEmpresa.objects.filter(activo=True, empresas__isnull=False)
        .annotate(count=Count("empresas"))
        .values("nombre", "count")
    ]

    reportes_por_estado = []
    for fila in (
        ReporteFinanciero.objects.values("estado_procesamiento")
        .annotate(count=Count("id_reporte"))
        .values(estado=F("estado_procesamiento"), count=F("count"))
    ):
        if fila["estado"] == "ERROR":
            fila = {**fila, "count": reportes_con_error}
        if fila["count"]:
            reportes_por_estado.append(fila)
    if reportes_no_publicados_bbv:
        reportes_por_estado.append({"estado": NO_PUBLICADO_BBV, "count": reportes_no_publicados_bbv})

    ultimos_usuarios_raw = list(
        Usuario.objects.order_by("-created_at")[:5].values(
            "id_usuario", "nombre", "email", "activo", "created_at"
        )
    )
    ultimos_usuarios = []
    for u in ultimos_usuarios_raw:
        try:
            user = Usuario.objects.get(id_usuario=u["id_usuario"])
            group_names = [g.name for g in user.groups.all()]
        except Usuario.DoesNotExist:
            group_names = []
        ultimos_usuarios.append({
            "nombre": u["nombre"],
            "email": u["email"] if mostrar_emails else enmascarar_email(u["email"]),
            "group_names": group_names,
            "activo": u["activo"],
            "created_at": u["created_at"].isoformat() if u["created_at"] else None,
        })

    hoy = timezone.localdate()
    actividad_7_dias = []
    for i in range(6, -1, -1):
        dia = hoy - timedelta(days=i)
        reportes_del_dia = ReporteFinanciero.objects.filter(updated_at__date=dia)
        actividad_7_dias.append(
            {
                "fecha": dia.isoformat(),
                "dia_semana": DIAS_SEMANA[dia.weekday()],
                "procesados": reportes_del_dia.filter(estado_procesamiento="PROCESADO").count(),
                "errores": reportes_del_dia.filter(estado_procesamiento="ERROR")
                .exclude(diagnostico_error=NO_PUBLICADO_BBV).count(),
            }
        )

    return {
        "total_empresas": total_empresas,
        "empresas_activas": empresas_activas,
        "total_sectores": total_sectores,
        "total_reportes": total_reportes,
        "total_usuarios": total_usuarios,
        "empresas_procesadas": empresas_procesadas,
        "reportes_procesados": reportes_procesados,
        "reportes_con_error": reportes_con_error,
        "reportes_no_publicados_bbv": reportes_no_publicados_bbv,
        "reportes_pendientes": reportes_pendientes,
        "reportes_en_revision": reportes_en_revision,
        "ultimos_reportes": ultimos_reportes,
        "empresas_por_sector": empresas_por_sector,
        "reportes_por_estado": reportes_por_estado,
        "ultimos_usuarios": ultimos_usuarios,
        "actividad_7_dias": actividad_7_dias,
    }


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        return Response(build_dashboard_payload(mostrar_emails=tiene_rol(request.user, ADMINISTRADOR)))


class PanelesDashboardView(APIView):
    """Datos de las gráficas del panel principal según el rol del usuario."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        return Response(paneles_para(request.user))

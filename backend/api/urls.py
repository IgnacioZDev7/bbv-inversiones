from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter
from api.views.financials import EmpresaViewSet, SectorEmpresaViewSet, ReporteFinancieroViewSet
from api.views.accounts import UsuarioViewSet
from api.views.auditoria import BitacoraViewSet
from api.views.analytics import IndicadorViewSet, MetodologiaSaludView, PerfilesInversionView, RecomendacionViewSet
from api.views.chat import ChatView
from api.views.salud import SaludView
from api.views.dashboard import DashboardView, PanelesDashboardView
from api.views.notificaciones import NotificacionesView
from api.views.pipeline import (
    CancelarEjecucionPipelineView,
    EjecucionPipelineDetalleView,
    EjecucionesPipelineView,
    PeriodosPipelineView,
    ResumenPipelineView,
)
from api.views.reports import DashboardExportView, ReporteExportView
from api.views.backups import BackupDetailView, BackupDownloadView, BackupListCreateView, BackupRestoreView
from api.views.proyeccion import (
    EstadoReentrenamientoView,
    ProyeccionEmpresaView,
    ProyeccionSectorView,
    ReentrenarProyeccionView,
    ValidacionProyeccionEmpresaView,
    ValidacionProyeccionView,
    VersionesProyeccionView,
)
from apps.accounts.views import GoogleLogin, LoginConContrasenaView, RefrescarTokenView, UserMeView

router = DefaultRouter()
router.register(r'usuarios', UsuarioViewSet, basename='usuario')
router.register(r'empresas', EmpresaViewSet, basename='empresa')
router.register(r'sectores', SectorEmpresaViewSet, basename='sector')
router.register(r'reportes', ReporteFinancieroViewSet, basename='reporte')
router.register(r'indicadores', IndicadorViewSet, basename='indicador')
# El simulador SVM (/api/simulator/) se retiró: lo reemplaza la Proyección
# financiera. Sus datos (SimulacionFinanciera) se conservan.
router.register(r'recomendaciones', RecomendacionViewSet, basename='recomendacion')
# Bitácora de auditoría — solo lectura, Administrador y Auditor
router.register(r'auditoria', BitacoraViewSet, basename='auditoria')

urlpatterns = [
    path('', include(router.urls)),

    # Salud — chequeo del proveedor de despliegue (público, sin límite)
    path('salud/', SaludView.as_view(), name='salud'),
    path('salud-financiera/metodologia/', MetodologiaSaludView.as_view(), name='salud-financiera-metodologia'),
    path('perfiles-inversion/', PerfilesInversionView.as_view(), name='perfiles-inversion'),

    # Endpoints de Autenticación
    path('accounts/me/', UserMeView.as_view(), name='user-me'),
    # Van antes del include para que estas versiones (con su límite de
    # peticiones) tengan prioridad sobre las de dj-rest-auth en la misma ruta.
    re_path(r'^auth/login/?$', LoginConContrasenaView.as_view(), name='rest_login'),
    re_path(r'^auth/token/refresh/?$', RefrescarTokenView.as_view(), name='token_refresh'),
    path('auth/', include('dj_rest_auth.urls')),
    path('auth/google/', GoogleLogin.as_view(), name='google_login'),

    # La biometría facial (/api/biometrics/) se retiró; el código se conserva
    # en el tag v1-pre-defensa.

    # Chat — Asistente GEDECON (plantilla con datos reales; Ollama opcional)
    path('chat/', ChatView.as_view(), name='chat'),

    # Dashboard — Datos agregados para la vista principal
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
    path('dashboard/paneles/', PanelesDashboardView.as_view(), name='dashboard-paneles'),

    # Notificaciones de la campana, según el rol
    path('notificaciones/', NotificacionesView.as_view(), name='notificaciones'),

    # Pipeline — KPIs, series, errores por etapa e historial de ejecuciones
    path('pipeline/resumen/', ResumenPipelineView.as_view(), name='pipeline-resumen'),
    path('pipeline/periodos/', PeriodosPipelineView.as_view(), name='pipeline-periodos'),
    path('pipeline/ejecuciones/', EjecucionesPipelineView.as_view(), name='pipeline-ejecuciones'),
    path('pipeline/ejecuciones/<int:id_ejecucion>/', EjecucionPipelineDetalleView.as_view(),
         name='pipeline-ejecucion'),
    path('pipeline/ejecuciones/<int:id_ejecucion>/cancelar/', CancelarEjecucionPipelineView.as_view(),
         name='pipeline-ejecucion-cancelar'),

    # Exportación — Reportes financieros (CSV/Excel/PDF) y resumen del dashboard (CSV/Excel)
    path('reports/export/', ReporteExportView.as_view(), name='reports-export'),
    path('reports/export/dashboard/', DashboardExportView.as_view(), name='reports-export-dashboard'),

    # Respaldos de base de datos — Solo Administrador
    path('backups/', BackupListCreateView.as_view(), name='backups-list'),
    path('backups/<path:nombre>/download/', BackupDownloadView.as_view(), name='backups-download'),
    path('backups/<path:nombre>/restaurar/', BackupRestoreView.as_view(), name='backups-restaurar'),
    path('backups/<path:nombre>/', BackupDetailView.as_view(), name='backups-detalle'),

    # Proyección financiera — red neuronal (versión activa) y reentrenamiento campeona/retadora
    path('proyeccion/empresas/<str:codigo>/', ProyeccionEmpresaView.as_view(), name='proyeccion-empresa'),
    path('proyeccion/sectores/<int:id_sector>/', ProyeccionSectorView.as_view(), name='proyeccion-sector'),
    path('proyeccion/validacion/', ValidacionProyeccionView.as_view(), name='proyeccion-validacion'),
    path('proyeccion/validacion/<str:codigo>/', ValidacionProyeccionEmpresaView.as_view(),
         name='proyeccion-validacion-empresa'),
    path('proyeccion/versiones/', VersionesProyeccionView.as_view(), name='proyeccion-versiones'),
    path('proyeccion/reentrenar/', ReentrenarProyeccionView.as_view(), name='proyeccion-reentrenar'),
    path('proyeccion/reentrenamientos/<int:id_ejecucion>/', EstadoReentrenamientoView.as_view(),
         name='proyeccion-reentrenamiento'),
]

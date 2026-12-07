from django.urls import path, include, re_path
from rest_framework.routers import DefaultRouter
from api.views.financials import EmpresaViewSet, SectorEmpresaViewSet, ReporteFinancieroViewSet
from api.views.accounts import UsuarioViewSet
from api.views.auditoria import BitacoraViewSet
from api.views.analytics import IndicadorViewSet, RecomendacionViewSet
from api.views.biometrics import VerifyIdentityView, LivenessDetectionView, DocumentValidationView, PoseVerificationView
from api.views.chat import ChatView
from api.views.salud import SaludView
from api.views.dashboard import DashboardView
from api.views.reports import DashboardExportView, ReporteExportView
from api.views.backups import BackupDownloadView, BackupListCreateView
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

    # Endpoints de Autenticación
    path('accounts/me/', UserMeView.as_view(), name='user-me'),
    # Van antes del include para que estas versiones (con su límite de
    # peticiones) tengan prioridad sobre las de dj-rest-auth en la misma ruta.
    re_path(r'^auth/login/?$', LoginConContrasenaView.as_view(), name='rest_login'),
    re_path(r'^auth/token/refresh/?$', RefrescarTokenView.as_view(), name='token_refresh'),
    path('auth/', include('dj_rest_auth.urls')),
    path('auth/google/', GoogleLogin.as_view(), name='google_login'),

    # Biometrics — Verificación facial, liveness y validación documental
    path('biometrics/verify/', VerifyIdentityView.as_view(), name='biometrics-verify'),
    path('biometrics/liveness/', LivenessDetectionView.as_view(), name='biometrics-liveness'),
    path('biometrics/validate-document/', DocumentValidationView.as_view(), name='biometrics-validate-document'),
    path('biometrics/verify-poses/', PoseVerificationView.as_view(), name='biometrics-verify-poses'),

    # Chat — Asistente financiero con Gemini
    path('chat/', ChatView.as_view(), name='chat'),

    # Dashboard — Datos agregados para la vista principal
    path('dashboard/', DashboardView.as_view(), name='dashboard'),

    # Exportación — Reportes financieros y resumen del dashboard en CSV/Excel
    path('reports/export/', ReporteExportView.as_view(), name='reports-export'),
    path('reports/export/dashboard/', DashboardExportView.as_view(), name='reports-export-dashboard'),

    # Respaldos de base de datos — Solo Administrador
    path('backups/', BackupListCreateView.as_view(), name='backups-list'),
    path('backups/<path:nombre>/download/', BackupDownloadView.as_view(), name='backups-download'),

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

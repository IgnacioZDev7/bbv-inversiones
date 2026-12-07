"""Permisos por rol (grupos de Django) según la matriz aprobada.

| Permiso                                                   | Admin | Analista | Inversionista | Auditor |
| Ver datos (empresas, sectores, reportes, indicadores,     | sí    | sí       | sí            | sí      |
|   analytics) y proyección                                 |       |          |               |         |
| Exportar                                                  | sí    | sí       | sí            | sí      |
| Crear y editar empresas, sectores y reportes; cambiar     | sí    | sí       | no            | no      |
|   estado                                                  |       |          |               |         |
| Borrar empresas, sectores y reportes                      | sí    | no       | no            | no      |
| Recalcular, validar o corregir en el pipeline; descargas  | sí    | sí       | no            | no      |
| Ver la bitácora de auditoría                              | sí    | no       | no            | sí      |
| Gestionar usuarios y backups                              | sí    | no       | no            | no      |
| Reentrenar el modelo y su seguimiento                     | sí    | no       | no            | no      |

Un usuario autenticado sin rol solo lee. Sin sesión, DRF responde 401; con
sesión y sin permiso, 403.
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission

ADMINISTRADOR = "Administrador"
ANALISTA = "Analista"
INVERSIONISTA = "Inversionista"
AUDITOR = "Auditor"


def tiene_rol(usuario, *roles):
    """True si el usuario está autenticado y pertenece a alguno de los grupos."""
    return bool(
        usuario
        and usuario.is_authenticated
        and usuario.groups.filter(name__in=roles).exists()
    )

class IsAdministrador(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated and 
            request.user.groups.filter(name="Administrador").exists()
        )

class IsAuditor(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated and 
            request.user.groups.filter(name="Auditor").exists()
        )

class IsAnalista(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated and 
            request.user.groups.filter(name="Analista").exists()
        )

class IsInversionista(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated and 
            request.user.groups.filter(name="Inversionista").exists()
        )

# Permisos Combinados
class CanViewAudit(BasePermission):
    """Admin y Auditor pueden ver auditoría."""
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.groups.filter(name__in=["Administrador", "Auditor"]).exists()

class CanManageData(BasePermission):
    """Admin y Analista pueden gestionar datos."""
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.groups.filter(name__in=["Administrador", "Analista"]).exists()

class CanSimulate(BasePermission):
    """Admin, Analista e Inversionista pueden realizar simulaciones."""
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        return request.user.groups.filter(name__in=["Administrador", "Analista", "Inversionista"]).exists()


class PermisoDatosFinancieros(BasePermission):
    """Empresas, sectores y reportes (incluidas sus acciones extra).

    - Lectura (GET, HEAD, OPTIONS): cualquier usuario autenticado.
    - Borrado (DELETE): solo Administrador.
    - Cualquier otra escritura (crear, editar, cambiar estado, disparar el
      pipeline con POST): Administrador y Analista.

    Se decide por método y no por acción para que una acción nueva que
    escriba quede restringida por defecto.
    """

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        if request.method == "DELETE":
            return tiene_rol(request.user, ADMINISTRADOR)
        return tiene_rol(request.user, ADMINISTRADOR, ANALISTA)


class EsAdministradorOElMismoUsuario(BasePermission):
    """Detalle de un usuario: el Administrador ve cualquiera; el resto, solo el propio."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        return obj.pk == request.user.pk or tiene_rol(request.user, ADMINISTRADOR)

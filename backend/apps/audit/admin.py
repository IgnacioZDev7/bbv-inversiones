from django.contrib import admin

from .models import (
    BitacoraSistema,
    ConfiguracionSistema,
    TareaProgramada,
    EjecucionTarea,
)


@admin.register(BitacoraSistema)
class BitacoraSistemaAdmin(admin.ModelAdmin):
    """Solo lectura: la bitácora de auditoría no se crea, edita ni elimina a mano."""

    list_display = ("fecha", "accion", "tabla", "id_registro", "usuario_nombre", "origen", "ip")
    list_filter = ("accion", "origen", "tabla")
    search_fields = ("tabla", "id_registro", "usuario_nombre", "descripcion")
    date_hierarchy = "fecha"
    ordering = ("-fecha", "-id_bitacora")

    def get_readonly_fields(self, request, obj=None):
        return [campo.name for campo in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(ConfiguracionSistema)
admin.site.register(TareaProgramada)
admin.site.register(EjecucionTarea)

from django.contrib import admin, messages

from .models import (
    SectorEmpresa,
    Empresa,
    ReporteFinanciero,
    CuentaReporte,
)

admin.site.register(SectorEmpresa)
admin.site.register(Empresa)
admin.site.register(CuentaReporte)


@admin.register(ReporteFinanciero)
class ReporteFinancieroAdmin(admin.ModelAdmin):
    list_display = ("empresa", "gestion", "trimestre", "estado_procesamiento", "diagnostico_error")
    list_filter = ("estado_procesamiento", "diagnostico_error")
    actions = ["diagnosticar_errores"]

    @admin.action(description="Diagnosticar errores (¿existe el PDF en la BBV?)")
    def diagnosticar_errores(self, request, queryset):
        from services.ingestion.diagnostico_errores import SIN_CLASIFICAR, diagnosticar_reportes

        conteos = diagnosticar_reportes(queryset)
        self.message_user(
            request,
            f"No publicado por la BBV: {conteos['NO_PUBLICADO_BBV']} · Reintentable: {conteos['REINTENTABLE']} · "
            f"Sin clasificar: {conteos[SIN_CLASIFICAR]} (solo se revisan los reportes en ERROR).",
            messages.INFO,
        )

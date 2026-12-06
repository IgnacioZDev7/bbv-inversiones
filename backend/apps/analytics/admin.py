from django.contrib import admin

from .models import (
    CatalogoIndicador,
    IndicadorFinanciero,
    ValorIndicador,
    SimulacionFinanciera,
    RecomendacionIA,
    VersionModeloProyeccion,
)

admin.site.register(CatalogoIndicador)
admin.site.register(IndicadorFinanciero)
admin.site.register(ValorIndicador)
admin.site.register(SimulacionFinanciera)
admin.site.register(RecomendacionIA)


@admin.register(VersionModeloProyeccion)
class VersionModeloProyeccionAdmin(admin.ModelAdmin):
    list_display = ("etiqueta", "estado", "receta", "datos_hasta", "fecha_entrenamiento", "fecha_activacion")
    list_filter = ("estado",)
    exclude = ("pesos",)

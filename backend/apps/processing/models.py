from django.db import models

from apps.financials.models import Empresa
from apps.financials.models import ReporteFinanciero


class ProcesoCarga(models.Model):

    ESTADOS = [
        ("pendiente", "Pendiente"),
        ("en_proceso", "En Proceso"),
        ("exitoso", "Exitoso"),
        ("fallido", "Fallido"),
        ("cancelado", "Cancelado"),
    ]

    TIPOS = [
        ("descarga", "Descarga"),
        ("extraccion", "Extracción"),
        ("limpieza", "Limpieza"),
        ("calculo", "Cálculo"),
        ("carga_completa", "Carga Completa"),
    ]

    id_proceso = models.AutoField(
        primary_key=True
    )

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="procesos"
    )

    reporte = models.ForeignKey(
        ReporteFinanciero,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="procesos"
    )

    usuario = models.ForeignKey(
        "accounts.Usuario",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="procesos_carga"
    )

    tipo_proceso = models.CharField(
        max_length=50,
        choices=TIPOS
    )

    estado = models.CharField(
        max_length=50,
        choices=ESTADOS,
        default="pendiente"
    )

    fecha_inicio = models.DateTimeField(
        auto_now_add=True
    )

    fecha_fin = models.DateTimeField(
        null=True,
        blank=True
    )

    detalle = models.TextField(
        blank=True,
        null=True
    )

    mensaje_error = models.TextField(
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "proceso_carga"

    def __str__(self):
        return f"{self.tipo_proceso} - {self.estado}"


class EjecucionPipeline(models.Model):
    """Una ejecución del pipeline sobre varios periodos de una empresa.

    Corre en un hilo aparte; la página la consulta por polling. `periodos`
    guarda el avance de cada periodo y de cada etapa (ver
    services/ingestion/ejecuciones.py). El hilo solo escribe `periodos`; la
    cancelación solo escribe `estado`, `cancelacion_solicitada` y `fecha_fin`,
    así ninguno pisa al otro.
    """

    EN_CURSO = "EN_CURSO"
    COMPLETADO = "COMPLETADO"
    CANCELADO = "CANCELADO"
    ERROR = "ERROR"
    ESTADOS = [
        (EN_CURSO, "En curso"),
        (COMPLETADO, "Completado"),
        (CANCELADO, "Cancelado"),
        (ERROR, "Error"),
    ]

    id_ejecucion = models.AutoField(primary_key=True)
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="ejecuciones_pipeline")
    usuario = models.ForeignKey(
        "accounts.Usuario", on_delete=models.SET_NULL, null=True, blank=True, related_name="ejecuciones_pipeline"
    )
    estado = models.CharField(max_length=20, choices=ESTADOS, default=EN_CURSO)
    cancelacion_solicitada = models.BooleanField(default=False)
    aprobar_automatico = models.BooleanField(default=True)
    periodos = models.JSONField(default=list)
    mensaje_error = models.TextField(blank=True, default="")
    fecha_inicio = models.DateTimeField(auto_now_add=True)
    fecha_fin = models.DateTimeField(null=True, blank=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ejecucion_pipeline"
        ordering = ["-fecha_inicio"]

    def __str__(self):
        return f"Ejecución {self.pk} - {self.empresa_id} - {self.estado}"


from django.db import models
from apps.financials.models import ReporteFinanciero


class CatalogoIndicador(models.Model):
    id_catalogo_indicador = models.AutoField(primary_key=True)

    nombre = models.CharField(max_length=150)

    codigo = models.CharField(
        max_length=50,
        unique=True
    )

    descripcion = models.TextField(
        blank=True,
        null=True
    )

    formula = models.TextField(
        blank=True,
        null=True
    )

    activo = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "catalogo_indicador"

    def __str__(self):
        return self.nombre


class IndicadorFinanciero(models.Model):
    id_indicador = models.AutoField(primary_key=True)

    reporte = models.ForeignKey(
        ReporteFinanciero,
        on_delete=models.CASCADE,
        related_name="indicadores"
    )

    score_financiero = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True
    )

    clasificacion_riesgo = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    recomendacion = models.CharField(
        max_length=200,
        blank=True,
        null=True
    )

    resumen_interpretativo = models.TextField(
        blank=True,
        null=True
    )

    fecha_calculo = models.DateTimeField(
        auto_now=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "indicador_financiero"

    def __str__(self):
        return f"Indicadores {self.id_indicador}"


class ValorIndicador(models.Model):
    id_valor = models.AutoField(primary_key=True)

    indicador = models.ForeignKey(
        IndicadorFinanciero,
        on_delete=models.CASCADE,
        related_name="valores"
    )

    catalogo_indicador = models.ForeignKey(
        CatalogoIndicador,
        on_delete=models.PROTECT,
        related_name="valores"
    )

    valor = models.DecimalField(
        max_digits=18,
        decimal_places=6
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "valor_indicador"

    def __str__(self):
        return f"{self.catalogo_indicador.codigo}: {self.valor}"


# NUEVO CLASS
class SimulacionFinanciera(models.Model):
    id_simulacion = models.AutoField(primary_key=True)

    usuario = models.ForeignKey(
        "accounts.Usuario",
        on_delete=models.CASCADE,
        related_name="simulaciones"
    )

    nombre_simulacion = models.CharField(
        max_length=200
    )

    parametros = models.JSONField()

    resultado = models.JSONField()

    score_confianza = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "simulacion_financiera"

    def __str__(self):
        return self.nombre_simulacion
    

#NUEVO CLASS
class RecomendacionIA(models.Model):
    id_recomendacion = models.AutoField(primary_key=True)

    usuario = models.ForeignKey(
        "accounts.Usuario",
        on_delete=models.CASCADE,
        related_name="recomendaciones"
    )

    empresa = models.ForeignKey(
        "financials.Empresa",
        on_delete=models.CASCADE,
        related_name="recomendaciones"
    )

    recomendacion = models.CharField(
        max_length=100
    )

    justificacion = models.TextField()

    score = models.DecimalField(
        max_digits=5,
        decimal_places=2
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "recomendacion_ia"

    def __str__(self):
        return f"{self.empresa.nombre} - {self.recomendacion}"

class VersionModeloProyeccion(models.Model):
    """Versión entrenada de la red de proyección (champion/challenger).

    Guarda todo lo necesario para servir sin torch ni disco: los pesos (bytes
    de torch.save, el modelo es chico y así sobrevive al disco efímero del
    despliegue), el escalador, la configuración, las bandas conformal y las
    proyecciones y el panel de validación ya calculados en JSON. Como máximo
    una versión puede estar ACTIVA.
    """

    class Estado(models.TextChoices):
        CANDIDATA = "CANDIDATA", "Candidata"
        ACTIVA = "ACTIVA", "Activa"
        RECHAZADA = "RECHAZADA", "Rechazada"
        RETIRADA = "RETIRADA", "Retirada"

    id_version = models.AutoField(primary_key=True)

    etiqueta = models.CharField(max_length=50, unique=True)

    receta = models.CharField(max_length=50)

    fecha_entrenamiento = models.DateTimeField()

    datos_hasta = models.CharField(max_length=7)

    snapshot_sha256 = models.CharField(max_length=64)

    estado = models.CharField(
        max_length=10,
        choices=Estado.choices,
        default=Estado.CANDIDATA,
        db_index=True
    )

    metricas = models.JSONField(default=dict)

    pesos = models.BinaryField()

    escalador = models.JSONField(default=dict)

    config = models.JSONField(default=dict)

    bandas = models.JSONField(default=dict)

    proyecciones = models.JSONField(default=dict)

    validacion = models.JSONField(default=dict)

    entrenada_por = models.ForeignKey(
        "accounts.Usuario",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="versiones_proyeccion_entrenadas"
    )

    activada_por = models.ForeignKey(
        "accounts.Usuario",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="versiones_proyeccion_activadas"
    )

    fecha_activacion = models.DateTimeField(null=True, blank=True)

    motivo_decision = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "version_modelo_proyeccion"
        ordering = ["-fecha_entrenamiento", "-id_version"]
        constraints = [
            models.UniqueConstraint(
                fields=["estado"],
                condition=models.Q(estado="ACTIVA"),
                name="version_proyeccion_unica_activa",
            )
        ]

    def __str__(self):
        return f"{self.etiqueta} ({self.estado})"

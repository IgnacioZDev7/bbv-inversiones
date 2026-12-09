from django.db import models


class SectorEmpresa(models.Model):
    id_sector = models.AutoField(primary_key=True)

    nombre = models.CharField(max_length=100)
    descripcion = models.TextField(blank=True, null=True)

    activo = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sector_empresa"
        verbose_name = "Sector Empresa"
        verbose_name_plural = "Sectores Empresa"

    def __str__(self):
        return self.nombre


class Empresa(models.Model):
    id_empresa = models.AutoField(primary_key=True)

    nombre = models.CharField(max_length=255)

    codigo_bbv = models.CharField(
        max_length=50,
        unique=True
    )

    sigla = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )

    sector = models.ForeignKey(
        SectorEmpresa,
        on_delete=models.PROTECT,
        related_name="empresas"
    )

    descripcion = models.TextField(
        blank=True,
        null=True
    )

    sitio_web = models.URLField(
        blank=True,
        null=True
    )

    activa = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "empresa"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class ReporteFinanciero(models.Model):

    TIPO_PERIODO = (
        ("TRIMESTRAL", "Trimestral"),
        ("ANUAL", "Anual"),
    )

    ESTADO_PROCESAMIENTO = (
        ("PENDIENTE", "Pendiente"),
        ("DESCARGADO", "Descargado"),
        ("PROCESADO", "Procesado"),
        # Pasivo total negativo o ecuación contable descuadrada: se conservan
        # los valores del PDF, sin indicadores, hasta una revisión manual.
        ("REVISION", "En revisión"),
        ("ERROR", "Error"),
    )

    id_reporte = models.AutoField(primary_key=True)

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.CASCADE,
        related_name="reportes"
    )

    gestion = models.IntegerField()

    tipo_periodo = models.CharField(
        max_length=20,
        choices=TIPO_PERIODO
    )

    trimestre = models.IntegerField(
        blank=True,
        null=True
    )

    fecha_publicacion = models.DateField(
        blank=True,
        null=True
    )

    fecha_descarga = models.DateTimeField(
        blank=True,
        null=True
    )

    url_pdf = models.URLField(max_length=500)

    nombre_archivo = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    ruta_archivo = models.CharField(
        max_length=500,
        blank=True,
        null=True
    )

    hash_archivo = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    tamano_archivo = models.BigIntegerField(
        blank=True,
        null=True
    )

    estado_procesamiento = models.CharField(
        max_length=50,
        choices=ESTADO_PROCESAMIENTO,
        default="PENDIENTE"
    )

    mensaje_error = models.TextField(
        blank=True,
        null=True
    )

    datos_extraidos_json = models.JSONField(
        blank=True,
        null=True
    )

    UNIDADES = (
        ("MILES_BS", "Miles de bolivianos"),
    )

    # Unidad declarada en el encabezado del PDF; los montos se guardan tal cual
    # (sin convertir). Nula si el encabezado no la declara.
    unidad = models.CharField(
        max_length=20,
        choices=UNIDADES,
        blank=True,
        null=True
    )

    class RevisionResultado(models.TextChoices):
        """Resultado de la revisión humana (services.ingestion.revision_humana)."""

        ACEPTADO = "ACEPTADO", "Aceptado tal como estaba"
        CORREGIDO = "CORREGIDO", "Corregido y aceptado"
        SUGERENCIA = "SUGERENCIA", "Sugerencia de signo aplicada"
        RECHAZADO = "RECHAZADO", "Rechazado"

    # Nulo mientras nadie lo revisó.
    revision_resultado = models.CharField(
        max_length=12, choices=RevisionResultado.choices, blank=True, null=True
    )
    revisado_por = models.ForeignKey(
        "accounts.Usuario",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="reportes_revisados",
    )
    revisado_en = models.DateTimeField(blank=True, null=True)
    comentario_revision = models.TextField(blank=True, null=True)

    class DiagnosticoError(models.TextChoices):
        """Causa de un reporte en ERROR según una petición HEAD a la BBV
        (services.ingestion.diagnostico_errores). No cambia el estado."""

        NO_PUBLICADO_BBV = "NO_PUBLICADO_BBV", "No publicado por la BBV"
        REINTENTABLE = "REINTENTABLE", "Reintentable"

    # Nulo mientras no se diagnosticó (o si la BBV no respondió).
    diagnostico_error = models.CharField(
        max_length=20, choices=DiagnosticoError.choices, blank=True, null=True
    )
    fecha_diagnostico_error = models.DateTimeField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reporte_financiero"
        unique_together = ("empresa", "gestion", "trimestre")

    def __str__(self):
        return f"{self.empresa.nombre} - {self.gestion}"


class CuentaReporte(models.Model):
    """Cuenta del balance general extraída del PDF (código del plan de cuentas BBV)."""

    id_cuenta = models.AutoField(primary_key=True)

    reporte = models.ForeignKey(
        ReporteFinanciero,
        on_delete=models.CASCADE,
        related_name="cuentas"
    )

    # 7 dígitos desde 2024; 5 en los PDF históricos y 4 en algunos emisores.
    codigo = models.CharField(max_length=7)

    nombre = models.CharField(max_length=255)

    # En la unidad del reporte (ReporteFinanciero.unidad), con signo.
    valor = models.DecimalField(max_digits=20, decimal_places=2)

    class EstadoVerificacion(models.TextChoices):
        """Decisión de la verificación humana sobre la cuenta (asistente de carga)."""

        PENDIENTE = "PENDIENTE", "Pendiente"
        CONFIRMADA = "CONFIRMADA", "Confirmada"
        EDITADA = "EDITADA", "Editada"
        SIGNO_APLICADO = "SIGNO_APLICADO", "Signo sugerido aplicado"
        AGREGADA = "AGREGADA", "Agregada a mano"

    estado_verificacion = models.CharField(
        max_length=15, choices=EstadoVerificacion.choices, default=EstadoVerificacion.PENDIENTE
    )
    # Valor tal como se extrajo del PDF; se completa al editar la cuenta o
    # aplicarle el signo sugerido (la pantalla lo muestra tachado).
    valor_original = models.DecimalField(max_digits=20, decimal_places=2, blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "cuenta_reporte"
        unique_together = ("reporte", "codigo")
        indexes = [models.Index(fields=["codigo"], name="cuenta_reporte_codigo_idx")]
        ordering = ["reporte", "codigo"]

    def __str__(self):
        return f"{self.codigo} - {self.nombre}: {self.valor}"

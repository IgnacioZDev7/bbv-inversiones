from django.db import models
from django.utils import timezone

from apps.accounts.models import Usuario


class BitacoraInmutableError(Exception):
    """Se intentó modificar o eliminar una fila de la bitácora de auditoría."""


class BitacoraQuerySet(models.QuerySet):
    """Impide las modificaciones y eliminaciones en bloque desde la aplicación.

    El on_delete=SET_NULL del usuario sigue funcionando: Django lo aplica con el
    _base_manager (un Manager común), no con este QuerySet.
    """

    def update(self, **kwargs):
        raise BitacoraInmutableError("La bitácora de auditoría no se puede modificar.")

    def delete(self):
        raise BitacoraInmutableError("La bitácora de auditoría no se puede eliminar.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise BitacoraInmutableError("La bitácora de auditoría no se puede modificar.")


class BitacoraSistema(models.Model):
    """Registro inmutable de altas, bajas, modificaciones y eventos de seguridad.

    Se escribe desde apps.audit.senales (señales de modelos y de autenticación)
    y desde apps.audit.registro.registrar_evento (eventos resumen).
    """

    class Accion(models.TextChoices):
        ALTA = "ALTA", "Alta"
        BAJA = "BAJA", "Baja"
        MODIFICACION = "MODIFICACION", "Modificación"
        LOGIN = "LOGIN", "Inicio de sesión"
        LOGIN_FALLIDO = "LOGIN_FALLIDO", "Inicio de sesión fallido"
        LOGOUT = "LOGOUT", "Cierre de sesión"
        CAMBIO_ROL = "CAMBIO_ROL", "Cambio de rol"
        CAMBIO_CONTRASENA = "CAMBIO_CONTRASENA", "Cambio de contraseña"
        PROCESO = "PROCESO", "Ejecución de proceso"
        CONSULTA = "CONSULTA", "Consulta"
        EXPORTACION = "EXPORTACION", "Exportación"
        RESPALDO_GENERADO = "RESPALDO_GENERADO", "Respaldo generado"
        RESPALDO_DESCARGADO = "RESPALDO_DESCARGADO", "Respaldo descargado"
        RESPALDO_RESTAURADO = "RESPALDO_RESTAURADO", "Respaldo restaurado"
        ACCESO_DENEGADO = "ACCESO_DENEGADO", "Acceso denegado"
        REVISION = "REVISION", "Revisión de reporte"

    class Modulo(models.TextChoices):
        AUTENTICACION = "autenticacion", "Autenticación"
        EMPRESAS = "empresas", "Empresas"
        PROYECCION = "proyeccion", "Proyección"
        INDICADORES = "indicadores", "Indicadores"
        REPORTES = "reportes", "Reportes"
        EXPORTACION = "exportacion", "Exportación"
        RESPALDOS = "respaldos", "Respaldos"
        USUARIOS = "usuarios", "Usuarios"
        BITACORA = "bitacora", "Bitácora"
        SISTEMA = "sistema", "Sistema"

    class Origen(models.TextChoices):
        API = "api", "API"
        ADMIN = "admin", "Administración de Django"
        COMANDO = "comando", "Comando o sistema"
        PIPELINE = "pipeline", "Pipeline"

    id_bitacora = models.AutoField(primary_key=True)

    fecha = models.DateTimeField(default=timezone.now, db_index=True)

    usuario = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bitacoras"
    )

    # Copia del username: identifica al autor aunque luego se elimine el usuario.
    usuario_nombre = models.CharField(max_length=150, blank=True, default="")

    # Rol principal del usuario al momento del evento (Administrador > Analista
    # > Auditor > Inversionista); vacío si no tenía rol o no hubo usuario.
    rol = models.CharField(max_length=30, blank=True, default="", db_index=True)

    accion = models.CharField(max_length=30, choices=Accion.choices, db_index=True)

    modulo = models.CharField(max_length=20, choices=Modulo.choices, default=Modulo.SISTEMA, db_index=True)

    # db_table del modelo afectado (p. ej. "empresa").
    tabla = models.CharField(max_length=100, db_index=True)

    id_registro = models.CharField(max_length=64, blank=True, default="")

    # Alta y baja: instantánea completa. Modificación: solo los campos cambiados.
    valor_anterior = models.JSONField(null=True, blank=True)
    valor_nuevo = models.JSONField(null=True, blank=True)

    descripcion = models.TextField(blank=True, default="")

    ip = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    user_agent = models.CharField(max_length=255, blank=True, default="")

    origen = models.CharField(max_length=20, choices=Origen.choices, default=Origen.COMANDO)

    objects = BitacoraQuerySet.as_manager()

    class Meta:
        db_table = "bitacora_sistema"
        ordering = ["-fecha", "-id_bitacora"]
        verbose_name = "Bitácora del sistema"
        verbose_name_plural = "Bitácora del sistema"
        indexes = [
            models.Index(fields=["tabla", "id_registro"], name="bitacora_tabla_registro_idx"),
            models.Index(fields=["usuario", "fecha"], name="bitacora_usuario_fecha_idx"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise BitacoraInmutableError("La bitácora de auditoría no se puede modificar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise BitacoraInmutableError("La bitácora de auditoría no se puede eliminar.")

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} {self.accion} {self.tabla} {self.id_registro}"


class ConfiguracionSistema(models.Model):
    id_configuracion = models.AutoField(
        primary_key=True
    )

    clave = models.CharField(
        max_length=100,
        unique=True
    )

    valor = models.TextField()

    descripcion = models.TextField(
        blank=True,
        null=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "configuracion_sistema"

    def __str__(self):
        return self.clave


class TareaProgramada(models.Model):
    id_tarea = models.AutoField(
        primary_key=True
    )

    nombre = models.CharField(
        max_length=150
    )

    descripcion = models.TextField(
        blank=True,
        null=True
    )

    cron = models.CharField(
        max_length=100
    )

    activa = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "tarea_programada"

    def __str__(self):
        return self.nombre


class EjecucionTarea(models.Model):
    id_ejecucion = models.AutoField(
        primary_key=True
    )

    tarea = models.ForeignKey(
        TareaProgramada,
        on_delete=models.CASCADE,
        related_name="ejecuciones"
    )

    fecha_inicio = models.DateTimeField()

    fecha_fin = models.DateTimeField(
        null=True,
        blank=True
    )

    estado = models.CharField(
        max_length=50
    )

    resultado = models.TextField(
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        db_table = "ejecucion_tarea"

    def __str__(self):
        return f"{self.tarea.nombre} - {self.estado}"
"""Bitácora de auditoría real: tabla, registro, valores anterior/nuevo, origen.

bitacora_sistema nunca se escribió antes de esta migración (estaba vacía):
modulo, detalle y created_at se renombran a tabla, descripcion y fecha.
"""
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("audit", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(model_name="bitacorasistema", old_name="modulo", new_name="tabla"),
        migrations.RenameField(model_name="bitacorasistema", old_name="detalle", new_name="descripcion"),
        migrations.RenameField(model_name="bitacorasistema", old_name="created_at", new_name="fecha"),
        migrations.AlterModelOptions(
            name="bitacorasistema",
            options={
                "ordering": ["-fecha", "-id_bitacora"],
                "verbose_name": "Bitácora del sistema",
                "verbose_name_plural": "Bitácora del sistema",
            },
        ),
        migrations.AlterField(
            model_name="bitacorasistema",
            name="tabla",
            field=models.CharField(db_index=True, max_length=100),
        ),
        migrations.AlterField(
            model_name="bitacorasistema",
            name="descripcion",
            field=models.TextField(blank=True, default=""),
            preserve_default=True,
        ),
        migrations.AlterField(
            model_name="bitacorasistema",
            name="fecha",
            field=models.DateTimeField(db_index=True, default=django.utils.timezone.now),
        ),
        migrations.AlterField(
            model_name="bitacorasistema",
            name="accion",
            field=models.CharField(
                choices=[
                    ("ALTA", "Alta"),
                    ("BAJA", "Baja"),
                    ("MODIFICACION", "Modificación"),
                    ("LOGIN", "Inicio de sesión"),
                    ("LOGIN_FALLIDO", "Inicio de sesión fallido"),
                    ("LOGOUT", "Cierre de sesión"),
                    ("CAMBIO_ROL", "Cambio de rol"),
                    ("CAMBIO_CONTRASENA", "Cambio de contraseña"),
                    ("PROCESO", "Ejecución de proceso"),
                ],
                db_index=True,
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name="bitacorasistema",
            name="usuario_nombre",
            field=models.CharField(blank=True, default="", max_length=150),
        ),
        migrations.AddField(
            model_name="bitacorasistema",
            name="id_registro",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddField(
            model_name="bitacorasistema",
            name="valor_anterior",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="bitacorasistema",
            name="valor_nuevo",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="bitacorasistema",
            name="user_agent",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AddField(
            model_name="bitacorasistema",
            name="origen",
            field=models.CharField(
                choices=[
                    ("api", "API"),
                    ("admin", "Administración de Django"),
                    ("comando", "Comando o sistema"),
                    ("pipeline", "Pipeline"),
                ],
                default="comando",
                max_length=20,
            ),
        ),
        migrations.AddIndex(
            model_name="bitacorasistema",
            index=models.Index(fields=["tabla", "id_registro"], name="bitacora_tabla_registro_idx"),
        ),
        migrations.AddIndex(
            model_name="bitacorasistema",
            index=models.Index(fields=["usuario", "fecha"], name="bitacora_usuario_fecha_idx"),
        ),
    ]

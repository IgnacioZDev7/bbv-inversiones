from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('financials', '0006_verificacion_cuentas'),
    ]

    operations = [
        migrations.AddField(
            model_name='reportefinanciero',
            name='diagnostico_error',
            field=models.CharField(blank=True, choices=[('NO_PUBLICADO_BBV', 'No publicado por la BBV'), ('REINTENTABLE', 'Reintentable')], max_length=20, null=True),
        ),
        migrations.AddField(
            model_name='reportefinanciero',
            name='fecha_diagnostico_error',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]

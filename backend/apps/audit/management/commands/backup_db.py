from django.core.management.base import BaseCommand, CommandError

from apps.audit.services import create_backup, get_backups_dir


class Command(BaseCommand):
    """
    Write a full JSON dump of the database into scripts/backups/.

    Wraps `dumpdata` excluding `contenttypes` and `auth.permission`, which are
    rebuilt by migrations and would otherwise break `loaddata` on restore.
    Every run is recorded as an `EjecucionTarea` row.
    """

    help = "Genera un respaldo JSON de la base de datos en scripts/backups/."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default=None,
            help=(
                "Ruta de salida del respaldo. Por defecto se escribe un archivo "
                "con marca de tiempo dentro de scripts/backups/."
            ),
        )

    def handle(self, *args, **options):
        try:
            resultado = create_backup(output=options["output"])
        except Exception as exc:
            raise CommandError(f"No se pudo generar el respaldo: {exc}")

        self.stdout.write(
            self.style.SUCCESS(f"Respaldo generado en: {resultado['ruta']}")
        )
        self.stdout.write(f"Tamano: {resultado['tamano_bytes']} bytes")
        self.stdout.write(f"Directorio de respaldos: {get_backups_dir()}")
        self.stdout.write(
            f"Ejecucion registrada (EjecucionTarea): #{resultado['id_ejecucion']}"
        )

from django.core.management.base import BaseCommand, CommandError

from apps.audit.services import BackupFileError, restore_backup, validate_backup_file

CONFIRMACIONES = {"si", "sí", "s", "yes", "y"}


class Command(BaseCommand):
    """
    Restore a JSON backup with `loaddata`.

    The file is validated (it must exist and be parseable JSON) before the
    database is touched, and the restore only proceeds with `--force` or an
    explicit interactive confirmation.
    """

    help = "Restaura la base de datos desde un respaldo JSON generado por backup_db."

    def add_arguments(self, parser):
        parser.add_argument(
            "archivo",
            help="Ruta del archivo JSON de respaldo a restaurar.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            default=False,
            help="Omite la confirmacion interactiva y restaura directamente.",
        )

    def handle(self, *args, **options):
        ruta = options["archivo"]

        # Validate before any confirmation so a bad path never reaches the DB.
        try:
            archivo = validate_backup_file(ruta)
        except BackupFileError as exc:
            raise CommandError(str(exc))

        if not options["force"]:
            self.stdout.write(
                self.style.WARNING(
                    "Esta operacion sobrescribira los datos actuales de la base de datos."
                )
            )
            self.stdout.write(f"Archivo a restaurar: {archivo}")

            try:
                respuesta = input("Escriba 'si' para confirmar la restauracion: ")
            except (EOFError, KeyboardInterrupt):
                raise CommandError("Restauracion cancelada por el usuario.")

            if respuesta.strip().lower() not in CONFIRMACIONES:
                raise CommandError("Restauracion cancelada. Use --force para omitir la confirmacion.")

        try:
            resultado = restore_backup(archivo)
        except BackupFileError as exc:
            raise CommandError(str(exc))
        except Exception as exc:
            raise CommandError(f"No se pudo restaurar el respaldo: {exc}")

        self.stdout.write(self.style.SUCCESS(f"Base de datos restaurada desde: {archivo}"))
        self.stdout.write(f"Objetos restaurados: {resultado['restaurados']}")
        if resultado["excluidos_bitacora"]:
            self.stdout.write(
                f"Filas de la bitacora omitidas (la bitacora no se restaura): {resultado['excluidos_bitacora']}"
            )

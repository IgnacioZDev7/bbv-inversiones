from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

SNAPSHOT_POR_DEFECTO = Path("data") / "proyeccion" / "snapshot_reportes_procesados.csv"
MODELO_POR_DEFECTO = Path("ml_models") / "proyeccion" / "v1"
INFORME_POR_DEFECTO = Path("..") / "docs" / "ml" / "informe_red_neuronal.md"
IMAGENES_POR_DEFECTO = Path("..") / "docs" / "ml" / "img"


class Command(BaseCommand):
    """
    Entrena y evalúa la red de proyección de activo, pasivo y patrimonio:
    extrae el snapshot de reportes PROCESADOS (la BD solo se lee), corre el
    backtesting principal (origen 2025-T4) y los 3 de robustez, guarda el
    modelo final (origen 2025-T4) y escribe el informe con sus gráficos.

    Con --desde-snapshot no toca la BD y usa el snapshot existente.
    """

    help = "Entrena y evalúa la red neuronal de proyección financiera."

    def add_arguments(self, parser):
        parser.add_argument("--snapshot", default=str(SNAPSHOT_POR_DEFECTO),
                            help="Ruta del snapshot CSV (relativa a backend/).")
        parser.add_argument("--desde-snapshot", action="store_true",
                            help="Usar el snapshot existente sin leer la BD.")
        parser.add_argument("--salida", default=str(MODELO_POR_DEFECTO),
                            help="Carpeta del modelo versionado (relativa a backend/).")
        parser.add_argument("--informe", default=str(INFORME_POR_DEFECTO),
                            help="Ruta del informe markdown (relativa a backend/).")
        parser.add_argument("--img", default=str(IMAGENES_POR_DEFECTO),
                            help="Carpeta de los gráficos PNG (relativa a backend/).")

    def handle(self, *args, **options):
        try:
            from ml.proyeccion import pipeline
        except ImportError as error:
            raise CommandError(
                f"Faltan dependencias de ML ({error}). Instalar con: pip install -r requirements/ml.txt"
            )

        base = Path(settings.BASE_DIR)
        snapshot = base / options["snapshot"]
        if options["desde_snapshot"] and not snapshot.exists():
            raise CommandError(f"No existe el snapshot {snapshot}.")

        resultado = pipeline.ejecutar(
            ruta_snapshot=snapshot,
            dir_modelo=base / options["salida"],
            ruta_informe=base / options["informe"],
            dir_img=base / options["img"],
            extraer=not options["desde_snapshot"],
            log=self.stdout.write,
            ruta_mostrada=("backend/" + options["snapshot"]).replace("\\", "/"),
        )
        veredicto = resultado["veredicto"]
        self.stdout.write(
            f"Criterio: {'CUMPLE' if veredicto['cumple'] else 'NO CUMPLE'} "
            f"(principal: {'mejora' if veredicto['gana_principal'] else 'no mejora'}; "
            f"robustez: {veredicto['robustez_ganados']}/{veredicto['robustez_total']})."
        )

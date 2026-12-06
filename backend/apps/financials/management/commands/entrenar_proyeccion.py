from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

# Rutas por defecto de cada versión (relativas a backend/).
RUTAS = {
    "v1": {
        "snapshot": Path("data") / "proyeccion" / "snapshot_reportes_procesados.csv",
        "salida": Path("ml_models") / "proyeccion" / "v1",
        "informe": Path("..") / "docs" / "ml" / "informe_red_neuronal.md",
        "img": Path("..") / "docs" / "ml" / "img",
    },
    "v2": {
        "snapshot": Path("data") / "proyeccion" / "snapshot_cuentas_v2.csv",
        "salida": Path("ml_models") / "proyeccion" / "v2",
        "informe": Path("..") / "docs" / "ml" / "informe_red_neuronal_v2.md",
        "img": Path("..") / "docs" / "ml" / "img" / "v2",
    },
}


class Command(BaseCommand):
    """
    Entrena y evalúa la red de proyección de activo, pasivo y patrimonio:
    extrae el snapshot de reportes PROCESADOS (la BD solo se lee), corre el
    backtesting principal (origen 2025-T4) y los 3 de robustez, guarda el
    modelo final (origen 2025-T4) y escribe el informe con sus gráficos.

    --experimento v1 (por defecto): experimento 1.
    --experimento v2: features nuevas (utilidad desacumulada con cierre fiscal
    inferido, posición fiscal y disponibilidades), criterio 2 con bootstrap y
    bandas conformal. Vuelve a correr el experimento 1 con su snapshot como
    comparación y control de reproducción (sin tocar ml_models/proyeccion/v1).

    Con --desde-snapshot no toca la BD y usa el snapshot existente.
    """

    help = "Entrena y evalúa la red neuronal de proyección financiera."

    def add_arguments(self, parser):
        # "--version" lo reserva Django (versión del framework).
        parser.add_argument("--experimento", choices=sorted(RUTAS), default="v1",
                            help="Experimento a correr (v1 o v2).")
        parser.add_argument("--snapshot", default=None,
                            help="Ruta del snapshot CSV (relativa a backend/).")
        parser.add_argument("--desde-snapshot", action="store_true",
                            help="Usar el snapshot existente sin leer la BD.")
        parser.add_argument("--salida", default=None,
                            help="Carpeta del modelo versionado (relativa a backend/).")
        parser.add_argument("--informe", default=None,
                            help="Ruta del informe markdown (relativa a backend/).")
        parser.add_argument("--img", default=None,
                            help="Carpeta de los gráficos PNG (relativa a backend/).")

    def handle(self, *args, **options):
        try:
            from ml.proyeccion import pipeline, pipeline_v2
        except ImportError as error:
            raise CommandError(
                f"Faltan dependencias de ML ({error}). Instalar con: pip install -r requirements/ml.txt"
            )

        version = options["experimento"]
        rutas = {clave: str(options[clave] or valor) for clave, valor in RUTAS[version].items()}
        base = Path(settings.BASE_DIR)
        snapshot = base / rutas["snapshot"]
        if options["desde_snapshot"] and not snapshot.exists():
            raise CommandError(f"No existe el snapshot {snapshot}.")
        ruta_mostrada = ("backend/" + rutas["snapshot"]).replace("\\", "/")

        if version == "v2":
            resultado = pipeline_v2.ejecutar_v2(
                ruta_snapshot=snapshot,
                ruta_snapshot_v1=base / RUTAS["v1"]["snapshot"],
                dir_modelo=base / rutas["salida"],
                dir_modelo_v1=base / RUTAS["v1"]["salida"],
                ruta_informe=base / rutas["informe"],
                dir_img=base / rutas["img"],
                extraer=not options["desde_snapshot"],
                log=self.stdout.write,
                ruta_mostrada=ruta_mostrada,
            )
        else:
            resultado = pipeline.ejecutar(
                ruta_snapshot=snapshot,
                dir_modelo=base / rutas["salida"],
                ruta_informe=base / rutas["informe"],
                dir_img=base / rutas["img"],
                extraer=not options["desde_snapshot"],
                log=self.stdout.write,
                ruta_mostrada=ruta_mostrada,
            )
        veredicto = resultado["veredicto"]
        self.stdout.write(
            f"Criterio 1 ({version}): {'CUMPLE' if veredicto['cumple'] else 'NO CUMPLE'} "
            f"(principal: {'mejora' if veredicto['gana_principal'] else 'no mejora'}; "
            f"robustez: {veredicto['robustez_ganados']}/{veredicto['robustez_total']})."
        )

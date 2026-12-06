import json
import tempfile
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.analytics import proyeccion as servicio

DIR_SNAPSHOTS = Path("data") / "proyeccion"
DIR_ARTEFACTOS = Path("ml_models") / "proyeccion" / "produccion"
DIR_V1 = Path("ml_models") / "proyeccion" / "v1"
METRICAS_V2 = Path("ml_models") / "proyeccion" / "v2" / "metricas.json"


def _escribir_json(ruta, contenido):
    texto = json.dumps(contenido, ensure_ascii=False, indent=2, default=str) + "\n"
    Path(ruta).write_bytes(texto.encode("utf-8"))


class Command(BaseCommand):
    """
    Entrena la receta de producción de la red de proyección (modelo final v1,
    mlp_v6_o64) con los reportes PROCESADOS hasta el último trimestre con datos
    y la registra como la versión ACTIVA inicial (campeona inicial).

    - Snapshot nuevo en data/proyeccion/snapshot_produccion_<AAAA>T<n>.csv
      (no toca los snapshots de los experimentos). Con --snapshot se usa uno
      existente sin leer la BD.
    - Bandas conformal rolling (ml/proyeccion/produccion.py).
    - Panel de validación 2026: resultados guardados del experimento 1
      (origen 2025-T4), no se recalculan.
    - Artefactos de trazabilidad en ml_models/proyeccion/produccion/<etiqueta>/.

    Falla si ya hay una versión activa: las siguientes versiones se entrenan
    con el reentrenamiento campeona/retadora (POST /api/proyeccion/reentrenar/).
    """

    help = "Entrena la red de proyección de producción y la registra como versión activa inicial."

    def add_arguments(self, parser):
        parser.add_argument("--snapshot", default=None,
                            help="Snapshot CSV existente (relativo a backend/); no lee la BD.")

    def _snapshot(self, base, opcion):
        from ml.proyeccion import datos

        if opcion:
            ruta = base / opcion
            if not ruta.exists():
                raise CommandError(f"No existe el snapshot {ruta}.")
            df, hash_snapshot = datos.cargar_snapshot(ruta)
            return df, hash_snapshot, ruta

        with tempfile.TemporaryDirectory() as carpeta:
            temporal = Path(carpeta) / "snapshot.csv"
            hash_snapshot = datos.guardar_snapshot(datos.extraer_snapshot(), temporal)
            df, _ = datos.cargar_snapshot(temporal)
            universo = datos.filtrar_universo(df)
            corte = max(datos.indice_trimestre(g, t) for g, t in zip(universo["gestion"], universo["trimestre"]))
            gestion, trimestre = datos.trimestre_de_indice(corte)
            ruta = base / DIR_SNAPSHOTS / f"snapshot_produccion_{gestion}T{trimestre}.csv"
            if ruta.exists() and datos.hash_archivo(ruta) != hash_snapshot:
                raise CommandError(
                    f"{ruta} ya existe con otro contenido (los datos cambiaron). Usar --snapshot para "
                    "reproducirlo o moverlo antes de extraer uno nuevo."
                )
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(temporal.read_bytes())
        return df, hash_snapshot, ruta

    def handle(self, *args, **options):
        try:
            from ml.proyeccion import produccion

            produccion._ml()
        except (ImportError, RuntimeError) as error:
            raise CommandError(str(error))

        actual = servicio.version_activa()
        if actual is not None:
            raise CommandError(
                f"Ya hay una versión activa ({actual.etiqueta}). Las versiones nuevas se entrenan con el "
                "reentrenamiento campeona/retadora."
            )

        inicio = time.perf_counter()
        base = Path(settings.BASE_DIR)
        df, hash_snapshot, ruta_snapshot = self._snapshot(base, options["snapshot"])
        ruta_mostrada = "backend/" + ruta_snapshot.relative_to(base).as_posix()
        self.stdout.write(f"Snapshot {ruta_mostrada} (sha256 {hash_snapshot}), {len(df)} reportes.")

        resultado = produccion.entrenar_produccion(df, hash_snapshot, log=self.stdout.write)
        version = resultado["version"]
        validacion = produccion.validacion_experimento_v1(base / DIR_V1, base / METRICAS_V2)
        version["validacion"] = validacion
        version["metricas"]["validacion_2026"] = {
            "origen": validacion["origen"],
            "mae_variacion_promedio": validacion["metricas"]["mae_variacion_promedio"],
            "cobertura_banda": validacion["metricas"]["cobertura_banda"]["global"],
        }
        version["metricas"]["snapshot"] = {"ruta": ruta_mostrada, "sha256": hash_snapshot}

        etiqueta = servicio._etiqueta_disponible(version["datos_hasta"])
        carpeta = base / DIR_ARTEFACTOS / etiqueta
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "pesos.pt").write_bytes(version["pesos"])
        _escribir_json(carpeta / "config.json", {
            "etiqueta": etiqueta,
            "fecha_entrenamiento": version["fecha_entrenamiento"].isoformat(timespec="seconds"),
            "datos_hasta": version["datos_hasta"],
            "snapshot": {"ruta": ruta_mostrada, "sha256": hash_snapshot},
            **version["config"],
        })
        _escribir_json(carpeta / "escalador.json", version["escalador"])
        _escribir_json(carpeta / "metricas.json", version["metricas"])
        _escribir_json(carpeta / "bandas.json", version["bandas"])

        registrada = servicio.crear_version(version, estado=servicio.Estado.ACTIVA, motivo="versión inicial")
        self._resumen(registrada, resultado, validacion, carpeta, time.perf_counter() - inicio)

    def _resumen(self, version, resultado, validacion, carpeta, duracion):
        metricas = version.metricas
        self.stdout.write(f"Versión {version.etiqueta} registrada como ACTIVA (id {version.pk}).")
        self.stdout.write(f"Corte: {version.datos_hasta}. Empresas proyectadas: {metricas['n_empresas_proyectadas']}.")
        for empresa, motivo in sorted(metricas["empresas_sin_proyeccion"].items()):
            self.stdout.write(f"  Sin proyección {empresa}: {motivo}")
        promedio = validacion["metricas"]["mae_variacion_promedio"]
        cobertura = validacion["metricas"]["cobertura_banda"]["global"]
        self.stdout.write(
            f"Validación {validacion['origen']} (experimento 1): MAE variación promedio red={promedio['red']:.5f}, "
            f"naive={promedio['naive']:.5f}, naive_estacional={promedio['naive_estacional']:.5f}; "
            f"cobertura conformal {cobertura['cobertura']:.3f} (n={cobertura['n']})."
        )
        reciente = metricas["evaluacion_ventana_reciente"]
        self.stdout.write(
            f"Ventana reciente {reciente['ventana'][0]}..{reciente['ventana'][-1]} desde {reciente['origen']}: "
            + ", ".join(f"{m}={v:.5f}" for m, v in reciente["puntajes"].items())
            + f" ({reciente['n_pares']} pares, {reciente['n_empresas']} empresas)."
        )
        self.stdout.write(f"Artefactos en {carpeta}. Duración total: {duracion / 60:.1f} min.")

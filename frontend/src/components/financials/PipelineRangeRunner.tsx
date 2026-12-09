import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { avisarRevisionActualizada, getPeriodosPipeline, type PeriodoGrilla } from '../../services/apiServices';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import { useEjecucionPipeline } from '../../hooks/useEjecucionPipeline';
import GrillaPeriodos, { clavePeriodo, esSeleccionable } from '../pipeline/GrillaPeriodos';
import ProgresoEjecucion from '../pipeline/ProgresoEjecucion';
import { mensajeErrorApi } from '../../utils/erroresApi';

interface PipelineRangeRunnerProps {
  empresaId: number;
  onDone?: () => void;
}

const ANIO_ACTUAL = new Date().getFullYear();

/**
 * Ejecución del pipeline sobre los trimestres elegidos. Corre en segundo plano
 * en el backend; aquí se consulta el avance y se puede cancelar al instante.
 */
export default function PipelineRangeRunner({ empresaId, onDone }: PipelineRangeRunnerProps) {
  const [desde, setDesde] = useState(ANIO_ACTUAL - 1);
  const [hasta, setHasta] = useState(ANIO_ACTUAL);
  const [periodos, setPeriodos] = useState<PeriodoGrilla[]>([]);
  const [cargando, setCargando] = useState(false);
  const [errorGrilla, setErrorGrilla] = useState<string | null>(null);
  const [seleccion, setSeleccion] = useState<Set<string>>(new Set());
  const [recarga, setRecarga] = useState(0);

  const { notify } = useUIFeedback();
  const { ejecucion, error, iniciando, enCurso, iniciar, cancelar, reiniciar } = useEjecucionPipeline((final) => {
    setRecarga((n) => n + 1);
    onDone?.();
    avisarRevisionActualizada();
    const porRevisar = final.periodos.filter((p) => p.estado === 'verificar' || p.estado === 'revision').length;
    if (porRevisar > 0) notify(`Ejecución terminada: ${porRevisar} periodo(s) en revisión.`, 'warning');
  });
  const enRevision = (ejecucion?.periodos ?? []).filter(
    (p) => (p.estado === 'verificar' || p.estado === 'revision') && p.id_reporte,
  );

  const rangoValido = desde >= 1990 && hasta <= ANIO_ACTUAL && desde <= hasta && hasta - desde <= 30;

  useEffect(() => {
    if (!empresaId || !rangoValido) return;
    let vigente = true;
    setCargando(true);
    setErrorGrilla(null);
    getPeriodosPipeline(empresaId, desde, hasta)
      .then((r) => {
        if (!vigente) return;
        setPeriodos(r.periodos);
        // Por defecto se eligen los disponibles (no los que fallaron antes).
        setSeleccion(new Set(r.periodos.filter((p) => p.estado === 'disponible').map(clavePeriodo)));
      })
      .catch((err) => vigente && setErrorGrilla(mensajeErrorApi(err, 'No se pudieron cargar los periodos.')))
      .finally(() => vigente && setCargando(false));
    return () => {
      vigente = false;
    };
  }, [empresaId, desde, hasta, rangoValido, recarga]);

  const alternar = (p: PeriodoGrilla) =>
    setSeleccion((previa) => {
      const nueva = new Set(previa);
      const k = clavePeriodo(p);
      if (nueva.has(k)) nueva.delete(k);
      else nueva.add(k);
      return nueva;
    });

  const elegidos = useMemo(
    () => periodos.filter((p) => esSeleccionable(p) && seleccion.has(clavePeriodo(p))),
    [periodos, seleccion],
  );
  const noPublicados = periodos.filter((p) => p.estado === 'no_publicado').length;

  const entrada =
    'w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 outline-none focus:ring-2 focus:ring-brand-500/30 disabled:opacity-60 dark:border-gray-600 dark:bg-gray-900 dark:text-white';

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        <label className="text-xs font-semibold text-gray-700 dark:text-gray-300">
          Desde el año
          <input
            type="number"
            min={1990}
            max={ANIO_ACTUAL}
            value={desde}
            disabled={enCurso}
            onChange={(e) => setDesde(Number(e.target.value))}
            className={`mt-1 ${entrada}`}
          />
        </label>
        <label className="text-xs font-semibold text-gray-700 dark:text-gray-300">
          Hasta el año
          <input
            type="number"
            min={1990}
            max={ANIO_ACTUAL}
            value={hasta}
            disabled={enCurso}
            onChange={(e) => setHasta(Number(e.target.value))}
            className={`mt-1 ${entrada}`}
          />
        </label>
      </div>
      {!rangoValido && (
        <p className="text-xs font-semibold text-red-700 dark:text-red-300">
          Rango inválido: de 1990 a {ANIO_ACTUAL}, con "desde" menor o igual a "hasta".
        </p>
      )}

      {errorGrilla && <p className="text-xs font-semibold text-red-700 dark:text-red-300">{errorGrilla}</p>}
      {cargando ? (
        <div className="h-24 animate-pulse rounded-xl bg-gray-100 dark:bg-gray-800" />
      ) : (
        !ejecucion && (
          <>
            <GrillaPeriodos periodos={periodos} seleccion={seleccion} onAlternar={alternar} deshabilitado={enCurso} />
            <p className="text-xs text-gray-600 dark:text-gray-400">
              Se procesarán {elegidos.length} periodo{elegidos.length !== 1 ? 's' : ''}.
              {noPublicados > 0 && ` ${noPublicados} aún no se publicaron y no se pueden elegir.`}
            </p>
          </>
        )
      )}

      {ejecucion && <ProgresoEjecucion ejecucion={ejecucion} />}
      {ejecucion && !enCurso && enRevision.length > 0 && (
        <Link
          to={`/reportes/${enRevision[0].id_reporte}/revision`}
          className="inline-flex rounded-lg bg-brand-600 px-4 py-2 text-sm font-bold text-white hover:bg-brand-700"
        >
          Revisar ahora ({enRevision.length})
        </Link>
      )}
      {error && <p className="text-xs font-semibold text-red-700 dark:text-red-300">{error}</p>}
      {ejecucion?.estado === 'CANCELADO' && (
        <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">Ejecución cancelada. No se procesa ningún periodo más.</p>
      )}

      <div className="flex justify-end gap-3 pt-2">
        {enCurso && (
          <button
            type="button"
            onClick={cancelar}
            className="rounded-lg border border-red-300 px-5 py-2.5 text-sm font-semibold text-red-700 hover:bg-red-50 dark:border-red-500/50 dark:text-red-300 dark:hover:bg-red-500/10"
          >
            Cancelar proceso
          </button>
        )}
        {ejecucion && !enCurso ? (
          <button
            type="button"
            onClick={reiniciar}
            className="rounded-lg bg-brand-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Nueva ejecución
          </button>
        ) : (
          !ejecucion && (
            <button
              type="button"
              onClick={() => iniciar(empresaId, elegidos.map(({ gestion, trimestre }) => ({ gestion, trimestre })))}
              disabled={elegidos.length === 0 || iniciando || !rangoValido}
              className="rounded-lg bg-brand-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {iniciando ? 'Iniciando…' : 'Iniciar'}
            </button>
          )
        )}
      </div>
    </div>
  );
}

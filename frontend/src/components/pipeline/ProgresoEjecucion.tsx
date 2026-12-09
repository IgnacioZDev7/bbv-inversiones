import { Link } from 'react-router';
import type { EjecucionEnSegundoPlano, EstadoPeriodoEjecucion, PeriodoEjecucion } from '../../services/apiServices';
import { formatoNumero } from '../../utils/formatoBolivia';

export const ETIQUETA_PERIODO: Record<EstadoPeriodoEjecucion, string> = {
  pendiente: 'En espera',
  en_curso: 'Procesando',
  procesado: 'Cuadra, sin hallazgos',
  verificar: 'Requiere verificación',
  revision: 'En revisión',
  error: 'Error',
  cancelado: 'Cancelado',
};

export const CLASE_PERIODO: Record<EstadoPeriodoEjecucion, string> = {
  pendiente: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
  en_curso: 'bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200',
  procesado: 'bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-200',
  verificar: 'bg-amber-50 text-amber-900 dark:bg-amber-500/15 dark:text-amber-200',
  revision: 'bg-amber-50 text-amber-900 dark:bg-amber-500/15 dark:text-amber-200',
  error: 'bg-red-50 text-red-800 dark:bg-red-500/15 dark:text-red-200',
  cancelado: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
};

const duracion = (ms: number | null) =>
  ms === null ? '' : ms < 1000 ? `${ms} ms` : `${formatoNumero(ms / 1000, 1)} s`;

/** Ícono de estado de una etapa: spinner, check, ✕ o punto en espera. */
export function IconoEtapa({ estado }: { estado: EstadoPeriodoEjecucion }) {
  if (estado === 'en_curso') {
    return (
      <span
        className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-brand-600 border-t-transparent motion-reduce:animate-none dark:border-brand-300 dark:border-t-transparent"
        aria-label="En curso"
      />
    );
  }
  if (estado === 'procesado') {
    return (
      <svg className="h-4 w-4 text-emerald-600 dark:text-emerald-400" viewBox="0 0 20 20" fill="none" aria-label="Completada">
        <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"
          className="animar-trazo" />
      </svg>
    );
  }
  if (estado === 'error') {
    return (
      <svg className="h-4 w-4 text-red-600 dark:text-red-400" viewBox="0 0 20 20" fill="none" aria-label="Falló">
        <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    );
  }
  return <span className="inline-block h-2 w-2 rounded-full bg-gray-300 dark:bg-gray-600" aria-label="En espera" />;
}

export function FilaPeriodo({ periodo }: { periodo: PeriodoEjecucion }) {
  return (
    <div className="rounded-xl border border-gray-200 p-3 dark:border-gray-700">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-gray-900 dark:text-white">
          {periodo.gestion} · T{periodo.trimestre}
        </span>
        <span className="flex items-center gap-2">
          {periodo.id_reporte && (periodo.estado === 'verificar' || periodo.estado === 'revision') && (
            <Link
              to={`/reportes/${periodo.id_reporte}/revision`}
              className="text-xs font-semibold text-brand-700 hover:underline dark:text-brand-300"
            >
              Verificar
            </Link>
          )}
          <span className={`whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-semibold ${CLASE_PERIODO[periodo.estado]}`}>
            {ETIQUETA_PERIODO[periodo.estado]}
            {periodo.aprobado_por_regla ? ' · aprobado por regla' : ''}
          </span>
        </span>
      </div>
      <ol className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {periodo.etapas.map((etapa) => (
          <li key={etapa.clave} className="flex items-start gap-2 text-xs text-gray-700 dark:text-gray-300">
            <span className="mt-0.5"><IconoEtapa estado={etapa.estado} /></span>
            <span className="min-w-0">
              <span className="block font-medium">{etapa.nombre}</span>
              <span className="block text-gray-500 dark:text-gray-400">{duracion(etapa.duracion_ms)}</span>
              {etapa.error && (
                <span className="block break-words text-red-700 dark:text-red-300" title={etapa.error}>
                  {etapa.error.length > 120 ? `${etapa.error.slice(0, 120)}…` : etapa.error}
                </span>
              )}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Progreso global y detalle por periodo de una ejecución. */
export default function ProgresoEjecucion({ ejecucion }: { ejecucion: EjecucionEnSegundoPlano }) {
  const porcentaje = ejecucion.total ? Math.round((ejecucion.terminados / ejecucion.total) * 100) : 0;
  return (
    <div className="space-y-3">
      <div>
        <div className="flex items-center justify-between text-sm text-gray-700 dark:text-gray-300">
          <span>
            {ejecucion.terminados} de {ejecucion.total} periodo{ejecucion.total !== 1 ? 's' : ''}
          </span>
          <span className="font-semibold">{porcentaje} %</span>
        </div>
        <div
          className="mt-1 h-2 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800"
          role="progressbar"
          aria-valuenow={porcentaje}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="h-full rounded-full bg-brand-600 transition-all duration-500 dark:bg-brand-400" style={{ width: `${porcentaje}%` }} />
        </div>
      </div>
      <div className="max-h-[28rem] space-y-2 overflow-y-auto pr-1">
        {ejecucion.periodos.map((p) => (
          <FilaPeriodo key={`${p.gestion}-${p.trimestre}`} periodo={p} />
        ))}
      </div>
    </div>
  );
}

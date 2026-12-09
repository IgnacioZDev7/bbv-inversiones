import type { EjecucionEnSegundoPlano, PeriodoEjecucion } from '../../../services/apiServices';
import { CLASE_PERIODO, ETIQUETA_PERIODO, IconoEtapa } from '../ProgresoEjecucion';
import { formatoNumero } from '../../../utils/formatoBolivia';

const duracion = (ms: number | null) => (ms === null ? '' : ms < 1000 ? `${ms} ms` : `${formatoNumero(ms / 1000, 1)} s`);

export const esAmbar = (p: PeriodoEjecucion) => p.estado === 'verificar' || p.estado === 'revision';

/** Miniatura de la hoja del PDF; mientras el periodo se procesa, una línea de escaneo la recorre. */
function MiniaturaPdf({ escaneando, estado }: { escaneando: boolean; estado: PeriodoEjecucion['estado'] }) {
  const borde =
    estado === 'procesado'
      ? 'border-emerald-400 dark:border-emerald-500/60'
      : esAmbar({ estado } as PeriodoEjecucion)
        ? 'border-amber-400 dark:border-amber-500/60'
        : estado === 'error'
          ? 'border-red-400 dark:border-red-500/60'
          : escaneando
            ? 'border-brand-400 dark:border-brand-400/70'
            : 'border-gray-200 dark:border-gray-700';
  return (
    <div className={`relative h-28 w-20 shrink-0 overflow-hidden rounded-md border-2 bg-white dark:bg-gray-900 ${borde}`} aria-hidden="true">
      <div className="space-y-1.5 p-2">
        <div className="h-1.5 w-10 rounded bg-gray-300 dark:bg-gray-600" />
        <div className="h-1 w-14 rounded bg-gray-200 dark:bg-gray-700" />
        {Array.from({ length: 9 }).map((_, i) => (
          <div key={i} className="flex justify-between gap-1">
            <div className="h-1 rounded bg-gray-200 dark:bg-gray-700" style={{ width: `${30 + ((i * 17) % 25)}%` }} />
            <div className="h-1 w-3 rounded bg-gray-300 dark:bg-gray-600" />
          </div>
        ))}
      </div>
      <span className="absolute bottom-1 right-1 rounded bg-red-600 px-1 text-[8px] font-bold text-white">PDF</span>
      {escaneando && (
        <span className="linea-escaneo absolute inset-x-0 h-0.5 bg-brand-500 shadow-[0_0_10px_3px_rgba(42,116,179,0.55)] dark:bg-brand-300" />
      )}
    </div>
  );
}

function TarjetaPeriodo({ periodo }: { periodo: PeriodoEjecucion }) {
  const escaneando = periodo.estado === 'en_curso';
  return (
    <li className="flex gap-4 rounded-2xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-white/[0.03]">
      <MiniaturaPdf escaneando={escaneando} estado={periodo.estado} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-base font-bold text-gray-900 dark:text-white">
            {periodo.gestion} · T{periodo.trimestre}
          </span>
          <span className={`whitespace-nowrap rounded-md px-2 py-0.5 text-xs font-semibold ${CLASE_PERIODO[periodo.estado]}`}>
            {ETIQUETA_PERIODO[periodo.estado]}
            {periodo.aprobado_por_regla ? ' · aprobado por regla' : ''}
          </span>
        </div>
        <ol className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-4" aria-label={`Etapas de ${periodo.gestion}-T${periodo.trimestre}`}>
          {periodo.etapas.map((etapa, indice) => (
            <li key={etapa.clave} className="flex items-start gap-2 text-xs text-gray-700 dark:text-gray-300">
              <span className="mt-0.5">
                <IconoEtapa estado={etapa.estado} />
              </span>
              <span className="min-w-0">
                <span className="block font-semibold">
                  {indice + 1}. {etapa.nombre}
                </span>
                <span className="block tabular-nums text-gray-600 dark:text-gray-400">{duracion(etapa.duracion_ms)}</span>
                {etapa.error && (
                  <span className="block break-words text-red-700 dark:text-red-300" title={etapa.error}>
                    ✕ {etapa.error.length > 110 ? `${etapa.error.slice(0, 110)}…` : etapa.error}
                  </span>
                )}
              </span>
            </li>
          ))}
        </ol>
        {periodo.mensaje && periodo.estado !== 'en_curso' && (
          <p className={`mt-2 text-xs ${periodo.estado === 'error' ? 'text-red-700 dark:text-red-300' : 'text-gray-700 dark:text-gray-300'}`}>{periodo.mensaje}</p>
        )}
      </div>
    </li>
  );
}

export interface PasoExtraccionProps {
  ejecucion: EjecucionEnSegundoPlano;
  enCurso: boolean;
  error: string | null;
  alCancelar: () => void;
  alVerificar: () => void;
  alVerResultado: () => void;
}

/** Paso 2: avance real por periodo y etapa (polling al backend), cancelable al instante. */
export default function PasoExtraccion({ ejecucion, enCurso, error, alCancelar, alVerificar, alVerResultado }: PasoExtraccionProps) {
  const porcentaje = ejecucion.total ? Math.round((ejecucion.terminados / ejecucion.total) * 100) : 0;
  const verdes = ejecucion.periodos.filter((p) => p.estado === 'procesado').length;
  const ambar = ejecucion.periodos.filter(esAmbar).length;
  const rojos = ejecucion.periodos.filter((p) => p.estado === 'error').length;
  const cancelados = ejecucion.periodos.filter((p) => p.estado === 'cancelado').length;
  const terminada = !enCurso;

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-white/[0.03]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-gray-900 dark:text-white" aria-live="polite">
              {ejecucion.terminados} de {ejecucion.total} periodo{ejecucion.total !== 1 ? 's' : ''}
            </p>
            <p className="text-xs text-gray-600 dark:text-gray-400">
              {ejecucion.empresa_nombre} ({ejecucion.empresa_codigo}) · Aprobación automática {ejecucion.aprobar_automatico ? 'activada' : 'desactivada'}
            </p>
          </div>
          {enCurso && (
            <button
              type="button"
              onClick={alCancelar}
              className="rounded-lg border border-red-300 px-5 py-2 text-sm font-bold text-red-700 hover:bg-red-50 dark:border-red-500/50 dark:text-red-300 dark:hover:bg-red-500/10"
            >
              Cancelar
            </button>
          )}
        </div>
        <div
          className="mt-3 h-2.5 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800"
          role="progressbar"
          aria-label="Avance de la ejecución"
          aria-valuenow={porcentaje}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="h-full rounded-full bg-brand-600 transition-all duration-500 motion-reduce:transition-none dark:bg-brand-400" style={{ width: `${porcentaje}%` }} />
        </div>
        {error && <p className="mt-2 text-xs font-semibold text-red-700 dark:text-red-300">{error}</p>}
        {ejecucion.estado === 'CANCELADO' && (
          <p className="mt-2 text-sm font-semibold text-gray-800 dark:text-gray-200">Ejecución cancelada: no se procesa ningún periodo más.</p>
        )}
        {ejecucion.estado === 'ERROR' && ejecucion.mensaje_error && (
          <p className="mt-2 text-sm font-semibold text-red-700 dark:text-red-300">{ejecucion.mensaje_error}</p>
        )}
      </div>

      <ul className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {ejecucion.periodos.map((p) => (
          <TarjetaPeriodo key={`${p.gestion}-${p.trimestre}`} periodo={p} />
        ))}
      </ul>

      {terminada && (
        <div className="space-y-4 rounded-2xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-white/[0.03]">
          <h3 className="text-sm font-bold text-gray-900 dark:text-white">Resumen de la ejecución</h3>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {(
              [
                ['Cuadran sin hallazgos', verdes, 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-100'],
                ['Requieren verificación', ambar, 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-100'],
                ['Con error', rojos, 'border-red-300 bg-red-50 text-red-900 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-100'],
                ['Cancelados', cancelados, 'border-gray-200 bg-gray-50 text-gray-800 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200'],
              ] as const
            ).map(([titulo, valor, clase]) => (
              <div key={titulo} className={`rounded-xl border p-3 ${clase}`}>
                <dt className="text-xs font-semibold">{titulo}</dt>
                <dd className="text-2xl font-bold tabular-nums">{valor}</dd>
              </div>
            ))}
          </dl>
          <div className="flex flex-wrap justify-end gap-3">
            {ambar > 0 ? (
              <>
                <button type="button" onClick={alVerResultado} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5">
                  Verificar más tarde
                </button>
                <button type="button" onClick={alVerificar} className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-bold text-white hover:bg-brand-700">
                  Revisar ahora ({ambar})
                </button>
              </>
            ) : (
              <button type="button" onClick={alVerResultado} className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-bold text-white hover:bg-brand-700">
                Ver resultado
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

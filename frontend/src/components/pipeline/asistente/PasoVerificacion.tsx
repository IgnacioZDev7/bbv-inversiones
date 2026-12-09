import type { PeriodoEjecucion } from '../../../services/apiServices';
import type { DetalleRevision } from '../../../types/revision';
import VerificacionReporte from '../../revision/VerificacionReporte';

export type ResultadoVerificacion = 'APROBADO' | 'RECHAZADO';

export interface PasoVerificacionProps {
  periodos: PeriodoEjecucion[];
  indice: number;
  alCambiarIndice: (indice: number) => void;
  resultados: Record<number, ResultadoVerificacion>;
  alResolver: (idReporte: number, resultado: ResultadoVerificacion) => void;
  alCambiarDetalle: (detalle: DetalleRevision) => void;
  alTerminar: () => void;
}

/** Paso 3: solo los periodos ámbar, uno por vez, con la verificación compartida con la cola de Revisión. */
export default function PasoVerificacion(p: PasoVerificacionProps) {
  const actual = p.periodos[p.indice];
  const resueltos = p.periodos.filter((x) => x.id_reporte && p.resultados[x.id_reporte]).length;
  if (!actual?.id_reporte) {
    return <p className="text-sm text-gray-700 dark:text-gray-300">No hay periodos para verificar.</p>;
  }

  const siguientePendiente = () => {
    const orden = [...p.periodos.keys()].map((i) => (p.indice + 1 + i) % p.periodos.length);
    return orden.find((i) => {
      const id = p.periodos[i].id_reporte;
      return id && !p.resultados[id];
    });
  };

  const navegacion = (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-gray-200 bg-white p-3 dark:border-gray-800 dark:bg-white/[0.03]">
      <button
        type="button"
        onClick={() => p.alCambiarIndice(p.indice - 1)}
        disabled={p.indice === 0}
        className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5"
      >
        ← Anterior
      </button>
      <span className="text-sm font-semibold text-gray-900 dark:text-white" aria-live="polite">
        Periodo {p.indice + 1} de {p.periodos.length}
      </span>
      <button
        type="button"
        onClick={() => p.alCambiarIndice(p.indice + 1)}
        disabled={p.indice >= p.periodos.length - 1}
        className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-semibold text-gray-800 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5"
      >
        Siguiente →
      </button>
      <ol className="flex flex-wrap gap-1.5" aria-label="Periodos por verificar">
        {p.periodos.map((x, i) => {
          const resultado = x.id_reporte ? p.resultados[x.id_reporte] : undefined;
          const clase =
            resultado === 'APROBADO'
              ? 'bg-emerald-100 text-emerald-900 dark:bg-emerald-500/20 dark:text-emerald-100'
              : resultado === 'RECHAZADO'
                ? 'bg-red-100 text-red-900 dark:bg-red-500/20 dark:text-red-100'
                : 'bg-amber-100 text-amber-900 dark:bg-amber-500/20 dark:text-amber-100';
          return (
            <li key={`${x.gestion}-${x.trimestre}`}>
              <button
                type="button"
                onClick={() => p.alCambiarIndice(i)}
                aria-current={i === p.indice ? 'true' : undefined}
                className={`rounded-md px-2 py-0.5 text-xs font-semibold ${clase} ${i === p.indice ? 'ring-2 ring-brand-600 dark:ring-brand-300' : ''}`}
                title={resultado ? (resultado === 'APROBADO' ? 'Aprobado' : 'Rechazado') : 'Pendiente'}
              >
                {x.gestion}-T{x.trimestre}
              </button>
            </li>
          );
        })}
      </ol>
      <span className="ml-auto text-xs text-gray-700 dark:text-gray-300">
        {resueltos} de {p.periodos.length} resueltos
      </span>
      <button
        type="button"
        onClick={p.alTerminar}
        className={`rounded-lg px-4 py-1.5 text-sm font-bold ${
          resueltos === p.periodos.length
            ? 'bg-brand-600 text-white hover:bg-brand-700'
            : 'border border-gray-300 text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5'
        }`}
        title={resueltos === p.periodos.length ? undefined : 'Los pendientes quedan guardados en la cola de Revisión'}
      >
        {resueltos === p.periodos.length ? 'Ver resultado' : 'Terminar más tarde'}
      </button>
    </div>
  );

  return (
    <VerificacionReporte
      key={actual.id_reporte}
      idReporte={actual.id_reporte}
      encabezado={navegacion}
      alCambiar={p.alCambiarDetalle}
      alResolver={(resultado) => {
        p.alResolver(actual.id_reporte as number, resultado);
        const siguiente = siguientePendiente();
        if (siguiente !== undefined && siguiente !== p.indice) p.alCambiarIndice(siguiente);
      }}
    />
  );
}

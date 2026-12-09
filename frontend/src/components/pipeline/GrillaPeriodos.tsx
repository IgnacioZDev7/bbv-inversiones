import { Link } from 'react-router';
import type { EstadoGrilla, PeriodoGrilla } from '../../services/apiServices';
import { formatoFecha } from '../../utils/formatoBolivia';

const clave = (p: { gestion: number; trimestre: number }) => `${p.gestion}-${p.trimestre}`;

/** Se pueden encolar los disponibles y los que fallaron antes (para reintentar). */
export const esSeleccionable = (p: PeriodoGrilla) => p.estado === 'disponible' || p.estado === 'error';

/** Falló porque la BBV nunca publicó el PDF (diagnóstico por HEAD): no es una falla del pipeline. */
const noPublicadoPorBbv = (p: PeriodoGrilla) => p.estado === 'error' && p.diagnostico_error === 'NO_PUBLICADO_BBV';

const NO_PUBLICADO_BBV = {
  etiqueta: 'No publicado por la BBV',
  clase: 'border-gray-300 bg-gray-50 text-gray-700 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-300',
};

const ESTILO: Record<EstadoGrilla, { etiqueta: string; clase: string }> = {
  procesado: {
    etiqueta: 'Ya procesado',
    clase: 'border-gray-200 bg-gray-100 text-gray-600 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-400',
  },
  disponible: {
    etiqueta: 'Disponible',
    clase: 'border-brand-200 bg-white text-gray-800 dark:border-brand-500/40 dark:bg-gray-900 dark:text-gray-100',
  },
  error: {
    etiqueta: 'Reintentar',
    clase: 'border-amber-400 bg-amber-50 text-amber-900 hover:bg-amber-100 dark:border-amber-500/60 dark:bg-amber-500/10 dark:text-amber-200 dark:hover:bg-amber-500/20',
  },
  no_publicado: {
    etiqueta: 'No publicado aún',
    clase: 'border-dashed border-gray-300 bg-transparent text-gray-500 dark:border-gray-600 dark:text-gray-400',
  },
  revision: {
    etiqueta: 'En revisión',
    clase: 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200',
  },
};

interface GrillaPeriodosProps {
  periodos: PeriodoGrilla[];
  seleccion: Set<string>;
  onAlternar: (periodo: PeriodoGrilla) => void;
  deshabilitado?: boolean;
}

function titulo(p: PeriodoGrilla, etiqueta: string) {
  if (p.estado === 'no_publicado') {
    return `No publicado aún: la BBV lo publicaría desde el ${formatoFecha(p.publicacion_estimada)}`;
  }
  if (noPublicadoPorBbv(p)) {
    return 'La BBV no publicó este PDF: no es una falla del pipeline. Se puede reintentar si lo publica más tarde.';
  }
  if (p.estado === 'error') return 'Falló antes: selecciónelo para reintentar.';
  return etiqueta;
}

/** Trimestres por año como chips: procesado (se omite), disponible, fallido (reintentar), no publicado y en revisión. */
export default function GrillaPeriodos({ periodos, seleccion, onAlternar, deshabilitado }: GrillaPeriodosProps) {
  const anios = [...new Set(periodos.map((p) => p.gestion))].sort((a, b) => b - a);
  return (
    <div className="space-y-2">
      {anios.map((anio) => (
        <div key={anio} className="flex flex-wrap items-center gap-2">
          <span className="w-12 text-sm font-semibold tabular-nums text-gray-700 dark:text-gray-300">{anio}</span>
          {periodos
            .filter((p) => p.gestion === anio)
            .map((p) => {
              const estilo = noPublicadoPorBbv(p) ? NO_PUBLICADO_BBV : ESTILO[p.estado];
              const elegido = seleccion.has(clave(p));
              if (p.estado === 'revision' && p.id_reporte) {
                return (
                  <Link
                    key={clave(p)}
                    to={`/reportes/${p.id_reporte}/revision`}
                    title="En revisión: abrir la verificación"
                    className={`min-w-[7.5rem] rounded-lg border px-3 py-1.5 text-left text-xs ${estilo.clase}`}
                  >
                    <span className="block font-semibold">T{p.trimestre}</span>
                    <span className="block whitespace-nowrap">{estilo.etiqueta}</span>
                  </Link>
                );
              }
              return (
                <button
                  key={clave(p)}
                  type="button"
                  title={titulo(p, estilo.etiqueta)}
                  aria-pressed={elegido}
                  disabled={deshabilitado || !esSeleccionable(p)}
                  onClick={() => onAlternar(p)}
                  className={`min-w-[7.5rem] rounded-lg border px-3 py-1.5 text-left text-xs transition-colors disabled:cursor-not-allowed ${
                    elegido
                      ? 'border-brand-600 bg-brand-600 text-white dark:border-brand-400 dark:bg-brand-500'
                      : estilo.clase
                  }`}
                >
                  <span className="block font-semibold">T{p.trimestre}</span>
                  <span className="block whitespace-nowrap">{elegido ? 'Seleccionado' : estilo.etiqueta}</span>
                </button>
              );
            })}
        </div>
      ))}
    </div>
  );
}

export { clave as clavePeriodo };

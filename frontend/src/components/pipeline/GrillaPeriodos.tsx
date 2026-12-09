import { Link } from 'react-router';
import type { EstadoGrilla, PeriodoGrilla } from '../../services/apiServices';
import { formatoFecha } from '../../utils/formatoBolivia';

const clave = (p: { gestion: number; trimestre: number }) => `${p.gestion}-${p.trimestre}`;

/** Se pueden encolar los disponibles y los que fallaron antes. */
export const esSeleccionable = (p: PeriodoGrilla) => p.estado === 'disponible' || p.estado === 'error';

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
    etiqueta: 'Falló antes',
    clase: 'border-red-200 bg-red-50 text-red-800 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-200',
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

/** Trimestres por año como chips: procesado (se omite), disponible, no publicado y en revisión. */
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
              const estilo = ESTILO[p.estado];
              const elegido = seleccion.has(clave(p));
              const titulo =
                p.estado === 'no_publicado'
                  ? `No publicado aún: la BBV lo publicaría desde el ${formatoFecha(p.publicacion_estimada)}`
                  : estilo.etiqueta;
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
                  title={titulo}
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

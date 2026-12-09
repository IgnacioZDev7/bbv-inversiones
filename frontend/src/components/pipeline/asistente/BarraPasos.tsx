import type { ReactNode } from 'react';

export interface PasoAsistente {
  titulo: string;
  icono: ReactNode;
}

/**
 * Barra de pasos del asistente: horizontal desde md, vertical en móvil. Los
 * completados llevan un check animado; el actual se resalta con el primario.
 */
export default function BarraPasos({ pasos, actual }: { pasos: PasoAsistente[]; actual: number }) {
  return (
    <nav aria-label="Pasos de la carga">
      <ol className="flex flex-col gap-3 md:flex-row md:items-center md:gap-0">
        {pasos.map((paso, indice) => {
          const completado = indice < actual;
          const enCurso = indice === actual;
          return (
            <li key={paso.titulo} className="flex items-center md:flex-1" aria-current={enCurso ? 'step' : undefined}>
              <div className="flex items-center gap-3">
                <span
                  className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full border-2 transition-colors motion-reduce:transition-none ${
                    completado
                      ? 'border-emerald-600 bg-emerald-600 text-white dark:border-emerald-500 dark:bg-emerald-500'
                      : enCurso
                        ? 'border-brand-600 bg-brand-600 text-white shadow-[0_0_0_4px_rgba(29,95,158,0.18)] dark:border-brand-400 dark:bg-brand-500'
                        : 'border-gray-300 bg-white text-gray-500 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-400'
                  }`}
                >
                  {completado ? (
                    <svg className="h-5 w-5" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                      <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" className="animar-trazo" />
                    </svg>
                  ) : (
                    <span className="h-5 w-5" aria-hidden="true">{paso.icono}</span>
                  )}
                </span>
                <span className="flex flex-col leading-tight">
                  <span className="text-[11px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-400">Paso {indice + 1}</span>
                  <span
                    className={`text-sm font-semibold ${
                      enCurso ? 'text-brand-700 dark:text-brand-200' : completado ? 'text-gray-900 dark:text-white' : 'text-gray-600 dark:text-gray-400'
                    }`}
                  >
                    {paso.titulo}
                    <span className="sr-only">{completado ? ' (completado)' : enCurso ? ' (actual)' : ''}</span>
                  </span>
                </span>
              </div>
              {indice < pasos.length - 1 && (
                <span
                  aria-hidden="true"
                  className={`mx-4 hidden h-0.5 flex-1 rounded-full md:block ${completado ? 'bg-emerald-500' : 'bg-gray-200 dark:bg-gray-700'}`}
                />
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

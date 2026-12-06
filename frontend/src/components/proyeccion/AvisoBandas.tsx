import { HORIZONTE_MAXIMO } from './etiquetas';

interface AvisoBandasProps {
  aviso: string;
}

/** Aviso permanente (no se puede cerrar) sobre el alcance de las bandas. */
export default function AvisoBandas({ aviso }: AvisoBandasProps) {
  return (
    <div
      role="note"
      className="flex gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200"
    >
      <svg className="mt-0.5 h-5 w-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden="true">
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m0 3.75h.008M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
      </svg>
      <div>
        <p className="font-semibold">Los escenarios bajo y alto son orientativos</p>
        <p className="mt-1 leading-6">{aviso}</p>
        <p className="mt-1 font-medium">Horizonte máximo de la proyección: {HORIZONTE_MAXIMO} trimestres.</p>
      </div>
    </div>
  );
}

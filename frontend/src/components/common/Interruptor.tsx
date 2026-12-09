interface InterruptorProps {
  activo: boolean;
  onCambiar: (valor: boolean) => void;
  etiqueta: string;
}

/**
 * Switch accesible (role="switch" + aria-checked). El thumb tiene `left` fijo:
 * sin él, el centrado del texto del <button> lo dejaba a mitad de la pista.
 */
export default function Interruptor({ activo, onCambiar, etiqueta }: InterruptorProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={activo}
      aria-label={etiqueta}
      onClick={() => onCambiar(!activo)}
      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500 ${
        activo
          ? 'border-brand-600 bg-brand-600 dark:border-brand-400 dark:bg-brand-500'
          : 'border-gray-400 bg-gray-200 dark:border-gray-500 dark:bg-gray-700'
      }`}
    >
      <span
        aria-hidden="true"
        className={`absolute left-0.5 h-[18px] w-[18px] rounded-full shadow transition-transform duration-200 motion-reduce:transition-none ${
          activo ? 'translate-x-5 bg-white' : 'translate-x-0 bg-white dark:bg-gray-300'
        }`}
      />
    </button>
  );
}

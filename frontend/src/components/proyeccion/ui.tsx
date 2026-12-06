import type { ReactNode } from 'react';

interface TarjetaProps {
  titulo: string;
  descripcion?: ReactNode;
  acciones?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Tarjeta({ titulo, descripcion, acciones, children, className = '' }: TarjetaProps) {
  return (
    <section
      className={`rounded-2xl border border-gray-200 bg-white p-4 shadow-sm sm:p-5 dark:border-gray-800 dark:bg-white/[0.03] ${className}`}
    >
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-sm font-bold uppercase tracking-wider text-gray-900 dark:text-white">{titulo}</h2>
          {descripcion && <div className="mt-1 text-xs text-gray-500 dark:text-gray-400">{descripcion}</div>}
        </div>
        {acciones}
      </div>
      {children}
    </section>
  );
}

export function Cargando({ texto = 'Cargando…', alto = 'h-64' }: { texto?: string; alto?: string }) {
  return (
    <div
      className={`flex ${alto} items-center justify-center gap-3 rounded-xl bg-gray-50 text-sm text-gray-500 dark:bg-white/[0.02] dark:text-gray-400`}
      role="status"
    >
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
      {texto}
    </div>
  );
}

export function MensajeInfo({ children, tono = 'neutro' }: { children: ReactNode; tono?: 'neutro' | 'error' }) {
  const clases =
    tono === 'error'
      ? 'border-red-200 bg-red-50 text-red-700 dark:border-red-800/50 dark:bg-red-900/10 dark:text-red-300'
      : 'border-gray-200 bg-gray-50 text-gray-600 dark:border-gray-700 dark:bg-white/[0.02] dark:text-gray-300';
  return <div className={`rounded-xl border p-4 text-sm ${clases}`}>{children}</div>;
}

import type { ReactNode } from 'react';
import { useTheme } from '../../context/ThemeContext';

/**
 * Colores de las gráficas de los paneles, validados (lightness, croma, CVD y
 * contraste) contra la superficie de cada tema. "principal" es la serie única
 * o la primera; "secundaria" la segunda. Se asignan siempre en ese orden.
 */
const COLORES = {
  light: { principal: '#1d5f9e', secundaria: '#c2620a', superficie: '#ffffff' },
  dark: { principal: '#5b93cc', secundaria: '#d17a2e', superficie: '#141c2b' },
} as const;

export function useColoresGrafico() {
  return COLORES[useTheme().theme === 'dark' ? 'dark' : 'light'];
}

export const EJE = { fontSize: 11, fill: 'currentColor' };

export function TarjetaGrafico({
  titulo,
  descripcion,
  alto = 'h-64',
  children,
}: {
  titulo: string;
  descripcion?: string;
  alto?: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
      <h2 className="text-sm font-semibold text-gray-900 dark:text-white">{titulo}</h2>
      {descripcion && <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">{descripcion}</p>}
      <div className={`mt-4 ${alto} text-gray-600 dark:text-gray-400`}>{children}</div>
    </section>
  );
}

export function SinDatos({ texto = 'Sin datos para mostrar.' }: { texto?: string }) {
  return <p className="flex h-full items-center justify-center text-sm text-gray-600 dark:text-gray-400">{texto}</p>;
}

export function CargandoPaneles({ cantidad = 2 }: { cantidad?: number }) {
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
      {Array.from({ length: cantidad }).map((_, i) => (
        <div key={i} className="h-80 animate-pulse rounded-2xl bg-gray-100 dark:bg-gray-800" />
      ))}
    </div>
  );
}

/** Texto de la leyenda en color de texto; el color de la serie queda solo en el marcador. */
export const textoLeyenda = (valor: string) => (
  <span className="text-gray-700 dark:text-gray-300">{valor}</span>
);

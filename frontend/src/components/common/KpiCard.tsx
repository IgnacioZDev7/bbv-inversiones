import type { ReactNode } from 'react';
import { Link } from 'react-router';
import SpotlightCard from './SpotlightCard';

export type TonoKpi = 'marca' | 'exito' | 'alerta' | 'error' | 'neutro';

const TONO: Record<TonoKpi, string> = {
  marca: 'bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300',
  exito: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
  alerta: 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300',
  error: 'bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300',
  neutro: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
};

interface KpiCardProps {
  titulo: string;
  valor: ReactNode;
  subtitulo?: ReactNode;
  icono?: ReactNode;
  tono?: TonoKpi;
  enlace?: string;
  cargando?: boolean;
}

/**
 * Tarjeta de indicador única para todos los paneles: ícono con color, valor,
 * subtítulo y el mismo efecto de hover. Con `enlace`, toda la tarjeta navega.
 */
export default function KpiCard({ titulo, valor, subtitulo, icono, tono = 'marca', enlace, cargando }: KpiCardProps) {
  const contenido = (
    <SpotlightCard className="h-full rounded-2xl border border-gray-200 bg-white p-5 transition-colors group-hover:border-brand-300 dark:border-gray-800 dark:bg-white/[0.03] dark:group-hover:border-brand-700">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-400">{titulo}</p>
        {icono && (
          <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl [&_svg]:size-5 ${TONO[tono]}`} aria-hidden="true">
            {icono}
          </span>
        )}
      </div>
      {cargando ? (
        <div className="mt-2 h-8 w-20 animate-pulse rounded-md bg-gray-100 dark:bg-gray-700" />
      ) : (
        <p className="mt-1 text-2xl font-bold tabular-nums text-gray-900 dark:text-white">{valor}</p>
      )}
      {subtitulo && !cargando && <p className="mt-1 text-xs text-gray-600 dark:text-gray-400">{subtitulo}</p>}
    </SpotlightCard>
  );

  return enlace ? (
    <Link to={enlace} className="group block h-full rounded-2xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-500">
      {contenido}
    </Link>
  ) : (
    <div className="h-full">{contenido}</div>
  );
}

import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useTheme } from '../../context/ThemeContext';
import { formatoBs, formatoBsCompacto } from '../../utils/formatoBolivia';
import { COLORES, ETIQUETAS_BANDA } from './etiquetas';

export interface PuntoGrafico {
  trimestre: string;
  real: number | null;
  central: number | null;
  /** [banda inferior, banda superior] o null fuera del tramo proyectado. */
  banda: [number, number] | null;
}

interface GraficoConBandasProps {
  datos: PuntoGrafico[];
  /** Nombre de la línea central (p. ej. "Proyección central" o "Predicho"). */
  nombreCentral: string;
  nombreReal?: string;
  alto?: number;
}

interface TooltipBandasProps {
  active?: boolean;
  payload?: ReadonlyArray<{ payload?: PuntoGrafico }>;
  label?: string | number;
  nombreCentral: string;
  nombreReal: string;
}

function TooltipBandas({ active, payload, label, nombreCentral, nombreReal }: TooltipBandasProps) {
  const punto = payload?.[0]?.payload;
  if (!active || !punto) return null;
  const filas: [string, number | null][] = [
    [nombreReal, punto.real],
    [nombreCentral, punto.central],
    [ETIQUETAS_BANDA.inferior, punto.banda?.[0] ?? null],
    [ETIQUETAS_BANDA.superior, punto.banda?.[1] ?? null],
  ];
  return (
    <div className="min-w-[220px] rounded-xl border border-gray-200/50 bg-white/95 p-3 shadow-lg backdrop-blur-sm dark:border-gray-700/50 dark:bg-gray-900/95">
      <p className="mb-2 text-xs font-semibold text-gray-600 dark:text-gray-400">{label}</p>
      <div className="space-y-1">
        {filas
          .filter(([, valor]) => valor !== null)
          .map(([nombre, valor]) => (
            <div key={nombre} className="flex items-center justify-between gap-4 text-xs">
              <span className="text-gray-600 dark:text-gray-300">{nombre}</span>
              <span className="font-semibold tabular-nums text-gray-900 dark:text-white">{formatoBs(valor)}</span>
            </div>
          ))}
      </div>
    </div>
  );
}

/**
 * Serie real (línea continua) + línea central punteada + banda sombreada
 * (inferior–superior). Un solo eje en Bs.
 */
export default function GraficoConBandas({
  datos,
  nombreCentral,
  nombreReal = 'Real',
  alto = 320,
}: GraficoConBandasProps) {
  const { theme } = useTheme();
  const colores = theme === 'dark' ? COLORES.oscuro : COLORES.claro;
  const ejes = { fontSize: 10, fill: '#94a3b8' };

  return (
    <div style={{ height: alto }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={datos} margin={{ top: 8, right: 12, left: 8, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(148, 163, 184, 0.15)" vertical={false} />
          <XAxis dataKey="trimestre" tick={ejes} axisLine={false} tickLine={false} />
          <YAxis
            tickFormatter={(v: number) => formatoBsCompacto(v)}
            tick={ejes}
            axisLine={false}
            tickLine={false}
            width={84}
            domain={['auto', 'auto']}
          />
          <Tooltip content={<TooltipBandas nombreCentral={nombreCentral} nombreReal={nombreReal} />} />
          <Legend wrapperStyle={{ fontSize: 11, paddingTop: 12, fontWeight: 600 }} />
          <Area
            dataKey="banda"
            name={`${ETIQUETAS_BANDA.inferior} – ${ETIQUETAS_BANDA.superior}`}
            stroke="none"
            fill={colores.proyeccion}
            fillOpacity={0.15}
            connectNulls={false}
            isAnimationActive={false}
            legendType="square"
          />
          <Line
            dataKey="real"
            name={nombreReal}
            stroke={colores.real}
            strokeWidth={2}
            dot={{ r: 3 }}
            connectNulls={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="central"
            name={nombreCentral}
            stroke={colores.proyeccion}
            strokeWidth={2}
            strokeDasharray="6 4"
            dot={{ r: 3 }}
            connectNulls={false}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

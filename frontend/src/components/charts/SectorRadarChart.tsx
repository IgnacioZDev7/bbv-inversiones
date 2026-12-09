import {
  PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip,
} from 'recharts';
import { useColoresGrafico } from '../paneles/comunes';

export interface RadarAxisDatum {
  axis: string;
  empresa: number;
  sector: number;
}

/**
 * Perfil de la empresa frente al promedio del sector. Cada eje es un puntaje
 * de 0 a 100 (no un porcentaje del ratio): mayor siempre es mejor.
 */
export default function SectorRadarChart({ data }: { data: RadarAxisDatum[] }) {
  const colores = useColoresGrafico();
  return (
    <div>
      <h4 className="mb-1 text-xs font-semibold text-gray-700 dark:text-gray-300">Perfil frente al sector</h4>
      <p className="mb-3 text-xs text-gray-600 dark:text-gray-400">
        Puntaje 0–100; mayor = mejor en todos los ejes. Endeudamiento está invertido: menos deuda, más puntaje.
      </p>
      <div className="h-64 text-gray-600 dark:text-gray-400">
        <ResponsiveContainer width="100%" height="100%">
          {/* outerRadius reducido para que las etiquetas no pisen el anillo 100 */}
          <RadarChart data={data} outerRadius="68%" margin={{ top: 12, right: 32, bottom: 12, left: 32 }}>
            <PolarGrid strokeOpacity={0.25} />
            <PolarAngleAxis dataKey="axis" tick={{ fontSize: 11, fill: 'currentColor' }} />
            <PolarRadiusAxis angle={90} domain={[0, 100]} tickCount={5} tick={{ fontSize: 9, fill: 'currentColor' }} axisLine={false} />
            <Tooltip
              formatter={(v, nombre) => [`${Number(v)} / 100`, nombre]}
              contentStyle={{ borderRadius: 8, fontSize: 12, backgroundColor: colores.superficie }}
            />
            <Radar name="Esta empresa" dataKey="empresa" stroke={colores.principal} fill={colores.principal} fillOpacity={0.25} />
            <Radar name="Promedio del sector" dataKey="sector" stroke={colores.secundaria} fill={colores.secundaria} fillOpacity={0.12} />
          </RadarChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-2 flex items-center gap-4 text-xs text-gray-600 dark:text-gray-400">
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: colores.principal }} /> Esta empresa
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: colores.secundaria }} /> Promedio del sector
        </span>
      </div>
    </div>
  );
}

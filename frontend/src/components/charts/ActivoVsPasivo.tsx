import { useMemo, useState } from 'react';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { FinancialPoint } from '../../utils/financialMetrics';
import { formatMoneyCompact } from '../../utils/financialMetrics';
import TimeRangeSelector, { filterByRange } from '../common/TimeRangeSelector';
import type { RangeKey } from '../common/TimeRangeSelector';
import EmptyState from '../common/EmptyState';
import { EJE, useColoresGrafico } from '../paneles/comunes';

interface ActivoVsPasivoProps {
  data: FinancialPoint[];
}

/**
 * Composición del activo: barras apiladas de pasivo y patrimonio. La altura
 * total de cada barra es el activo (activo = pasivo + patrimonio).
 */
export default function ActivoVsPasivo({ data }: ActivoVsPasivoProps) {
  const [range, setRange] = useState<RangeKey>('3y');
  const colores = useColoresGrafico();

  const chartData = useMemo(
    () =>
      filterByRange(data, range).map((d) => ({
        label: d.label,
        pasivo: d.pasivo,
        patrimonio: d.patrimonio,
        activo: d.activo,
      })),
    [data, range],
  );

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Composición del activo</h2>
          <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">
            Cómo se financia el activo: pasivo más patrimonio. La altura de cada barra es el activo total.
          </p>
        </div>
        <TimeRangeSelector value={range} onChange={setRange} />
      </div>

      {chartData.length === 0 ? (
        <EmptyState message="No hay datos suficientes para el período seleccionado." />
      ) : (
        <div className="h-[300px] text-gray-600 dark:text-gray-400">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} strokeOpacity={0.15} />
              <XAxis dataKey="label" tick={EJE} tickLine={false} axisLine={false} minTickGap={16} />
              <YAxis tickFormatter={formatMoneyCompact} tick={EJE} tickLine={false} axisLine={false} width={56} />
              <Tooltip
                formatter={(v, nombre) => [`Bs ${formatMoneyCompact(Number(v))}`, String(nombre)]}
                labelFormatter={(etiqueta, filas) => {
                  const activo = filas?.[0]?.payload?.activo as number | undefined;
                  return activo !== undefined ? `${etiqueta} · Activo Bs ${formatMoneyCompact(activo)}` : String(etiqueta);
                }}
                contentStyle={{ backgroundColor: colores.superficie, borderRadius: 8, fontSize: 12 }}
                cursor={{ fillOpacity: 0.06 }}
              />
              <Legend wrapperStyle={{ fontSize: 12 }} iconType="square" />
              <Bar dataKey="pasivo" name="Pasivo" stackId="activo" fill={colores.secundaria} stroke={colores.superficie} strokeWidth={1} />
              <Bar dataKey="patrimonio" name="Patrimonio" stackId="activo" fill={colores.principal} stroke={colores.superficie} strokeWidth={1} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}

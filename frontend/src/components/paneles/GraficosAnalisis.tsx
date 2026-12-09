import { Link } from 'react-router';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import CustomTooltip from '../charts/CustomTooltip';
import type { PanelAnalisis } from '../../types/paneles';
import { EJE, SinDatos, TarjetaGrafico, useColoresGrafico, textoLeyenda } from './comunes';

export default function GraficosAnalisis({ datos }: { datos: PanelAnalisis }) {
  const colores = useColoresGrafico();

  const cobertura = [...datos.cobertura_por_sector]
    .filter((c) => c.empresas > 0)
    .sort((a, b) => b.empresas - a.empresas || b.con_datos - a.con_datos);

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
      <div className="xl:col-span-2">
        <TarjetaGrafico
          titulo="Cobertura de datos por sector"
          descripcion="Empresas activas y cuántas tienen al menos un reporte procesado, de mayor a menor."
          alto="h-[30rem]"
        >
          {cobertura.length === 0 ? (
            <SinDatos />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={cobertura} layout="vertical" margin={{ top: 4, right: 24, left: 0, bottom: 0 }} barGap={2}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} strokeOpacity={0.25} />
                <XAxis type="number" allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
                <YAxis type="category" dataKey="sector" width={190} tick={EJE} tickLine={false} axisLine={false} interval={0} />
                <Tooltip cursor={{ fillOpacity: 0.06 }} content={<CustomTooltip />} />
                <Legend iconType="square" wrapperStyle={{ fontSize: 12 }} formatter={textoLeyenda} />
                <Bar dataKey="empresas" name="Empresas activas" fill={colores.principal} radius={[0, 4, 4, 0]} maxBarSize={14} />
                <Bar dataKey="con_datos" name="Con datos procesados" fill={colores.secundaria} radius={[0, 4, 4, 0]} maxBarSize={14} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </TarjetaGrafico>
      </div>

      <section className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
        <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Empresas más consultadas</h2>
        <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">Fichas abiertas en los últimos 90 días.</p>
        {datos.mas_consultadas.length === 0 ? (
          <p className="mt-6 text-sm text-gray-600 dark:text-gray-400">Todavía no hay consultas registradas.</p>
        ) : (
          <ol className="mt-4 space-y-2">
            {datos.mas_consultadas.map((e, i) => (
              <li key={e.id_empresa}>
                <Link
                  to={`/company/${e.id_empresa}`}
                  className="flex items-center gap-3 rounded-xl border border-gray-100 px-3 py-2 transition hover:border-brand-300 hover:bg-brand-50/40 dark:border-gray-800 dark:hover:border-brand-700 dark:hover:bg-white/5"
                >
                  <span className="w-5 text-right text-xs font-semibold tabular-nums text-gray-500 dark:text-gray-400">{i + 1}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-semibold text-gray-900 dark:text-white">{e.nombre}</span>
                    <span className="block text-xs text-gray-600 dark:text-gray-400">{e.codigo_bbv}</span>
                  </span>
                  <span className="text-xs tabular-nums text-gray-600 dark:text-gray-400">{e.consultas} consultas</span>
                </Link>
              </li>
            ))}
          </ol>
        )}
      </section>

      <div className="xl:col-span-3">
        <TarjetaGrafico titulo="Reportes procesados por trimestre" descripcion="Últimos 12 trimestres con datos." alto="h-56">
          {datos.procesados_por_trimestre.length === 0 ? (
            <SinDatos />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={datos.procesados_por_trimestre} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} strokeOpacity={0.25} />
                <XAxis dataKey="periodo" tick={EJE} tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
                <Tooltip cursor={{ fillOpacity: 0.06 }} content={<CustomTooltip />} />
                <Bar dataKey="cantidad" name="Reportes procesados" fill={colores.principal} radius={[4, 4, 0, 0]} maxBarSize={32} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </TarjetaGrafico>
      </div>
    </div>
  );
}

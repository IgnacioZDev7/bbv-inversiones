import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import CustomTooltip from '../charts/CustomTooltip';
import type { PanelAuditoria } from '../../types/paneles';
import { ETIQUETA_HALLAZGO } from '../../types/revision';
import { EJE, SinDatos, TarjetaGrafico, useColoresGrafico } from './comunes';

const fechaCorta = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('es-BO', { day: '2-digit', month: 'short' });

export default function GraficosAuditoria({ datos }: { datos: PanelAuditoria }) {
  const colores = useColoresGrafico();
  const porTipo = datos.hallazgos_por_tipo.map((h) => ({ ...h, etiqueta: ETIQUETA_HALLAZGO[h.tipo] ?? h.tipo }));

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
      <TarjetaGrafico titulo="Errores y hallazgos por trimestre" descripcion="Últimos 12 trimestres con datos.">
        {datos.hallazgos_por_trimestre.length === 0 ? (
          <SinDatos />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={datos.hallazgos_por_trimestre} margin={{ top: 4, right: 12, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} strokeOpacity={0.25} />
              <XAxis dataKey="periodo" tick={EJE} tickLine={false} axisLine={false} />
              <YAxis allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
              <Tooltip content={<CustomTooltip />} />
              <Legend iconType="plainline" wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="hallazgos" name="Hallazgos" stroke={colores.principal} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, fill: colores.superficie }} activeDot={{ r: 5 }} />
              <Line type="monotone" dataKey="errores" name="Reportes con error" stroke={colores.secundaria} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, fill: colores.superficie }} activeDot={{ r: 5 }} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </TarjetaGrafico>

      <TarjetaGrafico titulo="Hallazgos por tipo" descripcion="Validación contable de toda la base.">
        {porTipo.length === 0 ? (
          <SinDatos texto="Sin hallazgos." />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={porTipo} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} strokeOpacity={0.25} />
              <XAxis type="number" allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="etiqueta" width={170} tick={EJE} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fillOpacity: 0.06 }} content={<CustomTooltip />} />
              <Bar dataKey="cantidad" name="Hallazgos" fill={colores.principal} radius={[0, 4, 4, 0]} barSize={16} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </TarjetaGrafico>

      <TarjetaGrafico titulo="Actividad de la bitácora por día" descripcion="Eventos registrados en los últimos 30 días.">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={datos.actividad_por_dia} margin={{ top: 4, right: 12, left: -12, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} strokeOpacity={0.25} />
            <XAxis dataKey="fecha" tickFormatter={fechaCorta} tick={EJE} tickLine={false} axisLine={false} minTickGap={24} />
            <YAxis allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
            <Tooltip content={<CustomTooltip labelFormatter={fechaCorta} />} />
            <Area type="monotone" dataKey="eventos" name="Eventos" stroke={colores.principal} strokeWidth={2} fill={colores.principal} fillOpacity={0.15} />
          </AreaChart>
        </ResponsiveContainer>
      </TarjetaGrafico>

      <TarjetaGrafico titulo="Actividad por usuario" descripcion="Usuarios con más eventos en los últimos 30 días.">
        {datos.actividad_por_usuario.length === 0 ? (
          <SinDatos texto="Sin actividad en los últimos 30 días." />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={datos.actividad_por_usuario} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} strokeOpacity={0.25} />
              <XAxis type="number" allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="usuario" width={120} tick={EJE} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fillOpacity: 0.06 }} content={<CustomTooltip />} />
              <Bar dataKey="eventos" name="Eventos" fill={colores.principal} radius={[0, 4, 4, 0]} barSize={16} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </TarjetaGrafico>
    </div>
  );
}

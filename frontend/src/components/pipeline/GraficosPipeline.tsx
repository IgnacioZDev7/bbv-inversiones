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
import type { ResumenPipeline } from '../../services/apiServices';
import CustomTooltip from '../charts/CustomTooltip';
import { textoLeyenda } from '../paneles/comunes';
import { useTheme } from '../../context/ThemeContext';

// Resultado de una ejecución = estado: se usan los colores de estado
// (bueno, advertencia, crítico), siempre con leyenda y etiqueta.
const COLOR_RESULTADO = {
  exitosas: '#0aac23',
  en_revision: '#fbb315',
  fallidas: '#dc3c3d',
  no_publicado: '#667085',
} as const;
const COLOR_ETAPA = '#1d5f9e';
const EJE = { fontSize: 11, fill: 'currentColor' };

function Tarjeta({ titulo, descripcion, children }: { titulo: string; descripcion: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
      <h2 className="text-sm font-semibold text-gray-900 dark:text-white">{titulo}</h2>
      <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">{descripcion}</p>
      <div className="mt-4 h-64 text-gray-600 dark:text-gray-400">{children}</div>
    </section>
  );
}

function SinDatos({ texto }: { texto: string }) {
  return <p className="flex h-full items-center justify-center text-sm text-gray-600 dark:text-gray-400">{texto}</p>;
}

export default function GraficosPipeline({ datos }: { datos: ResumenPipeline }) {
  // Separador de 2 px entre segmentos apilados, del color de la superficie.
  const superficie = useTheme().theme === 'dark' ? '#141c2b' : '#ffffff';
  return (
    <div className="grid grid-cols-1 gap-6 2xl:grid-cols-2">
      <Tarjeta titulo="Ejecuciones por gestión" descripcion="Resultado de cada carga, según la gestión del reporte. «No publicado aún» son periodos que la BBV todavía no había publicado: no son fallas del pipeline.">
        {datos.por_gestion.length === 0 ? (
          <SinDatos texto="Todavía no hay ejecuciones registradas." />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={datos.por_gestion} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} strokeOpacity={0.25} />
              <XAxis dataKey="gestion" tick={EJE} tickLine={false} axisLine={false} />
              <YAxis allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fillOpacity: 0.06 }} content={<CustomTooltip labelFormatter={(g) => `Gestión ${g}`} />} />
              <Legend iconType="square" wrapperStyle={{ fontSize: 12 }} formatter={textoLeyenda} />
              <Bar dataKey="exitosas" name="Exitosas" stackId="r" fill={COLOR_RESULTADO.exitosas} stroke={superficie} strokeWidth={2} />
              <Bar dataKey="en_revision" name="En revisión" stackId="r" fill={COLOR_RESULTADO.en_revision} stroke={superficie} strokeWidth={2} />
              <Bar dataKey="fallidas" name="Fallidas" stackId="r" fill={COLOR_RESULTADO.fallidas} stroke={superficie} strokeWidth={2} />
              <Bar dataKey="no_publicado" name="No publicado aún" stackId="r" fill={COLOR_RESULTADO.no_publicado} stroke={superficie} strokeWidth={2} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </Tarjeta>

      <Tarjeta titulo="Errores por etapa" descripcion="Etapa del pipeline en la que falló cada carga.">
        {datos.errores_por_etapa.length === 0 ? (
          <SinDatos texto="Sin errores registrados." />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={datos.errores_por_etapa} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" horizontal={false} strokeOpacity={0.25} />
              <XAxis type="number" allowDecimals={false} tick={EJE} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="etapa" width={90} tick={EJE} tickLine={false} axisLine={false} />
              <Tooltip cursor={{ fillOpacity: 0.06 }} content={<CustomTooltip />} />
              <Bar dataKey="cantidad" name="Errores" fill={COLOR_ETAPA} radius={[0, 4, 4, 0]} barSize={18} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </Tarjeta>
    </div>
  );
}

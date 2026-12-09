import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { FinancialPoint } from '../../utils/financialMetrics';
import { formatMoneyCompact, formatPercent, formatRatio } from '../../utils/financialMetrics';
import { EJE, useColoresGrafico } from '../paneles/comunes';

type Estado = 'bueno' | 'atencion' | 'critico';

/** Colores de estado validados; el texto usa tonos con contraste AA. */
const ESTADO: Record<Estado, { color: string; etiqueta: string; texto: string; fondo: string }> = {
  bueno: { color: '#0aac23', etiqueta: 'Saludable', texto: 'text-emerald-800 dark:text-emerald-300', fondo: 'bg-emerald-50 dark:bg-emerald-500/15' },
  atencion: { color: '#fbb315', etiqueta: 'En observación', texto: 'text-amber-800 dark:text-amber-300', fondo: 'bg-amber-50 dark:bg-amber-500/15' },
  critico: { color: '#dc3c3d', etiqueta: 'Crítico', texto: 'text-red-800 dark:text-red-300', fondo: 'bg-red-50 dark:bg-red-500/15' },
};

interface Ratio {
  clave: 'liquidez' | 'endeudamiento' | 'capitalTrabajo';
  titulo: string;
  formato: (v: number) => string;
  /** Tramos de [desde, hasta) con su estado; null = sin límite. */
  tramos: [number | null, number | null, Estado][];
  umbrales: string;
}

const RATIOS: Ratio[] = [
  {
    clave: 'liquidez',
    titulo: 'Liquidez corriente',
    formato: (v) => formatRatio(v),
    tramos: [[1.2, null, 'bueno'], [1, 1.2, 'atencion'], [null, 1, 'critico']],
    umbrales: 'Saludable ≥ 1,2 · Observación 1,0–1,2 · Crítico < 1,0',
  },
  {
    clave: 'endeudamiento',
    titulo: 'Endeudamiento',
    formato: (v) => formatPercent(v),
    tramos: [[null, 0.6, 'bueno'], [0.6, 0.8, 'atencion'], [0.8, null, 'critico']],
    umbrales: 'Saludable ≤ 60 % · Observación 60–80 % · Crítico > 80 %',
  },
  {
    clave: 'capitalTrabajo',
    titulo: 'Capital de trabajo',
    formato: (v) => `Bs ${formatMoneyCompact(v)}`,
    tramos: [[0, null, 'bueno'], [null, 0, 'critico']],
    umbrales: 'Saludable > 0 · Crítico ≤ 0 (activo corriente menor que el pasivo corriente)',
  },
];

function estadoDe(ratio: Ratio, valor: number): Estado {
  const tramo = ratio.tramos.find(([desde, hasta]) => (desde === null || valor >= desde) && (hasta === null || valor < hasta));
  return tramo?.[2] ?? 'atencion';
}

function TarjetaRatio({ ratio, datos }: { ratio: Ratio; datos: FinancialPoint[] }) {
  const colores = useColoresGrafico();
  const serie = datos.map((d) => ({ label: d.label, valor: d[ratio.clave] }));
  const actual = serie[serie.length - 1]?.valor ?? 0;
  const estado = ESTADO[estadoDe(ratio, actual)];
  const valores = serie.map((s) => s.valor);
  const limites = ratio.tramos.flatMap(([a, b]) => [a, b]).filter((v): v is number => v !== null);
  const minimo = Math.min(...valores, ...limites);
  const maximo = Math.max(...valores, ...limites);
  const margen = (maximo - minimo) * 0.1 || 1;
  const dominio: [number, number] = [minimo - margen, maximo + margen];

  return (
    <article className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white">{ratio.titulo}</h3>
          <p className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">{ratio.formato(actual)}</p>
        </div>
        <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${estado.fondo} ${estado.texto}`}>
          <span className="size-2 rounded-full" style={{ backgroundColor: estado.color }} aria-hidden="true" />
          {estado.etiqueta}
        </span>
      </div>
      <div className="mt-3 h-36 text-gray-600 dark:text-gray-400">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={serie} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
            {ratio.tramos.map(([desde, hasta, e]) => (
              <ReferenceArea
                key={e}
                y1={desde ?? dominio[0]}
                y2={hasta ?? dominio[1]}
                fill={ESTADO[e].color}
                fillOpacity={0.1}
                stroke="none"
                ifOverflow="hidden"
              />
            ))}
            <CartesianGrid vertical={false} strokeOpacity={0.15} />
            <XAxis dataKey="label" tick={EJE} tickLine={false} axisLine={false} minTickGap={24} />
            <YAxis domain={dominio} tick={EJE} tickLine={false} axisLine={false} width={56} tickFormatter={ratio.formato} />
            <Tooltip
              formatter={(v) => [ratio.formato(Number(v)), ratio.titulo]}
              contentStyle={{ backgroundColor: colores.superficie, borderRadius: 8, fontSize: 12 }}
            />
            <Line type="linear" dataKey="valor" stroke={colores.principal} strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 text-xs text-gray-600 dark:text-gray-400">{ratio.umbrales}</p>
    </article>
  );
}

/** Un mini-gráfico por ratio, con bandas de umbral (verde, ámbar, rojo) y el estado actual. */
export default function SemaforoRatios({ data }: { data: FinancialPoint[] }) {
  if (data.length === 0) return null;
  return (
    <section aria-labelledby="titulo-semaforo">
      <h2 id="titulo-semaforo" className="mb-3 text-sm font-semibold text-gray-900 dark:text-white">
        Semáforo de ratios
      </h2>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {RATIOS.map((ratio) => <TarjetaRatio key={ratio.clave} ratio={ratio} datos={data} />)}
      </div>
    </section>
  );
}

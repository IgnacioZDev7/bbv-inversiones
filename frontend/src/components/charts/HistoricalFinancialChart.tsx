import { useMemo, useState, useRef, useEffect, memo, useCallback } from 'react';
import {
  Line,
  ReferenceLine,
  ComposedChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Brush,
} from 'recharts';
import type { ReporteFinanciero } from '../../types/api';
import { formatMoneyCompact } from '../../utils/financialMetrics';
import { formatoNumero } from '../../utils/formatoBolivia';
import TimeRangeSelector, { filterByRange } from '../common/TimeRangeSelector';
import type { RangeKey } from '../common/TimeRangeSelector';
import { useTheme } from '../../context/ThemeContext';
import type { HallazgoEmpresa } from '../../services/apiServices';
import { ETIQUETA_HALLAZGO } from '../../types/revision';
import ModalHallazgos from '../financials/ModalHallazgos';

interface HistoricalFinancialChartProps {
  reports: ReporteFinanciero[];
  companyName?: string;
  /** Hallazgos de la validación contable de la empresa (backend). */
  hallazgos?: HallazgoEmpresa[];
  /** Destino del contador de hallazgos; sin enlace si el rol no tiene acceso. */
  /** Si el usuario puede abrir la revisión de cada reporte desde el detalle. */
  puedeRevisar?: boolean;
}

// Hallazgos que se marcan sobre la serie histórica.
const TIPOS_MARCADOS = new Set(['VARIACION_ATIPICA', 'TOTAL_FALTANTE', 'ACTIVO_NEGATIVO', 'HUECO_SERIE']);
const COLOR_HALLAZGO = '#d97706';

const clavePeriodo = (gestion: number, trimestre: number | null) => `${gestion}-${trimestre ?? 0}`;

interface InternalPoint {
  label: string;
  gestion: number;
  trimestre: number | null;
  total_activo: number | null;
  total_pasivo: number | null;
  total_patrimonio: number | null;
  activo_corriente: number | null;
  pasivo_corriente: number | null;
  liquidez_corriente: number | null;
  endeudamiento: number | null;
  /** Trimestre sin reporte procesado: se dibuja como corte de la línea. */
  hueco?: boolean;
  hallazgos?: HallazgoEmpresa[];
}

const etiquetaPunto = (gestion: number, trimestre: number | null) =>
  trimestre ? `${gestion} T${trimestre}` : `${gestion}`;

function puntoVacio(gestion: number, trimestre: number): InternalPoint {
  return {
    label: etiquetaPunto(gestion, trimestre), gestion, trimestre, hueco: true,
    total_activo: null, total_pasivo: null, total_patrimonio: null, activo_corriente: null,
    pasivo_corriente: null, liquidez_corriente: null, endeudamiento: null,
  };
}

/** Inserta un punto vacío por cada trimestre faltante entre dos trimestrales, para no interpolar. */
function marcarHuecos(points: InternalPoint[]): InternalPoint[] {
  const resultado: InternalPoint[] = [];
  for (const punto of points) {
    const anterior = resultado[resultado.length - 1];
    if (anterior?.trimestre && punto.trimestre) {
      let [g, t] = anterior.trimestre < 4 ? [anterior.gestion, anterior.trimestre + 1] : [anterior.gestion + 1, 1];
      while (g < punto.gestion || (g === punto.gestion && t < punto.trimestre)) {
        resultado.push(puntoVacio(g, t));
        [g, t] = t < 4 ? [g, t + 1] : [g + 1, 1];
      }
    }
    resultado.push(punto);
  }
  return resultado;
}

interface SeriesMeta {
  key: keyof InternalPoint;
  label: string;
  color: string;
  group: 'balance' | 'indicators';
}

const ALL_SERIES: SeriesMeta[] = [
  { key: 'total_activo', label: 'Activo Total', color: '#2563eb', group: 'balance' },
  { key: 'total_pasivo', label: 'Pasivo Total', color: '#dc2626', group: 'balance' },
  { key: 'total_patrimonio', label: 'Patrimonio Neto', color: '#10b981', group: 'balance' },
  { key: 'activo_corriente', label: 'Activo Corriente', color: '#06b6d4', group: 'balance' },
  { key: 'pasivo_corriente', label: 'Pasivo Corriente', color: '#f97316', group: 'balance' },
  { key: 'liquidez_corriente', label: 'Liquidez', color: '#f59e0b', group: 'indicators' },
  { key: 'endeudamiento', label: 'Endeudamiento', color: '#e11d48', group: 'indicators' },
];

function buildPoints(reports: ReporteFinanciero[]): InternalPoint[] {
  const processed = reports.filter(
    (r) => r.estado_procesamiento === 'PROCESADO' && r.datos_extraidos_json,
  );
  const sorted = [...processed].sort(
    (a, b) => a.gestion - b.gestion || (a.trimestre ?? 0) - (b.trimestre ?? 0),
  );
  return marcarHuecos(sorted.map((r) => {
    const d = r.datos_extraidos_json!;
    const activo = Number(d.total_activo ?? 0);
    const pasivo = Number(d.total_pasivo ?? 0);
    const ac = Number(d.total_activo_corriente ?? 0);
    const pc = Number(d.total_pasivo_corriente ?? 0);
    return {
      label: etiquetaPunto(r.gestion, r.trimestre),
      gestion: r.gestion,
      trimestre: r.trimestre,
      total_activo: activo || null,
      total_pasivo: pasivo || null,
      total_patrimonio: Number(d.total_patrimonio ?? 0) || null,
      activo_corriente: ac || null,
      pasivo_corriente: pc || null,
      liquidez_corriente: pc > 0 ? ac / pc : null,
      endeudamiento: activo > 0 ? pasivo / activo : null,
    };
  }));
}

function findAvailableSeries(points: InternalPoint[]): SeriesMeta[] {
  return ALL_SERIES.filter((s) => points.some((p) => p[s.key] !== null && p[s.key] !== undefined));
}

const DEFAULT_VISIBLE = new Set([
  'total_activo',
  'total_pasivo',
  'total_patrimonio',
]);

function formatChartValue(value: number): string {
  if (Math.abs(value) >= 1_000_000) return formatMoneyCompact(value);
  return formatoNumero(value, Math.abs(value) >= 1 ? 2 : 3);
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: Array<{
    name?: string;
    value?: number;
    color?: string;
    dataKey?: string;
  }>;
  label?: string;
}

function ChartTooltipBody({ active, payload, label }: ChartTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  const punto = (payload[0] as { payload?: InternalPoint }).payload;
  return (
    <div className="min-w-[200px] rounded-xl border border-gray-200/50 bg-white/95 p-3 shadow-lg backdrop-blur-sm dark:border-gray-700/50 dark:bg-gray-900/95">
      <p className="mb-2 text-xs font-semibold text-gray-600 dark:text-gray-400">{label}</p>
      <div className="space-y-1.5">
        {payload.map((entry, idx) => (
          <div key={idx} className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: entry.color }} />
              <span className="text-xs text-gray-700 dark:text-gray-300">{entry.name}</span>
            </div>
            <span className="text-xs font-semibold text-gray-900 dark:text-white tabular-nums">
              {entry.value !== undefined && entry.value !== null ? formatChartValue(entry.value) : '—'}
            </span>
          </div>
        ))}
      </div>
      {punto?.hueco && (
        <p className="mt-2 text-xs italic text-gray-500 dark:text-gray-400">Sin reporte procesado en este trimestre.</p>
      )}
      {punto?.hallazgos && punto.hallazgos.length > 0 && (
        <div className="mt-2 max-w-[320px] space-y-1 border-t border-gray-200 pt-2 dark:border-gray-700">
          {punto.hallazgos.map((h, i) => (
            <div key={i} className="text-xs">
              <p className="font-semibold text-amber-700 dark:text-amber-400">{ETIQUETA_HALLAZGO[h.tipo] ?? h.tipo}</p>
              <p className="text-gray-600 dark:text-gray-400">{h.detalle}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** Etiqueta del eje X con un ícono de alerta en los periodos con hallazgos. */
function TickConHallazgo({
  x, y, payload, marcados,
}: { x?: number; y?: number; payload?: { value: string }; marcados: Set<string> }) {
  const valor = payload?.value ?? '';
  return (
    <g transform={`translate(${x ?? 0},${y ?? 0})`}>
      <text dy={12} textAnchor="middle" fontSize={10} fill="#94a3b8">{valor}</text>
      {marcados.has(valor) && (
        <path d="M0 18 L6 28 L-6 28 Z" fill={COLOR_HALLAZGO}>
          <title>Periodo con hallazgos</title>
        </path>
      )}
    </g>
  );
}

interface CrosshairProps {
  points?: Array<{ x: number; y: number }>;
  width?: number;
  height?: number;
}

function CrosshairCursor({ points, width, height }: CrosshairProps) {
  if (!points || points.length === 0 || !width || !height) return null;
  const { x, y } = points[0];
  return (
    <g>
      <line x1={x} y1={0} x2={x} y2={height} stroke="rgba(148,163,184,0.5)" strokeWidth={1} strokeDasharray="4 4" />
      <line x1={0} y1={y} x2={width} y2={y} stroke="rgba(148,163,184,0.5)" strokeWidth={1} strokeDasharray="4 4" />
    </g>
  );
}

function HistoricalFinancialChart({ reports, companyName, hallazgos = [], puedeRevisar }: HistoricalFinancialChartProps) {
  const [modalHallazgos, setModalHallazgos] = useState(false);
  const { theme } = useTheme();
  const isDark = theme === 'dark';
  const brushColors = isDark
    ? { track: '#1e293b', accent: '#60a5fa' }
    : { track: '#f1f5f9', accent: '#2F80C4' };

  const [range, setRange] = useState<RangeKey>('all');
  const [visible, setVisible] = useState<Set<string>>(DEFAULT_VISIBLE);
  const [zoomRange, setZoomRange] = useState<[number, number] | null>(null);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);

  const toggleSeries = useCallback((key: string) => {
    setVisible((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }, []);

  const hallazgosMarcados = useMemo(() => hallazgos.filter((h) => TIPOS_MARCADOS.has(h.tipo)), [hallazgos]);

  const allPoints = useMemo(() => {
    const porPeriodo = new Map<string, HallazgoEmpresa[]>();
    for (const h of hallazgosMarcados) {
      const clave = clavePeriodo(h.gestion, h.trimestre);
      porPeriodo.set(clave, [...(porPeriodo.get(clave) ?? []), h]);
    }
    return buildPoints(reports).map((p) => {
      const delPeriodo = porPeriodo.get(clavePeriodo(p.gestion, p.trimestre));
      return delPeriodo ? { ...p, hallazgos: delPeriodo } : p;
    });
  }, [reports, hallazgosMarcados]);

  const filteredPoints = useMemo(
    () => filterByRange(allPoints, range),
    [allPoints, range],
  );

  const availableSeries = useMemo(() => findAvailableSeries(allPoints), [allPoints]);

  const chartData = useMemo(() => filteredPoints, [filteredPoints]);
  const etiquetasConHallazgos = useMemo(
    () => new Set(chartData.filter((p) => p.hallazgos?.length).map((p) => p.label)),
    [chartData],
  );

  // Reinicia la ventana de zoom cada vez que cambia el rango/los datos filtrados.
  useEffect(() => {
    setZoomRange(chartData.length > 0 ? [0, chartData.length - 1] : null);
  }, [chartData]);

  const hasData = chartData.length > 0;
  const hasVisibleSeries = availableSeries.some((s) => visible.has(s.key));

  // Refs con el valor más reciente: evitan que el listener de wheel (que se
  // adjunta una sola vez) quede con datos "viejos" por los closures de React.
  const zoomRangeRef = useRef(zoomRange);
  const hoverIndexRef = useRef(hoverIndex);
  const dataLengthRef = useRef(chartData.length);
  zoomRangeRef.current = zoomRange;
  hoverIndexRef.current = hoverIndex;
  dataLengthRef.current = chartData.length;

  // Zoom con scroll-wheel: la rueda del mouse achica/agranda la ventana visible,
  // anclada en el punto que esté bajo el crosshair (o el centro si no hay hover).
  // El listener se adjunta una sola vez (no se recrea en cada movimiento del mouse)
  // y lee los valores actuales desde los refs en cada evento.
  useEffect(() => {
    const el = wrapperRef.current;
    if (!el) return;

    const handleWheel = (e: WheelEvent) => {
      const currentZoom = zoomRangeRef.current;
      const length = dataLengthRef.current;
      if (!currentZoom || length < 2) return;
      e.preventDefault();

      const [start, end] = currentZoom;
      const span = end - start;
      const minSpan = Math.min(2, length - 1);
      const maxSpan = length - 1;
      const zoomFactor = e.deltaY > 0 ? 1.15 : 0.87;
      let newSpan = Math.round(span * zoomFactor);
      newSpan = Math.max(minSpan, Math.min(maxSpan, newSpan));
      if (newSpan === span) return;

      const anchor = hoverIndexRef.current ?? Math.round((start + end) / 2);
      const ratio = span === 0 ? 0.5 : (anchor - start) / span;
      let newStart = Math.round(anchor - newSpan * ratio);
      let newEnd = newStart + newSpan;

      if (newStart < 0) {
        newStart = 0;
        newEnd = newSpan;
      }
      if (newEnd > maxSpan) {
        newEnd = maxSpan;
        newStart = newEnd - newSpan;
      }

      setZoomRange([newStart, newEnd]);
    };

    el.addEventListener('wheel', handleWheel, { passive: false });
    return () => el.removeEventListener('wheel', handleWheel);
  }, [hasData, hasVisibleSeries]);

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-white/[0.03]">
      {/* Header */}
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between sm:flex-wrap">
        <div>
          <h3 className="text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wider">
            Evolución histórica
          </h3>
          {companyName && (
            <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400 font-medium">
              {companyName}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <TimeRangeSelector value={range} onChange={setRange} />
        </div>
      </div>

      {/* Chip selector */}
      {availableSeries.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-1.5">
          {availableSeries.map((s) => {
            const active = visible.has(s.key);
            return (
              <button
                key={s.key}
                onClick={() => toggleSeries(s.key)}
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider transition-all ${
                  active
                    ? 'text-white shadow-sm'
                    : 'border border-gray-200 bg-gray-50 text-gray-400 hover:border-gray-300 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-500'
                }`}
                style={active ? { backgroundColor: s.color } : undefined}
              >
                {active && (
                  <svg className="h-2.5 w-2.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={3}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                  </svg>
                )}
                {s.label}
              </button>
            );
          })}
        </div>
      )}

      {/* Chart */}
      {hasData && hasVisibleSeries ? (
        <div ref={wrapperRef} className="h-[380px]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={chartData}
              margin={{ top: 8, right: 8, left: -18, bottom: 0 }}
              onMouseMove={(state) => {
                const idx = state?.activeTooltipIndex;
                setHoverIndex(typeof idx === 'number' ? idx : null);
              }}
              onMouseLeave={() => setHoverIndex(null)}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.15)" vertical={false} />
              <XAxis
                dataKey="label"
                tick={<TickConHallazgo marcados={etiquetasConHallazgos} />}
                height={36}
                axisLine={false}
                tickLine={false}
              />
              {[...etiquetasConHallazgos].map((etiqueta) => (
                <ReferenceLine
                  key={etiqueta}
                  x={etiqueta}
                  yAxisId="left"
                  stroke={COLOR_HALLAZGO}
                  strokeDasharray="2 4"
                  strokeOpacity={0.7}
                />
              ))}
              <YAxis
                yAxisId="left"
                tickFormatter={formatMoneyCompact}
                tick={{ fontSize: 10, fill: '#94a3b8' }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fontSize: 10, fill: '#94a3b8' }}
                axisLine={false}
                tickLine={false}
                domain={[0, 'auto']}
              />
              <Tooltip content={<ChartTooltipBody />} cursor={<CrosshairCursor />} />
              {zoomRange && (
                <Brush
                  dataKey="label"
                  height={24}
                  stroke={brushColors.accent}
                  fill={brushColors.track}
                  travellerWidth={8}
                  startIndex={zoomRange[0]}
                  endIndex={zoomRange[1]}
                  onChange={(r) => {
                    if (r.startIndex != null && r.endIndex != null) {
                      setZoomRange([r.startIndex, r.endIndex]);
                    }
                  }}
                />
              )}
              {availableSeries
                .filter((s) => visible.has(s.key))
                .map((s) => {
                  const isRatio = s.group === 'indicators';
                  const yAxisId = isRatio ? 'right' : 'left';

                  return (
                    <Line
                      key={s.key}
                      type="linear"
                      dataKey={s.key}
                      name={s.label}
                      stroke={s.color}
                      strokeWidth={2}
                      dot={false}
                      activeDot={{ r: 3, strokeWidth: 1, stroke: '#fff', fill: s.color }}
                      yAxisId={yAxisId}
                      connectNulls={false}
                    />
                  );
                })}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="flex h-[200px] items-center justify-center rounded-xl border border-dashed border-gray-200 text-sm text-gray-400 dark:border-gray-700">
          {!hasData
            ? 'No hay datos financieros disponibles para este período.'
            : 'Seleccione al menos una serie para visualizar.'}
        </div>
      )}

      {hallazgosMarcados.length > 0 && (
        <p className="mt-3 flex items-center gap-2 text-xs text-gray-700 dark:text-gray-300">
          <svg className="h-3 w-3" viewBox="-6 18 12 10" aria-hidden="true">
            <path d="M0 18 L6 28 L-6 28 Z" fill={COLOR_HALLAZGO} />
          </svg>
          <button
            type="button"
            onClick={() => setModalHallazgos(true)}
            className="font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300"
          >
            {hallazgosMarcados.length} hallazgo{hallazgosMarcados.length !== 1 ? 's' : ''} en la serie
          </button>
          <span className="text-gray-500 dark:text-gray-400">· pase el cursor sobre el periodo marcado para ver el detalle</span>
        </p>
      )}

      {/* Legend / helper */}
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[10px] font-medium text-gray-400">
        <span>Use la rueda del mouse para acercar y la barra inferior para desplazarse.</span>
        <span>Active o desactive series con los botones superiores.</span>
      </div>

      <ModalHallazgos
        abierto={modalHallazgos}
        onCerrar={() => setModalHallazgos(false)}
        empresa={companyName}
        hallazgos={hallazgos}
        puedeRevisar={puedeRevisar}
      />
    </section>
  );
}

export default memo(HistoricalFinancialChart);

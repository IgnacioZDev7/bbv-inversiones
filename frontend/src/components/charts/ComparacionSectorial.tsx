import { useMemo, useState, useEffect } from 'react';
import type { Empresa } from '../../types/api';
import { getReportesByEmpresa } from '../../services/apiServices';
import SkeletonLoader from '../common/SkeletonLoader';
import ErrorState from '../common/ErrorState';
import EmptyState from '../common/EmptyState';
import { formatPercent, formatRatio, getHealthScoreBreakdown } from '../../utils/financialMetrics';
import { Bar, BarChart, CartesianGrid, Cell, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { EJE, useColoresGrafico } from '../paneles/comunes';
import SectorRadarChart from './SectorRadarChart';

interface CompanyMetrics {
  endeudamiento: number;
  liquidez: number;
  solvencia: number;
  crecimiento: number;
}

interface ComparacionSectorialProps {
  companies: Empresa[];
  currentCompanyId: number;
  currentSector?: number;
  currentEndeudamiento: number;
  currentLiquidez: number;
  currentCrecimiento?: number;
  currentSolvencia?: number;
}

interface MetricDef {
  key: keyof CompanyMetrics;
  title: string;
  lowerIsBetter: boolean;
  formatter: (v: number) => string;
}

const METRICS: MetricDef[] = [
  { key: 'endeudamiento', title: 'Endeudamiento', lowerIsBetter: true, formatter: formatPercent },
  { key: 'liquidez', title: 'Liquidez', lowerIsBetter: false, formatter: formatRatio },
];

export default function ComparacionSectorial({
  companies,
  currentCompanyId,
  currentSector,
  currentEndeudamiento,
  currentLiquidez,
  currentCrecimiento = 0,
  currentSolvencia = 0,
}: ComparacionSectorialProps) {
  const [companyReports, setCompanyReports] = useState<Record<number, CompanyMetrics>>({});
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(false);

  const currentCompany = useMemo(
    () => companies.find((c) => c.id_empresa === currentCompanyId),
    [companies, currentCompanyId],
  );

  const sectorValue = currentSector ?? (currentCompany?.sector as number | undefined);

  const sectorCompanies = useMemo(() => {
    if (sectorValue == null) return [];
    const filtered = companies.filter((c) => {
      const match =
        c.sector === sectorValue ||
        String(c.sector) === String(sectorValue) ||
        c.id_empresa === currentCompanyId;
      return match && c.id_empresa !== currentCompanyId;
    });
    return filtered;
  }, [companies, sectorValue, currentCompanyId]);

  const sectorData = useMemo(() => sectorCompanies.slice(0, 6), [sectorCompanies]);

  useEffect(() => {
    if (sectorData.length === 0) { setLoading(false); return; }
    const fetchSectorData = async () => {
      setLoading(true);
      setFetchError(false);
      const results: Record<number, CompanyMetrics> = {};
      await Promise.all(
        sectorData.map(async (company) => {
          try {
            const res = await getReportesByEmpresa(company.id_empresa, {
              page_size: 2,
              estado_procesamiento: 'PROCESADO',
            });
            const reports = Array.isArray(res) ? res : res.results;
            const sorted = [...(reports ?? [])].sort(
              (a, b) => b.gestion - a.gestion || (b.trimestre ?? 0) - (a.trimestre ?? 0),
            );
            const report = sorted[0];
            const previous = sorted[1];
            if (report?.datos_extraidos_json) {
              const d = report.datos_extraidos_json;
              const activo = Number(d.total_activo || 0);
              const pasivo = Number(d.total_pasivo || 0);
              const ac = Number(d.total_activo_corriente || 0);
              const pc = Number(d.total_pasivo_corriente || 0);
              const patrimonio = Number(d.total_patrimonio || 0);
              const previousPatrimonio = previous?.datos_extraidos_json
                ? Number(previous.datos_extraidos_json.total_patrimonio || 0)
                : 0;
              results[company.id_empresa] = {
                endeudamiento: activo > 0 ? pasivo / activo : 0,
                liquidez: pc > 0 ? ac / pc : 0,
                solvencia: pasivo > 0 ? activo / pasivo : 0,
                crecimiento: previousPatrimonio !== 0 ? (patrimonio - previousPatrimonio) / previousPatrimonio : 0,
              };
            }
          } catch {
            // silent
          }
        }),
      );
      setCompanyReports(results);
      setLoading(false);
    };
    fetchSectorData();
  }, [sectorData]);

  const currentValues: Record<string, number | null> = {
    endeudamiento: currentEndeudamiento,
    liquidez: currentLiquidez,
  };

  const radarData = useMemo(() => {
    const peers = Object.values(companyReports);
    if (peers.length === 0) return null;

    const sectorAvg: CompanyMetrics = {
      endeudamiento: peers.reduce((s, p) => s + p.endeudamiento, 0) / peers.length,
      liquidez: peers.reduce((s, p) => s + p.liquidez, 0) / peers.length,
      solvencia: peers.reduce((s, p) => s + p.solvencia, 0) / peers.length,
      crecimiento: peers.reduce((s, p) => s + p.crecimiento, 0) / peers.length,
    };

    const empresaBreakdown = getHealthScoreBreakdown({
      liquidez: currentLiquidez,
      endeudamiento: currentEndeudamiento,
      crecimientoPatrimonial: currentCrecimiento,
      solvencia: currentSolvencia,
    });
    const sectorBreakdown = getHealthScoreBreakdown({
      liquidez: sectorAvg.liquidez,
      endeudamiento: sectorAvg.endeudamiento,
      crecimientoPatrimonial: sectorAvg.crecimiento,
      solvencia: sectorAvg.solvencia,
    });

    const toPct = (b: { score: number; max: number }) => Math.round((b.score / b.max) * 100);

    return [
      { axis: 'Liquidez', empresa: toPct(empresaBreakdown.liquidez), sector: toPct(sectorBreakdown.liquidez) },
      { axis: 'Endeudamiento', empresa: toPct(empresaBreakdown.endeudamiento), sector: toPct(sectorBreakdown.endeudamiento) },
      { axis: 'Crecimiento', empresa: toPct(empresaBreakdown.crecimiento), sector: toPct(sectorBreakdown.crecimiento) },
      { axis: 'Solvencia', empresa: toPct(empresaBreakdown.solvencia), sector: toPct(sectorBreakdown.solvencia) },
    ];
  }, [companyReports, currentLiquidez, currentEndeudamiento, currentCrecimiento, currentSolvencia]);

  if (sectorData.length === 0) {
    return (
      <section className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
        <h3 className="mb-4 text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wider">
          Comparación Sectorial
        </h3>
        <EmptyState message="No hay otras empresas en el mismo sector para comparar." />
      </section>
    );
  }

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-white/[0.03]">
      <div className="mb-4">
        <h3 className="text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wider">
          Comparación Sectorial
        </h3>
        <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
          {currentCompany?.sector_nombre || 'Mismo sector'}
        </p>
      </div>

      {fetchError && !loading && <div className="mb-4"><ErrorState message="Error al cargar datos del sector." /></div>}

      {!loading && radarData && (
        <div className="mb-6 grid grid-cols-1 gap-6 border-b border-gray-100 pb-6 dark:border-gray-700 lg:grid-cols-2">
          <SectorRadarChart data={radarData} />
          <BarrasEmpresaVsSector data={radarData} />
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {METRICS.map((metric) => (
          <SectorBarChart
            key={metric.key}
            title={metric.title}
            dataKey={metric.key}
            companies={sectorData}
            companyReports={companyReports}
            currentValue={currentValues[metric.key]}
            formatter={metric.formatter}
            lowerIsBetter={metric.lowerIsBetter}
            loading={loading}
          />
        ))}
      </div>
    </section>
  );
}

interface SectorBarChartProps {
  title: string;
  dataKey: string;
  companies: Empresa[];
  companyReports: Record<number, CompanyMetrics>;
  currentValue: number | null;
  formatter: (v: number) => string;
  lowerIsBetter: boolean;
  loading: boolean;
}

function SectorBarChart({
  title,
  dataKey,
  companies,
  companyReports,
  currentValue,
  formatter,
  lowerIsBetter,
  loading,
}: SectorBarChartProps) {
  const chartData = useMemo(() => {
    const rows = companies
      .filter((c) => {
        const v = companyReports[c.id_empresa]?.[dataKey as keyof CompanyMetrics];
        return v != null;
      })
      .map((c) => ({
        name: c.codigo_bbv || c.nombre.slice(0, 12),
        value: companyReports[c.id_empresa][dataKey as keyof CompanyMetrics] as number,
      }))
      .sort((a, b) =>
        lowerIsBetter ? a.value - b.value : b.value - a.value,
      );

    return rows;
  }, [companies, companyReports, dataKey, lowerIsBetter]);

  if (loading) {
    return (
      <div>
        <h4 className="mb-3 text-xs font-semibold text-gray-600 dark:text-gray-400">{title}</h4>
        <SkeletonLoader type="chart" />
      </div>
    );
  }

  if (chartData.length === 0 && currentValue == null) {
    return (
      <div>
        <h4 className="mb-3 text-xs font-semibold text-gray-600 dark:text-gray-400">{title}</h4>
        <EmptyState message="Sin datos para comparar." />
      </div>
    );
  }

  const fullData = currentValue != null
    ? [...chartData, { name: 'Esta empresa', value: currentValue, highlight: true }]
    : chartData;

  return <RankingSector title={title} data={fullData} formatter={formatter} />;
}

const TOOLTIP_ESTILO = { borderRadius: 8, fontSize: 12 };

/** Puntaje (0-100) de la empresa frente al promedio del sector, por dimensión. */
function BarrasEmpresaVsSector({ data }: { data: { axis: string; empresa: number; sector: number }[] }) {
  const colores = useColoresGrafico();
  return (
    <div>
      <h4 className="mb-1 text-xs font-semibold text-gray-700 dark:text-gray-300">Puntaje frente al promedio del sector</h4>
      <p className="mb-3 text-xs text-gray-600 dark:text-gray-400">Puntaje 0–100; mayor = mejor. Endeudamiento invertido.</p>
      <div className="h-64 text-gray-600 dark:text-gray-400">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 4, right: 4, left: 0, bottom: 0 }} barGap={2}>
            <CartesianGrid vertical={false} strokeOpacity={0.15} />
            <XAxis dataKey="axis" tick={EJE} tickLine={false} axisLine={false} />
            <YAxis domain={[0, 100]} tick={EJE} tickLine={false} axisLine={false} width={32} />
            <Tooltip
              formatter={(v, nombre) => [`${Number(v)} / 100`, nombre]}
              contentStyle={{ ...TOOLTIP_ESTILO, backgroundColor: colores.superficie }}
              cursor={{ fillOpacity: 0.06 }}
            />
            <Legend wrapperStyle={{ fontSize: 12 }} iconType="square" />
            <Bar dataKey="empresa" name="Esta empresa" fill={colores.principal} radius={[3, 3, 0, 0]} />
            <Bar dataKey="sector" name="Promedio del sector" fill={colores.secundaria} radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

/** Ranking del sector en barras horizontales; la empresa actual resaltada. */
function RankingSector({
  title,
  data,
  formatter,
}: {
  title: string;
  data: { name: string; value: number; highlight?: boolean }[];
  formatter: (v: number) => string;
}) {
  const colores = useColoresGrafico();
  const alto = Math.max(160, data.length * 28 + 40);
  return (
    <div>
      <h4 className="mb-3 text-xs font-semibold text-gray-700 dark:text-gray-300">{title}</h4>
      <div className="text-gray-600 dark:text-gray-400" style={{ height: alto }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 0, right: 48, left: 0, bottom: 0 }}>
            <XAxis type="number" hide />
            <YAxis type="category" dataKey="name" tick={EJE} tickLine={false} axisLine={false} width={88} />
            <Tooltip
              formatter={(v) => [formatter(Number(v)), title]}
              contentStyle={{ ...TOOLTIP_ESTILO, backgroundColor: colores.superficie }}
              cursor={{ fillOpacity: 0.06 }}
            />
            <Bar
              dataKey="value"
              radius={[0, 3, 3, 0]}
              label={{ position: 'right', fontSize: 11, fill: 'currentColor', formatter: (v: unknown) => formatter(Number(v)) }}
            >
              {data.map((fila) => (
                <Cell key={fila.name} fill={fila.highlight ? colores.principal : '#9ca3af'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-1 text-xs text-gray-600 dark:text-gray-400">Resaltada: esta empresa.</p>
    </div>
  );
}

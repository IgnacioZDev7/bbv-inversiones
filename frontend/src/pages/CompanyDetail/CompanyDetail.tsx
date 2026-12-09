import { useState, useEffect, useMemo, useRef } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router';
import PageMeta from '../../components/common/PageMeta';
import { getEmpresaById, getAllReportes, getAllEmpresas, getHallazgosEmpresa, type HallazgoEmpresa } from '../../services/apiServices';
import type { Empresa, ReporteFinanciero } from '../../types/api';
import {
  toFinancialPoint, formatMoneyCompact, formatPercent, formatRatio, formatVariacion,
  getHealthScoreBreakdown, nivelComponente, type NivelComponente,
  calculateFinancialHealthScore, classifyHealthScore, healthLabelMap,
} from '../../utils/financialMetrics';
import { useMetodologiaSalud } from '../../hooks/useMetodologiaSalud';
import { useAuth } from '../../context/AuthContext';
import ErrorState from '../../components/common/ErrorState';
import EmptyState from '../../components/common/EmptyState';
import ErrorBoundary from '../../components/common/ErrorBoundary';
import FinancialHealthBanner from '../../components/financials/FinancialHealthBanner';
import ComparacionSectorial from '../../components/charts/ComparacionSectorial';
import HistoricalFinancialChart from '../../components/charts/HistoricalFinancialChart';
import ActivoVsPasivo from '../../components/charts/ActivoVsPasivo';
import SemaforoRatios from '../../components/charts/SemaforoRatios';
import Sparkline from '../../components/common/Sparkline';
import CompanyHeroCard from '../../components/financials/CompanyHeroCard';
import ReportHistoryTable from '../../components/financials/ReportHistoryTable';
import ProyeccionDeEmpresa from "../../components/proyeccion/ProyeccionDeEmpresa";

interface Metric {
  activos: number;
  pasivos: number;
  patrimonio: number;
  liquidez_corriente: number;
  endeudamiento: number;
}

const mapReporteToMetric = (r: ReporteFinanciero): Metric => {
  const d = r.datos_extraidos_json || {};
  const activo = Number(d.total_activo || 0);
  const pasivo = Number(d.total_pasivo || 0);
  return {
    activos: activo,
    pasivos: pasivo,
    patrimonio: Number(d.total_patrimonio || 0),
    liquidez_corriente: Number(d.total_pasivo_corriente) > 0
      ? Number(d.total_activo_corriente) / Number(d.total_pasivo_corriente)
      : 0,
    endeudamiento: activo > 0 ? pasivo / activo : 0,
  };
};

// Semáforo de los KPI: el mismo que usa el puntaje de salud financiera.
const SEMAFORO_KPI: Record<NivelComponente, { etiqueta: string; texto: string; hex: string }> = {
  favorable: { etiqueta: 'Favorable', texto: 'text-emerald-600 dark:text-emerald-400', hex: '#10b981' },
  intermedio: { etiqueta: 'Intermedio', texto: 'text-amber-600 dark:text-amber-400', hex: '#f59e0b' },
  vigilar: { etiqueta: 'A vigilar', texto: 'text-red-600 dark:text-red-400', hex: '#ef4444' },
};
const SEMAFORO_NEUTRO = { etiqueta: undefined, texto: 'text-gray-900 dark:text-white', hex: '#6b7280' };

function MiniKpi({
  label,
  value,
  trend,
  color,
  sparklineData,
  sparklineColor,
}: {
  label: string;
  value: string;
  trend?: string;
  color: string;
  sparklineData?: number[];
  sparklineColor?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-lg border border-gray-100 bg-white px-3 py-2 dark:border-gray-700 dark:bg-gray-800/50">
      <div className="min-w-0">
        <p className="text-[10px] font-bold uppercase tracking-wider text-gray-400 dark:text-gray-500">{label}</p>
        <p className={`text-sm font-black leading-tight ${color}`}>{value}</p>
        {trend && <span className="text-[9px] font-medium text-gray-400 dark:text-gray-500">{trend}</span>}
      </div>
      {sparklineData && sparklineColor && (
        <Sparkline data={sparklineData} color={sparklineColor} />
      )}
    </div>
  );
}

export default function CompanyDetail() {
  const { id } = useParams<{ id: string }>();
  const historyRef = useRef<HTMLDivElement>(null);
  const sectorRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const [parametros, setParametros] = useSearchParams();
  const empresaId = Number(id);
  const { user } = useAuth();
  const puedeVerRevision = ['Administrador', 'Analista', 'Auditor'].includes(user?.role ?? '');

  const [empresa, setEmpresa] = useState<Empresa | null>(null);
  const [companies, setCompanies] = useState<Empresa[]>([]);
  // Todos los reportes (historial) y solo los procesados (gráficos y KPI).
  const [todosLosReportes, setTodosLosReportes] = useState<ReporteFinanciero[]>([]);
  const reports = useMemo(
    () => todosLosReportes.filter((r) => r.estado_procesamiento === 'PROCESADO'),
    [todosLosReportes],
  );
  const [hallazgos, setHallazgos] = useState<HallazgoEmpresa[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!empresaId) return;
    setLoading(true);
    setError(null);
    Promise.all([
      getEmpresaById(empresaId),
      getAllReportes({ empresa: empresaId }),
      getAllEmpresas(),
    ])
      .then(([emp, reportList, compData]) => {
        setEmpresa(emp);
        setTodosLosReportes(reportList);
        setCompanies(compData);
      })
      .catch(() => setError('No se pudo conectar con el servidor.'))
      .finally(() => setLoading(false));
    // Los hallazgos son complementarios: si fallan, la ficha se muestra igual.
    getHallazgosEmpresa(empresaId).then(setHallazgos).catch(() => setHallazgos([]));
  }, [empresaId]);

  const { current, previous, points } = useMemo(() => {
    const sorted = [...reports].sort(
      (a, b) => b.gestion - a.gestion || (b.trimestre || 0) - (a.trimestre || 0),
    );
    const chronPoints = [...reports]
      .sort((a, b) => a.gestion - b.gestion || (a.trimestre || 0) - (b.trimestre || 0))
      .map(toFinancialPoint);
    return {
      current: sorted.length > 0 ? mapReporteToMetric(sorted[0]) : null,
      previous: sorted.length > 1 ? mapReporteToMetric(sorted[1]) : null,
      points: chronPoints,
    };
  }, [reports]);

  const trendPatrimonio = useMemo(() => {
    if (!current || !previous || previous.patrimonio === 0) return 0;
    return (current.patrimonio - previous.patrimonio) / previous.patrimonio;
  }, [current, previous]);

  const indice = useMemo(() => {
    if (!current) return null;
    const puntaje = calculateFinancialHealthScore({
      liquidez: current.liquidez_corriente,
      endeudamiento: current.endeudamiento,
      crecimientoPatrimonial: trendPatrimonio,
      solvencia: current.pasivos > 0 ? current.activos / current.pasivos : 0,
    });
    return { puntaje, etiqueta: healthLabelMap[classifyHealthScore(puntaje)].status };
  }, [current, trendPatrimonio]);

  const metodologia = useMetodologiaSalud();
  const semaforo = useMemo(() => {
    if (!current || !metodologia) return { liquidez: SEMAFORO_NEUTRO, endeudamiento: SEMAFORO_NEUTRO };
    const desglose = getHealthScoreBreakdown({
      liquidez: current.liquidez_corriente,
      endeudamiento: current.endeudamiento,
      crecimientoPatrimonial: trendPatrimonio,
      solvencia: current.pasivos > 0 ? current.activos / current.pasivos : 0,
    });
    const nivel = (c: { score: number; max: number }) =>
      SEMAFORO_KPI[nivelComponente(c, metodologia.umbral_fortaleza, metodologia.umbral_vigilar)];
    return { liquidez: nivel(desglose.liquidez), endeudamiento: nivel(desglose.endeudamiento) };
  }, [current, metodologia, trendPatrimonio]);

  if (error) {
    return (
      <div className="p-8">
        <ErrorState title="No se pudo cargar la empresa" message={error} onRetry={() => window.location.reload()} />
      </div>
    );
  }

  return (
    <>
      <PageMeta
        title={`${empresa?.nombre ?? 'Entidad'} | GEDECON S.R.L.`}
        description="Terminal de Análisis Financiero"
      />

      <div className="space-y-6 p-4 sm:p-6 lg:p-8">
        {/* Header compacto */}
        <div className="flex flex-col gap-4 rounded-2xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-white/[0.02] sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-4">
            <div className="hidden h-12 w-12 items-center justify-center rounded-xl bg-brand-500/10 text-brand-500 dark:bg-brand-500/20 sm:flex">
              <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
              </svg>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-xl font-black text-gray-900 dark:text-white uppercase tracking-tight">
                  {loading
                    ? <div className="h-6 w-48 animate-pulse rounded bg-gray-100 dark:bg-gray-800" />
                    : empresa?.nombre}
                </h2>
                {!loading && indice && (
                  <span
                    title="Puntaje de salud financiera calculado por GEDECON con los últimos estados financieros. No es una calificación de riesgo."
                    className="rounded-md bg-brand-500/10 px-2 py-0.5 text-[11px] font-bold text-brand-700 dark:bg-brand-500/20 dark:text-brand-300"
                  >
                    Índice GEDECON: {indice.puntaje} · {indice.etiqueta}
                  </span>
                )}
              </div>
              <p className="mt-0.5 text-xs font-bold text-gray-400 uppercase tracking-widest">
                {empresa?.codigo_bbv} · {empresa?.sector_nombre}
              </p>
            </div>
          </div>
          <div className="flex gap-2">
            {empresa?.codigo_bbv && current && (
              <button
                type="button"
                onClick={() => setParametros({ proyectar: '1' }, { replace: true })}
                className="rounded-xl bg-brand-600 px-4 py-2 text-xs font-bold text-white hover:bg-brand-700"
              >
                Realizar proyección
              </button>
            )}
            <button
              onClick={() => navigate(-1)}
              className="rounded-xl border border-gray-200 bg-white px-4 py-2 text-xs font-bold text-gray-600 hover:bg-gray-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-300"
            >
              Volver
            </button>
          </div>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="h-14 animate-pulse rounded-lg bg-gray-100 dark:bg-gray-800" />
            ))}
          </div>
        ) : !current ? (
          <EmptyState
            title="Sin Datos Operativos"
            message="No se han encontrado balances procesados para esta entidad en los últimos periodos."
          />
        ) : (
          <div className="animate-fade-in space-y-6">
            {/* Hero de patrimonio + KPIs densos estilo Yahoo Finance */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-[320px_1fr]">
              <CompanyHeroCard
                codigoBbv={empresa?.codigo_bbv}
                patrimonio={current.patrimonio}
                trend={trendPatrimonio}
                sparklineData={points.map((p) => p.patrimonio)}
                onViewHistory={() => historyRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                onCompareSector={() => sectorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
              />

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {/* Pasivo total: el patrimonio ya está en la tarjeta principal y el
                    capital de trabajo en el semáforo de ratios. */}
                <MiniKpi
                  label="Pasivo total"
                  value={`Bs ${formatMoneyCompact(current.pasivos)}`}
                  trend={
                    previous && previous.pasivos > 0
                      ? `${formatVariacion((current.pasivos - previous.pasivos) / previous.pasivos)} vs. periodo anterior`
                      : undefined
                  }
                  color="text-gray-900 dark:text-white"
                  sparklineData={points.map((p) => p.pasivo)}
                  sparklineColor="#c2620a"
                />
                <MiniKpi
                  label="Activo"
                  value={`Bs ${formatMoneyCompact(current.activos)}`}
                  color="text-blue-600 dark:text-blue-400"
                  sparklineData={points.map((p) => p.activo)}
                  sparklineColor="#3b82f6"
                />
                <MiniKpi
                  label="Liquidez"
                  value={formatRatio(current.liquidez_corriente)}
                  trend={semaforo.liquidez.etiqueta}
                  color={semaforo.liquidez.texto}
                  sparklineData={points.map((p) => p.liquidez)}
                  sparklineColor={semaforo.liquidez.hex}
                />
                <MiniKpi
                  label="Endeudamiento"
                  value={formatPercent(current.endeudamiento)}
                  trend={semaforo.endeudamiento.etiqueta}
                  sparklineData={points.map((p) => p.endeudamiento)}
                  sparklineColor={semaforo.endeudamiento.hex}
                  color={semaforo.endeudamiento.texto}
                />
              </div>
            </div>

            {/* Banner de salud financiera */}
            <FinancialHealthBanner
              liquidez={current.liquidez_corriente}
              endeudamiento={current.endeudamiento}
              trendPatrimonio={trendPatrimonio}
              solvencia={current.pasivos > 0 ? current.activos / current.pasivos : 0}
              companyId={empresaId}
            />

            {/* Gráfico principal histórico */}
            <div ref={historyRef}>
              <ErrorBoundary componentName="HistoricalFinancialChart">
                <HistoricalFinancialChart
                  reports={reports}
                  companyName={empresa?.nombre}
                  hallazgos={hallazgos}
                  enlaceHallazgos={
                    puedeVerRevision && empresa?.codigo_bbv
                      ? `/reportes/revision?empresa=${encodeURIComponent(empresa.codigo_bbv)}`
                      : null
                  }
                />
              </ErrorBoundary>
            </div>

            {empresa?.codigo_bbv && <ProyeccionDeEmpresa codigo={empresa.codigo_bbv} iniciar={parametros.get('proyectar') === '1'} />}

            {/* Historial de Reportes / Documentos */}
            <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-white/[0.02]">
              <h3 className="mb-4 text-sm font-bold text-gray-900 dark:text-white uppercase tracking-wider">
                Historial de Reportes
              </h3>
              <ReportHistoryTable reports={todosLosReportes} hallazgos={hallazgos} />
            </section>

            <ErrorBoundary componentName="SemaforoRatios">
              <SemaforoRatios data={points} />
            </ErrorBoundary>

            <ErrorBoundary componentName="ComposicionFinanciera">
              <ActivoVsPasivo data={points} />
            </ErrorBoundary>

            {/* Comparación Sectorial */}
            <div ref={sectorRef}>
              <ErrorBoundary componentName="ComparacionSectorial">
                <ComparacionSectorial
                  companies={companies}
                  currentCompanyId={empresaId}
                  currentSector={empresa?.sector}
                  currentEndeudamiento={current.endeudamiento}
                  currentLiquidez={current.liquidez_corriente}
                  currentCrecimiento={trendPatrimonio}
                  currentSolvencia={current.pasivos > 0 ? current.activos / current.pasivos : 0}
                />
              </ErrorBoundary>
            </div>
          </div>
        )}
      </div>
    </>
  );
}

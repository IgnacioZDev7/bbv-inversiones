import { useMemo } from 'react';
import { useNavigate } from 'react-router';
import EtiquetaRol from '../../components/common/EtiquetaRol';
import { useApi } from '../../hooks/useApi';
import { getDashboardData, getPanelesDashboard } from '../../services/apiServices';
import type { DashboardData } from '../../services/apiServices';
import type { PanelesDashboard } from '../../types/paneles';
import GraficosAuditoria from '../../components/paneles/GraficosAuditoria';
import { CargandoPaneles } from '../../components/paneles/comunes';
import { DocsIcon, AlertIcon, CheckCircleIcon, TimeIcon } from '../../icons';
import SpotlightCard from '../../components/common/SpotlightCard';

const ESTILO_ESTADO: Record<string, string> = {
  PROCESADO: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300',
  ERROR: 'bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300',
  PENDIENTE: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  DESCARGADO: 'bg-brand-100 text-brand-800 dark:bg-brand-500/15 dark:text-brand-200',
  REVISION: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
};
const ETIQUETA_ESTADO: Record<string, string> = {
  PROCESADO: 'Procesado',
  ERROR: 'Error',
  PENDIENTE: 'Pendiente',
  DESCARGADO: 'Descargado',
  REVISION: 'En revisión',
};

const formatoEntero = (n: number) => n.toLocaleString('es-BO');

function Tarjeta({ icono, titulo, valor, detalle, claseValor }: {
  icono: React.ReactNode;
  titulo: string;
  valor: string;
  detalle?: string;
  claseValor?: string;
}) {
  return (
    <SpotlightCard className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-white/[0.03]">
      <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-gray-100 dark:bg-gray-800">{icono}</div>
      <p className="mt-5 text-xs font-bold uppercase tracking-wide text-gray-600 dark:text-gray-400">{titulo}</p>
      <p className={`mt-1 text-2xl font-bold ${claseValor ?? 'text-gray-900 dark:text-white'}`}>{valor}</p>
      {detalle && <p className="text-xs text-gray-600 dark:text-gray-400">{detalle}</p>}
    </SpotlightCard>
  );
}

export default function AuditorDashboard() {
  const navigate = useNavigate();
  // Cifras de toda la base (no de una muestra paginada de 100 reportes).
  const { data, isLoading } = useApi<DashboardData>(getDashboardData, []);
  const paneles = useApi<PanelesDashboard>(getPanelesDashboard, []);

  const stats = useMemo(() => {
    const total = data?.total_reportes ?? 0;
    const procesados = data?.reportes_procesados ?? 0;
    return {
      total,
      procesados,
      errores: data?.reportes_con_error ?? 0,
      revision: data?.reportes_en_revision ?? 0,
      tasaExito: total > 0 ? (procesados / total) * 100 : 0,
    };
  }, [data]);

  const ultimos = data?.ultimos_reportes ?? [];

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div>
        <EtiquetaRol modulo="Auditoría" />
        <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">Panel del auditor</h1>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-36 animate-pulse rounded-2xl bg-gray-100 dark:bg-gray-800" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Tarjeta
            icono={<DocsIcon className="size-6 text-gray-700 dark:text-white/90" />}
            titulo="Reportes registrados"
            valor={formatoEntero(stats.total)}
            detalle={`${formatoEntero(stats.procesados)} procesados`}
          />
          <Tarjeta
            icono={<AlertIcon className="size-6 text-red-600 dark:text-red-400" />}
            titulo="Reportes con error"
            valor={formatoEntero(stats.errores)}
            detalle="No publicados, rechazados o con fallo de lectura"
            claseValor="text-red-700 dark:text-red-400"
          />
          <Tarjeta
            icono={<CheckCircleIcon className="size-6 text-emerald-700 dark:text-emerald-400" />}
            titulo="Tasa de éxito"
            valor={`${stats.tasaExito.toLocaleString('es-BO', { maximumFractionDigits: 1 })} %`}
            detalle="Procesados sobre el total"
            claseValor="text-emerald-700 dark:text-emerald-400"
          />
          <Tarjeta
            icono={<TimeIcon className="size-6 text-amber-700 dark:text-amber-400" />}
            titulo="En revisión"
            valor={formatoEntero(stats.revision)}
            detalle="Pendientes de validación humana"
            claseValor="text-amber-700 dark:text-amber-400"
          />
        </div>
      )}

      {paneles.error && (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          No se pudieron cargar las gráficas del panel.
        </p>
      )}
      {paneles.data?.auditoria ? <GraficosAuditoria datos={paneles.data.auditoria} /> : paneles.isLoading && <CargandoPaneles cantidad={4} />}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1fr_280px]">
        <section className="rounded-2xl border border-gray-200 bg-white shadow-sm dark:border-gray-800 dark:bg-white/[0.03]">
          <div className="border-b border-gray-200 px-5 py-4 dark:border-gray-800">
            <h2 className="text-sm font-bold text-gray-900 dark:text-white">Actividad reciente</h2>
            <p className="text-xs text-gray-600 dark:text-gray-400">Últimos 10 reportes procesados</p>
          </div>
          <div className="divide-y divide-gray-200 dark:divide-gray-800">
            {isLoading ? (
              Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="animate-pulse px-5 py-4">
                  <div className="h-4 w-48 rounded bg-gray-100 dark:bg-gray-700" />
                </div>
              ))
            ) : ultimos.length === 0 ? (
              <div className="px-5 py-8 text-center text-sm text-gray-600 dark:text-gray-400">No hay actividad registrada.</div>
            ) : (
              ultimos.map((r, i) => (
                <div key={`${r.empresa_nombre}-${r.gestion}-${r.trimestre}-${i}`} className="flex items-center justify-between px-5 py-3">
                  <div>
                    <p className="text-sm font-semibold text-gray-900 dark:text-white">{r.empresa_nombre}</p>
                    <p className="text-xs text-gray-600 dark:text-gray-400">Gestión {r.gestion} · T{r.trimestre ?? '—'}</p>
                  </div>
                  <span className={`rounded-full px-2 py-0.5 text-xs font-bold ${ESTILO_ESTADO[r.estado_procesamiento] ?? 'bg-gray-100 text-gray-800'}`}>
                    {ETIQUETA_ESTADO[r.estado_procesamiento] ?? r.estado_procesamiento}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-white/[0.03]">
          <h2 className="mb-4 text-sm font-bold text-gray-900 dark:text-white">Acceso rápido</h2>
          <div className="space-y-2">
            {[
              { label: 'Revisión de reportes', path: '/reportes/revision' },
              { label: 'Historial de procesos', path: '/auditor/history' },
              { label: 'Reportes generados', path: '/auditor/reports' },
              { label: 'Bitácora del sistema', path: '/auditor/logs' },
            ].map((link) => (
              <button
                key={link.path}
                onClick={() => navigate(link.path)}
                className="w-full rounded-xl bg-gray-50 px-4 py-2.5 text-left text-sm font-semibold text-gray-800 transition hover:bg-gray-100 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700"
              >
                {link.label}
              </button>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

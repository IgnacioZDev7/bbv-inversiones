import { Link } from 'react-router';
import EtiquetaRol from '../../components/common/EtiquetaRol';
import { useApi } from '../../hooks/useApi';
import { getDashboardData, getPanelesDashboard, exportDashboard } from '../../services/apiServices';
import ExportButtons from '../../components/common/ExportButtons';
import GradientText from '../../components/common/GradientText';
import GraficosAnalisis from '../../components/paneles/GraficosAnalisis';
import { CargandoPaneles } from '../../components/paneles/comunes';
import type { PanelesDashboard } from '../../types/paneles';

function Indicador({ titulo, valor, cargando, enlace }: { titulo: string; valor: number; cargando: boolean; enlace: string }) {
  return (
    <Link
      to={enlace}
      className="block rounded-2xl border border-gray-200 bg-white p-5 transition hover:border-brand-300 dark:border-gray-800 dark:bg-white/[0.03] dark:hover:border-brand-700"
    >
      <p className="text-xs font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-400">{titulo}</p>
      {cargando ? (
        <div className="mt-2 h-7 w-16 animate-pulse rounded-md bg-gray-100 dark:bg-gray-700" />
      ) : (
        <p className="mt-1 text-2xl font-bold tabular-nums text-gray-900 dark:text-white">{valor.toLocaleString('es-BO')}</p>
      )}
    </Link>
  );
}

const ACCIONES = [
  { texto: 'Analizar empresa', enlace: '/analyst/companies' },
  { texto: 'Revisar pendientes', enlace: '/reportes/revision' },
  { texto: 'Ejecutar pipeline', enlace: '/pipeline' },
  { texto: 'Ver reportes', enlace: '/reportes' },
];

export default function AnalystDashboard() {
  const { data: resumen, isLoading } = useApi(getDashboardData, []);
  const paneles = useApi<PanelesDashboard>(getPanelesDashboard, []);

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <EtiquetaRol />
          <h1 className="mt-1 text-2xl font-bold">
            <GradientText>Panel del analista</GradientText>
          </h1>
        </div>
        <ExportButtons onExport={exportDashboard} disabled={isLoading} />
      </div>

      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Indicador titulo="Empresas activas" valor={resumen?.empresas_activas ?? 0} cargando={isLoading} enlace="/analyst/companies" />
        <Indicador titulo="Reportes procesados" valor={resumen?.reportes_procesados ?? 0} cargando={isLoading} enlace="/reportes" />
        <Indicador titulo="En revisión" valor={resumen?.reportes_en_revision ?? 0} cargando={isLoading} enlace="/reportes/revision" />
        <Indicador titulo="Con error" valor={resumen?.reportes_con_error ?? 0} cargando={isLoading} enlace="/reportes" />
      </div>

      <nav aria-label="Accesos rápidos" className="flex flex-wrap gap-3">
        {ACCIONES.map((a, i) => (
          <Link
            key={a.enlace}
            to={a.enlace}
            className={
              i === 0
                ? 'rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700'
                : 'rounded-xl border border-gray-200 bg-white px-5 py-2.5 text-sm font-semibold text-gray-800 transition hover:border-brand-300 hover:bg-brand-50 dark:border-gray-700 dark:bg-white/[0.03] dark:text-gray-200 dark:hover:bg-white/5'
            }
          >
            {a.texto}
          </Link>
        ))}
      </nav>

      {paneles.error && (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          No se pudieron cargar las gráficas del panel.
        </p>
      )}
      {paneles.data?.analisis ? <GraficosAnalisis datos={paneles.data.analisis} /> : paneles.isLoading && <CargandoPaneles cantidad={3} />}
    </div>
  );
}

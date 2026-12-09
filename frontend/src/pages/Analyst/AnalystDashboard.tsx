import { Link } from 'react-router';
import { useApi } from '../../hooks/useApi';
import { getDashboardData, getPanelesDashboard, exportDashboard } from '../../services/apiServices';
import ExportButtons from '../../components/common/ExportButtons';
import GradientText from '../../components/common/GradientText';
import GraficosAnalisis from '../../components/paneles/GraficosAnalisis';
import { CargandoPaneles } from '../../components/paneles/comunes';
import type { PanelesDashboard } from '../../types/paneles';
import KpiCard from '../../components/common/KpiCard';
import { AlertIcon, CheckCircleIcon, GroupIcon, TimeIcon } from '../../icons';
import { formatoNumero } from '../../utils/formatoBolivia';

const entero = (n: number | undefined) => formatoNumero(n ?? 0, 0);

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
          <h1 className="text-2xl font-bold">
            <GradientText>Panel del analista</GradientText>
          </h1>
        </div>
        <ExportButtons onExport={exportDashboard} disabled={isLoading} descripcion="Resumen del panel: totales, reportes por estado y últimos reportes" />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard titulo="Empresas activas" valor={entero(resumen?.empresas_activas)} subtitulo={resumen ? `${entero(resumen.empresas_procesadas)} con reportes procesados` : undefined} icono={<GroupIcon />} cargando={isLoading} enlace="/analyst/companies" />
        <KpiCard titulo="Reportes procesados" valor={entero(resumen?.reportes_procesados)} icono={<CheckCircleIcon />} tono="exito" cargando={isLoading} enlace="/reportes" />
        <KpiCard titulo="En revisión" valor={entero(resumen?.reportes_en_revision)} icono={<TimeIcon />} tono="alerta" cargando={isLoading} enlace="/reportes/revision" />
        <KpiCard titulo="Con error" valor={entero(resumen?.reportes_con_error)} subtitulo={resumen?.reportes_no_publicados_bbv ? `Aparte: ${entero(resumen.reportes_no_publicados_bbv)} no publicados por la BBV` : undefined} icono={<AlertIcon />} tono="error" cargando={isLoading} enlace="/reportes" />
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

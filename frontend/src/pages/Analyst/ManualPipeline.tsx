import { useState } from 'react';
import { useApi } from '../../hooks/useApi';
import { getAllEmpresas, getResumenPipeline } from '../../services/apiServices';
import type { ResumenPipeline } from '../../services/apiServices';
import type { Empresa } from '../../types/api';
import KpiCard from '../../components/common/KpiCard';
import { AlertIcon, CalenderIcon, CheckCircleIcon, PieChartIcon, TimeIcon } from '../../icons';
import AsistenteCarga from '../../components/pipeline/asistente/AsistenteCarga';
import GraficosPipeline from '../../components/pipeline/GraficosPipeline';
import HistorialEjecuciones, { formatoFecha } from '../../components/pipeline/HistorialEjecuciones';

function Kpis({ datos, cargando }: { datos: ResumenPipeline | null; cargando: boolean }) {
  if (cargando && !datos) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="h-24 animate-pulse rounded-2xl bg-gray-100 dark:bg-gray-800" />
        ))}
      </div>
    );
  }
  if (!datos) return null;
  const { kpis } = datos;
  const ultima = kpis.ultima_ejecucion;
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
      <KpiCard titulo="Procesados" valor={kpis.procesados.toLocaleString('es-BO')} icono={<CheckCircleIcon />} tono="exito" enlace="/reportes" />
      <KpiCard titulo="En error" valor={kpis.en_error.toLocaleString('es-BO')} subtitulo={kpis.no_publicado_bbv ? `Aparte: ${kpis.no_publicado_bbv.toLocaleString('es-BO')} no publicados por la BBV` : undefined} icono={<AlertIcon />} tono="error" enlace="/reportes" />
      <KpiCard titulo="En revisión" valor={kpis.en_revision.toLocaleString('es-BO')} icono={<TimeIcon />} tono="alerta" enlace="/reportes/revision" />
      <KpiCard
        icono={<PieChartIcon />}
        titulo="Tasa de éxito"
        valor={kpis.tasa_exito === null ? '—' : `${kpis.tasa_exito.toLocaleString('es-BO')} %`}
        subtitulo={`${kpis.ejecuciones_totales.toLocaleString('es-BO')} ejecuciones`}
      />
      <KpiCard
        icono={<CalenderIcon />}
        tono="neutro"
        titulo="Última ejecución"
        valor={ultima?.fecha_fin ? formatoFecha(ultima.fecha_fin) : '—'}
        subtitulo={ultima ? `${ultima.empresa ?? ''} ${ultima.periodo ?? ''} · ${ultima.usuario}` : undefined}
      />
    </div>
  );
}

type Pestana = 'carga' | 'resumen';

const ManualPipeline: React.FC = () => {
  const [pestana, setPestana] = useState<Pestana>('carga');
  const { data: empresas, isLoading: cargandoEmpresas } = useApi<Empresa[]>(() => getAllEmpresas(), []);
  const resumen = useApi<ResumenPipeline>(() => getResumenPipeline(), []);

  const pestanas: [Pestana, string][] = [
    ['carga', 'Nueva carga'],
    ['resumen', 'Resumen'],
  ];

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Pipeline de datos</h1>
          <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
            Carga guiada de estados financieros desde la BBV: selección, descarga y extracción, verificación y resultado.
          </p>
        </div>
        <div role="tablist" aria-label="Secciones del pipeline" className="inline-flex rounded-xl border border-gray-200 bg-white p-1 dark:border-gray-800 dark:bg-white/[0.03]">
          {pestanas.map(([valor, texto]) => (
            <button
              key={valor}
              id={`pestana-${valor}`}
              role="tab"
              type="button"
              aria-selected={pestana === valor}
              aria-controls={`panel-${valor}`}
              onClick={() => setPestana(valor)}
              className={`rounded-lg px-4 py-2 text-sm font-semibold ${
                pestana === valor ? 'bg-brand-600 text-white' : 'text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-white/10'
              }`}
            >
              {texto}
            </button>
          ))}
        </div>
      </div>

      {/* El asistente queda montado al cambiar de pestaña: una carga en curso sigue su avance. */}
      <div id="panel-carga" role="tabpanel" aria-labelledby="pestana-carga" hidden={pestana !== 'carga'}>
        <AsistenteCarga empresas={empresas ?? []} cargandoEmpresas={cargandoEmpresas} alTerminar={resumen.refetch} />
      </div>

      {/* Las gráficas se montan al mostrarse, para que midan su contenedor visible. */}
      {pestana === 'resumen' && (
      <div id="panel-resumen" role="tabpanel" aria-labelledby="pestana-resumen" className="space-y-6">
        {resumen.error && (
          <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            No se pudo cargar el resumen del pipeline.
          </p>
        )}
        <Kpis datos={resumen.data} cargando={resumen.isLoading} />
        {resumen.data ? (
          <GraficosPipeline datos={resumen.data} />
        ) : (
          <div className="h-64 animate-pulse rounded-2xl bg-gray-100 dark:bg-gray-800" />
        )}
        {resumen.data && <HistorialEjecuciones filas={resumen.data.historial} />}
      </div>
      )}
    </div>
  );
};

export default ManualPipeline;

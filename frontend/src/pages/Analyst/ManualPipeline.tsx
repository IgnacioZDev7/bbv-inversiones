import { useState } from 'react';
import { Link } from 'react-router';
import EtiquetaRol from '../../components/common/EtiquetaRol';
import { useApi } from '../../hooks/useApi';
import { getAllEmpresas, getResumenPipeline } from '../../services/apiServices';
import type { ResumenPipeline } from '../../services/apiServices';
import type { Empresa } from '../../types/api';
import PipelineRangeRunner from '../../components/financials/PipelineRangeRunner';
import GraficosPipeline from '../../components/pipeline/GraficosPipeline';
import HistorialEjecuciones, { formatoFecha } from '../../components/pipeline/HistorialEjecuciones';

function Kpi({ titulo, valor, detalle, enlace }: { titulo: string; valor: string; detalle?: string; enlace?: string }) {
  const contenido = (
    <>
      <p className="text-xs font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-400">{titulo}</p>
      <p className="mt-1 text-2xl font-bold tabular-nums text-gray-900 dark:text-white">{valor}</p>
      {detalle && <p className="mt-0.5 truncate text-xs text-gray-600 dark:text-gray-400" title={detalle}>{detalle}</p>}
    </>
  );
  const clases = 'block rounded-2xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-white/[0.03]';
  return enlace ? (
    <Link to={enlace} className={`${clases} transition hover:border-brand-300 dark:hover:border-brand-700`}>{contenido}</Link>
  ) : (
    <div className={clases}>{contenido}</div>
  );
}

function Kpis({ datos, cargando }: { datos: ResumenPipeline | null; cargando: boolean }) {
  if (cargando && !datos) {
    return (
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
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
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
      <Kpi titulo="Procesados" valor={kpis.procesados.toLocaleString('es-BO')} enlace="/reportes" />
      <Kpi titulo="En error" valor={kpis.en_error.toLocaleString('es-BO')} enlace="/reportes" />
      <Kpi titulo="En revisión" valor={kpis.en_revision.toLocaleString('es-BO')} enlace="/reportes/revision" />
      <Kpi
        titulo="Tasa de éxito"
        valor={kpis.tasa_exito === null ? '—' : `${kpis.tasa_exito.toLocaleString('es-BO')} %`}
        detalle={`${kpis.ejecuciones_totales.toLocaleString('es-BO')} ejecuciones`}
      />
      <Kpi
        titulo="Última ejecución"
        valor={ultima?.fecha_fin ? formatoFecha(ultima.fecha_fin) : '—'}
        detalle={ultima ? `${ultima.empresa ?? ''} ${ultima.periodo ?? ''} · ${ultima.usuario}` : undefined}
      />
    </div>
  );
}

const ManualPipeline: React.FC = () => {
  const [empresaId, setEmpresaId] = useState<number | ''>('');
  const { data: empresas, isLoading: cargandoEmpresas } = useApi<Empresa[]>(() => getAllEmpresas(), []);
  const resumen = useApi<ResumenPipeline>(() => getResumenPipeline(), []);

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div>
        <EtiquetaRol />
        <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">Pipeline de datos</h1>
      </div>

      {resumen.error && (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          No se pudo cargar el resumen del pipeline.
        </p>
      )}
      <Kpis datos={resumen.data} cargando={resumen.isLoading} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,420px)_1fr]">
        <section className="space-y-5 rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
          <div>
            <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Nueva ejecución</h2>
            <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">
              Descarga y procesa un periodo o un rango de años; el avance se ve periodo por periodo.
            </p>
          </div>
          <div>
            <label htmlFor="empresa-pipeline" className="mb-1.5 block text-xs font-semibold text-gray-700 dark:text-gray-300">
              Empresa
            </label>
            <select
              id="empresa-pipeline"
              value={empresaId}
              onChange={(e) => setEmpresaId(e.target.value === '' ? '' : Number(e.target.value))}
              className="w-full rounded-xl border border-gray-200 bg-gray-50 px-4 py-2.5 text-sm text-gray-900 outline-none transition-all focus:ring-2 focus:ring-brand-500/20 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
            >
              <option value="">Seleccionar empresa…</option>
              {cargandoEmpresas ? (
                <option disabled>Cargando…</option>
              ) : (
                (empresas ?? []).map((emp) => (
                  <option key={emp.id_empresa} value={emp.id_empresa}>
                    {emp.nombre} ({emp.codigo_bbv})
                  </option>
                ))
              )}
            </select>
          </div>
          {empresaId !== '' ? (
            <PipelineRangeRunner empresaId={empresaId} onDone={resumen.refetch} />
          ) : (
            <p className="text-xs text-gray-600 dark:text-gray-400">Seleccione una empresa para continuar.</p>
          )}
        </section>

        {resumen.data ? (
          <GraficosPipeline datos={resumen.data} />
        ) : (
          <div className="h-64 animate-pulse rounded-2xl bg-gray-100 dark:bg-gray-800" />
        )}
      </div>

      {resumen.data && <HistorialEjecuciones filas={resumen.data.historial} />}
    </div>
  );
};

export default ManualPipeline;

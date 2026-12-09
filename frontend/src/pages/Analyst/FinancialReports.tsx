import { useState, useCallback } from 'react';
import { Link } from 'react-router';
import { useApi } from '../../hooks/useApi';
import { getReportes, getAllEmpresas, getAllSectores, exportReportes } from '../../services/apiServices';
import type { ExportFormat } from '../../services/apiServices';
import type { ReporteFinanciero, PaginatedResponse, Empresa, SectorEmpresa } from '../../types/api';
import { formatFechaInforme } from '../../utils/financialMetrics';
import ExportButtons from '../../components/common/ExportButtons';

const ETIQUETA_ESTADO: Record<string, string> = {
  PROCESADO: 'Procesado',
  ERROR: 'Error',
  PENDIENTE: 'Pendiente',
  DESCARGADO: 'Descargado',
  REVISION: 'En revisión',
};

const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const styles: Record<string, string> = {
    PROCESADO: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400',
    ERROR: 'bg-red-100 text-red-700 dark:bg-red-500/10 dark:text-red-300',
    REVISION: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
    PENDIENTE: 'bg-amber-100 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400',
    DESCARGADO: 'bg-blue-100 text-blue-700 dark:bg-blue-500/10 dark:text-blue-400',
  };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold ${styles[status] || 'bg-gray-100 text-gray-700'}`}>
      {ETIQUETA_ESTADO[status] ?? status}
    </span>
  );
};

const SkeletonRow: React.FC = () => (
  <tr>
    {[1, 2, 3, 4, 5, 6].map((i) => (
      <td key={i} className="px-6 py-4">
        <div className="h-4 rounded bg-gray-100 dark:bg-gray-700 animate-pulse" />
      </td>
    ))}
  </tr>
);

const FinancialReports: React.FC = () => {
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState({
    sector: '',
    empresa: '',
    gestion: '',
    trimestre: '',
    estado_procesamiento: '',
  });

  const { data: empresasData } = useApi<Empresa[]>(() => getAllEmpresas(), []);
  const { data: sectoresData } = useApi<SectorEmpresa[]>(() => getAllSectores(), []);

  const sectores = sectoresData ?? [];
  // Con un sector elegido, el selector de empresas muestra solo las de ese sector.
  const empresas = (empresasData ?? []).filter(
    (emp) => !filters.sector || String(emp.sector) === filters.sector,
  );

  const fetchReportes = useCallback(
    () =>
      getReportes({
        page,
        page_size: 10,
        sector: filters.sector ? Number(filters.sector) : undefined,
        empresa: filters.empresa ? Number(filters.empresa) : undefined,
        gestion: filters.gestion ? Number(filters.gestion) : undefined,
        trimestre: filters.trimestre ? Number(filters.trimestre) : undefined,
        estado_procesamiento: filters.estado_procesamiento || undefined,
      }),
    [page, filters]
  );

  const { data, isLoading, error } = useApi<PaginatedResponse<ReporteFinanciero>>(fetchReportes, [fetchReportes]);

  const reportes = data?.results ?? [];
  const totalCount = data?.count ?? 0;
  const totalPages = Math.ceil(totalCount / 10);

  const handleFilterChange = (e: React.ChangeEvent<HTMLSelectElement | HTMLInputElement>) => {
    const { name, value } = e.target;
    // Al cambiar de sector se limpia la empresa, que podría no pertenecer a él.
    setFilters((prev) => ({ ...prev, [name]: value, ...(name === 'sector' ? { empresa: '' } : {}) }));
    setPage(1);
  };

  const clearFilters = () => {
    setFilters({ sector: '', empresa: '', gestion: '', trimestre: '', estado_procesamiento: '' });
    setPage(1);
  };

  // The export must mirror what the user is currently seeing: same filters,
  // no pagination (the endpoint returns every matching row).
  const handleExport = (formato: ExportFormat) =>
    exportReportes(
      {
        sector: filters.sector,
        empresa: filters.empresa,
        gestion: filters.gestion,
        trimestre: filters.trimestre,
        estado_procesamiento: filters.estado_procesamiento,
      },
      formato,
    );

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Reportes financieros</h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            {isLoading ? 'Cargando\u2026' : `${totalCount} reporte${totalCount !== 1 ? 's' : ''} encontrado${totalCount !== 1 ? 's' : ''}`}
          </p>
        </div>
        <ExportButtons onExport={handleExport} disabled={isLoading} formatos={['pdf', 'excel', 'csv']} descripcion="Reportes con los filtros aplicados" />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-6 gap-4 bg-white dark:bg-gray-800 p-5 rounded-2xl border border-gray-100 dark:border-gray-700 shadow-sm">
        <div>
          <label className="block text-xs font-bold text-gray-700 dark:text-gray-300 uppercase mb-2 ml-1">Sector</label>
          <select
            name="sector"
            value={filters.sector}
            onChange={handleFilterChange}
            className="w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900 px-4 py-2.5 text-sm text-gray-900 dark:text-white outline-none focus:ring-2 focus:ring-brand-500/20 transition-all"
          >
            <option value="">Todos los sectores</option>
            {sectores.map((sec) => (
              <option key={sec.id_sector} value={sec.id_sector}>{sec.nombre}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-bold text-gray-700 dark:text-gray-300 uppercase mb-2 ml-1">Empresa</label>
          <select
            name="empresa"
            value={filters.empresa}
            onChange={handleFilterChange}
            className="w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900 px-4 py-2.5 text-sm text-gray-900 dark:text-white outline-none focus:ring-2 focus:ring-brand-500/20 transition-all"
          >
            <option value="">Todas las empresas</option>
            {empresas.map((emp) => (
              <option key={emp.id_empresa} value={emp.id_empresa}>{emp.nombre}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-bold text-gray-700 dark:text-gray-300 uppercase mb-2 ml-1">Gesti&oacute;n (A&ntilde;o)</label>
          <input
            type="number"
            name="gestion"
            min={2000}
            max={new Date().getFullYear()}
            placeholder="Ej: 2024"
            value={filters.gestion}
            onChange={handleFilterChange}
            className="w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900 px-4 py-2.5 text-sm text-gray-900 dark:text-white outline-none focus:ring-2 focus:ring-brand-500/20 transition-all"
          />
        </div>
        <div>
          <label className="block text-xs font-bold text-gray-700 dark:text-gray-300 uppercase mb-2 ml-1">Trimestre</label>
          <select
            name="trimestre"
            value={filters.trimestre}
            onChange={handleFilterChange}
            className="w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900 px-4 py-2.5 text-sm text-gray-900 dark:text-white outline-none focus:ring-2 focus:ring-brand-500/20 transition-all"
          >
            <option value="">Todos</option>
            {[1, 2, 3, 4].map((t) => (
              <option key={t} value={t}>Trimestre {t}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-bold text-gray-700 dark:text-gray-300 uppercase mb-2 ml-1">Estado</label>
          <select
            name="estado_procesamiento"
            value={filters.estado_procesamiento}
            onChange={handleFilterChange}
            className="w-full rounded-xl border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900 px-4 py-2.5 text-sm text-gray-900 dark:text-white outline-none focus:ring-2 focus:ring-brand-500/20 transition-all"
          >
            <option value="">Todos los estados</option>
            <option value="PENDIENTE">Pendiente</option>
            <option value="DESCARGADO">Descargado</option>
            <option value="PROCESADO">Procesado</option>
            <option value="REVISION">En revisión</option>
            <option value="ERROR">Error</option>
          </select>
        </div>
        <div className="flex items-end">
          <button
            onClick={clearFilters}
            className="w-full px-4 py-2.5 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 text-gray-700 dark:text-gray-200 rounded-xl text-sm font-bold transition-all"
          >
            Limpiar filtros
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 dark:bg-red-900/30 border border-red-200 dark:border-red-700 p-4 text-sm text-red-700 dark:text-red-400">
          {error}
        </div>
      )}

      <div className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-100 dark:border-gray-700 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 dark:bg-gray-900/50 text-gray-700 dark:text-gray-300 font-semibold">
              <tr>
                <th className="px-6 py-4">Empresa</th>
                <th className="px-6 py-4">Gesti&oacute;n</th>
                <th className="px-6 py-4">Trimestre</th>
                <th className="px-6 py-4">Estado</th>
                <th className="px-6 py-4">Fecha del informe</th>
                <th className="px-6 py-4 text-right">Documento</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {isLoading
                ? Array.from({ length: 10 }).map((_, i) => <SkeletonRow key={i} />)
                : reportes.length === 0
                ? (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-sm text-gray-600 dark:text-gray-400 italic">
                      No se encontraron reportes que coincidan con los filtros.
                    </td>
                  </tr>
                )
                : reportes.map((r) => (
                  <tr key={r.id_reporte} className="hover:bg-gray-50 dark:hover:bg-gray-700/50 transition">
                    <td className="px-6 py-4">
                      <div className="font-medium text-gray-900 dark:text-white">{r.empresa_nombre}</div>
                    </td>
                    <td className="px-6 py-4 text-gray-600 dark:text-gray-300">{r.gestion}</td>
                    <td className="px-6 py-4">
                      <span className="text-xs font-semibold bg-brand-50 dark:bg-brand-500/15 px-2 py-0.5 rounded text-brand-800 dark:text-brand-200">
                        T{r.trimestre || 'N/A'}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <StatusBadge status={r.estado_procesamiento} />
                    </td>
                    <td className="px-6 py-4 text-gray-700 dark:text-gray-300 text-xs">
                      {formatFechaInforme(r)}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="inline-flex items-center gap-2">
                      {/* EN REVISIÓN: "Revisar" con acciones; PROCESADO: "Ver extracción" en solo lectura. */}
                      {(r.estado_procesamiento === 'PROCESADO' || r.estado_procesamiento === 'REVISION') && (
                        <Link
                          to={r.estado_procesamiento === 'REVISION' ? `/reportes/${r.id_reporte}/revision` : `/reportes/${r.id_reporte}/revision?modo=lectura`}
                          className="inline-flex items-center gap-1 rounded-xl border border-brand-600 px-3 py-1.5 text-xs font-bold text-brand-700 hover:bg-brand-50 dark:border-brand-300 dark:text-brand-200 dark:hover:bg-brand-900/40 transition-all"
                        >
                          {r.estado_procesamiento === 'REVISION' ? 'Revisar' : 'Ver extracción'}
                        </Link>
                      )}
                      {r.url_pdf ? (
                        <a
                          href={r.url_pdf}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 rounded-xl bg-brand-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-brand-700 transition-all"
                        >
                          Ver PDF
                        </a>
                      ) : (
                        <span className="text-xs text-gray-400">—</span>
                      )}
                      </div>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>

        {!isLoading && totalPages > 1 && (
          <div className="px-6 py-4 bg-gray-50 dark:bg-gray-900/30 border-t border-gray-100 dark:border-gray-700 flex items-center justify-between">
            <span className="text-xs text-gray-600 dark:text-gray-400">
              Mostrando {reportes.length} de {totalCount} reportes
            </span>
            <div className="flex gap-2">
              <button
                disabled={page === 1 || isLoading}
                onClick={() => setPage((p) => p - 1)}
                className="px-3 py-1.5 rounded-lg bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 text-xs font-medium text-gray-700 dark:text-gray-200 disabled:opacity-50 transition-all hover:bg-gray-50 dark:hover:bg-gray-700"
              >
                Anterior
              </button>
              <div className="flex items-center px-4 text-xs font-bold text-gray-600 dark:text-gray-400">
                P&aacute;gina {page} de {totalPages}
              </div>
              <button
                disabled={page >= totalPages || isLoading}
                onClick={() => setPage((p) => p + 1)}
                className="px-3 py-1.5 rounded-lg bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 text-xs font-medium text-gray-700 dark:text-gray-200 disabled:opacity-50 transition-all hover:bg-gray-50 dark:hover:bg-gray-700"
              >
                Siguiente
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default FinancialReports;

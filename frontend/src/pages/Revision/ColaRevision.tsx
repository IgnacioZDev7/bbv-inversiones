import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useApi } from '../../hooks/useApi';
import { getColaRevision } from '../../services/apiServices';
import { ETIQUETA_HALLAZGO } from '../../types/revision';
import type { ReportePendiente } from '../../types/revision';

/**
 * Cola de Revisión: por defecto, los reportes EN REVISIÓN (los que cuenta el
 * badge de la barra lateral); opcionalmente, también los procesados con
 * hallazgos que nadie revisó.
 */
export default function ColaRevision() {
  const { data, isLoading, error, refetch } = useApi<ReportePendiente[]>(getColaRevision, []);
  // ?empresa=<código> llega desde la ficha de empresa (contador de hallazgos).
  const [parametros] = useSearchParams();
  const [texto, setTexto] = useState(parametros.get('empresa') ?? '');
  const [soloBloqueados, setSoloBloqueados] = useState(true);

  const filas = useMemo(() => {
    const consulta = texto.trim().toLowerCase();
    return (data ?? []).filter(
      (r) =>
        (!soloBloqueados || r.estado_procesamiento === 'REVISION') &&
        (!consulta || r.empresa_nombre.toLowerCase().includes(consulta) || r.codigo_bbv.toLowerCase().includes(consulta)),
    );
  }, [data, texto, soloBloqueados]);

  const enRevision = (data ?? []).filter((r) => r.estado_procesamiento === 'REVISION').length;

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Reportes pendientes de revisión</h1>
          <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
            {isLoading
              ? 'Validando la base…'
              : `${data?.length ?? 0} pendientes · ${enRevision} bloqueados en estado "En revisión"`}
          </p>
        </div>
        <button
          type="button"
          onClick={() => refetch()}
          className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-200 dark:hover:bg-white/5"
        >
          Actualizar
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-white/[0.03]">
        <label className="flex-1 min-w-[220px]">
          <span className="sr-only">Buscar empresa</span>
          <input
            type="search"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            placeholder="Buscar por empresa o código…"
            className="w-full rounded-lg border border-gray-300 bg-white px-4 py-2 text-sm text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
          />
        </label>
        <label className="flex items-center gap-2 text-sm text-gray-800 dark:text-gray-200">
          <input type="checkbox" checked={soloBloqueados} onChange={(e) => setSoloBloqueados(e.target.checked)} className="h-4 w-4" />
          Solo "En revisión"
        </label>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-800 dark:bg-red-900/30 dark:text-red-300">{error}</div>
      )}

      <div className="overflow-hidden rounded-2xl border border-gray-200 bg-white dark:border-gray-800 dark:bg-white/[0.03]">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-gray-700 dark:bg-gray-900/50 dark:text-gray-300">
              <tr>
                <th className="px-5 py-3 font-semibold">Empresa</th>
                <th className="px-5 py-3 font-semibold">Periodo</th>
                <th className="px-5 py-3 font-semibold">Estado</th>
                <th className="px-5 py-3 font-semibold">Hallazgos</th>
                <th className="px-5 py-3 font-semibold">Motivo</th>
                <th className="px-5 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 dark:divide-gray-800">
              {isLoading ? (
                Array.from({ length: 6 }).map((_, i) => (
                  <tr key={i}>
                    <td colSpan={6} className="px-5 py-4">
                      <div className="h-4 animate-pulse rounded bg-gray-100 dark:bg-gray-800" />
                    </td>
                  </tr>
                ))
              ) : filas.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-10 text-center text-gray-600 dark:text-gray-400">
                    No hay reportes pendientes de revisión.
                  </td>
                </tr>
              ) : (
                filas.map((r) => (
                  <tr key={r.id_reporte} className="hover:bg-gray-50 dark:hover:bg-white/5">
                    <td className="px-5 py-3">
                      <p className="font-medium text-gray-900 dark:text-white">{r.empresa_nombre}</p>
                      <p className="text-xs text-gray-600 dark:text-gray-400">{r.codigo_bbv}</p>
                    </td>
                    <td className="px-5 py-3 text-gray-800 dark:text-gray-200">{r.gestion}-T{r.trimestre ?? '—'}</td>
                    <td className="px-5 py-3">
                      {r.estado_procesamiento === 'REVISION' ? (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-bold text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">En revisión</span>
                      ) : (
                        <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">Procesado</span>
                      )}
                    </td>
                    <td className="px-5 py-3">
                      <div className="flex flex-wrap gap-1">
                        {r.tipos_hallazgo.map((t) => (
                          <span key={t} className="rounded bg-gray-100 px-1.5 py-0.5 text-xs text-gray-800 dark:bg-gray-800 dark:text-gray-200">
                            {ETIQUETA_HALLAZGO[t] ?? t}
                          </span>
                        ))}
                        {r.tipos_hallazgo.length === 0 && <span className="text-xs text-gray-600 dark:text-gray-400">—</span>}
                      </div>
                    </td>
                    <td className="max-w-md px-5 py-3 text-xs text-gray-700 dark:text-gray-300">
                      <span className="line-clamp-2">{r.motivo}</span>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link
                        to={`/reportes/${r.id_reporte}/revision`}
                        className="inline-flex rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-brand-700"
                      >
                        {r.estado_procesamiento === 'REVISION' ? 'Revisar' : 'Verificar hallazgos'}
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

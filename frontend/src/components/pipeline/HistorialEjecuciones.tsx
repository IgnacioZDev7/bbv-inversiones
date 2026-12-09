import { Link } from 'react-router';
import type { EjecucionPipeline } from '../../services/apiServices';

const RESULTADO: Record<string, { texto: string; clase: string }> = {
  exitoso: { texto: 'Exitoso', clase: 'bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300' },
  fallido: { texto: 'Fallido', clase: 'bg-red-50 text-red-800 dark:bg-red-500/15 dark:text-red-300' },
  en_proceso: { texto: 'En curso', clase: 'bg-brand-50 text-brand-800 dark:bg-brand-500/15 dark:text-brand-200' },
  pendiente: { texto: 'Pendiente', clase: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200' },
  no_publicado_bbv: {
    texto: 'No publicado por la BBV',
    clase: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200',
  },
};

export const formatoFecha = (fecha: string) =>
  new Date(fecha).toLocaleString('es-BO', { dateStyle: 'short', timeStyle: 'short' });

export const formatoDuracion = (segundos: number | null) => {
  if (segundos === null) return '—';
  if (segundos < 60) return `${segundos.toFixed(1)} s`;
  return `${Math.floor(segundos / 60)} min ${Math.round(segundos % 60)} s`;
};

export default function HistorialEjecuciones({ filas }: { filas: EjecucionPipeline[] }) {
  return (
    <section className="rounded-2xl border border-gray-200 bg-white dark:border-gray-800 dark:bg-white/[0.03]">
      <div className="border-b border-gray-100 px-5 py-4 dark:border-gray-800">
        <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Historial de ejecuciones</h2>
        <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">Últimas 50 cargas, de la más reciente a la más antigua.</p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-gray-50 text-xs uppercase tracking-wide text-gray-600 dark:bg-white/[0.02] dark:text-gray-400">
            <tr>
              <th scope="col" className="px-5 py-3 font-semibold">Fecha</th>
              <th scope="col" className="px-5 py-3 font-semibold">Usuario</th>
              <th scope="col" className="px-5 py-3 font-semibold">Empresa</th>
              <th scope="col" className="px-5 py-3 font-semibold">Periodo</th>
              <th scope="col" className="px-5 py-3 font-semibold">Resultado</th>
              <th scope="col" className="px-5 py-3 text-right font-semibold">Duración</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
            {filas.length === 0 && (
              <tr>
                <td colSpan={6} className="px-5 py-8 text-center text-gray-600 dark:text-gray-400">
                  Todavía no hay ejecuciones registradas.
                </td>
              </tr>
            )}
            {filas.map((f) => {
              // Falló porque la BBV nunca publicó el PDF: no es una falla del pipeline.
              const noPublicadoBbv =
                f.resultado === 'fallido' && f.estado_reporte === 'ERROR' && f.diagnostico_error === 'NO_PUBLICADO_BBV';
              const resultado = noPublicadoBbv
                ? RESULTADO.no_publicado_bbv
                : (RESULTADO[f.resultado] ?? RESULTADO.pendiente);
              const enRevision = f.estado_reporte === 'REVISION';
              return (
                <tr key={f.id} className="text-gray-800 dark:text-gray-200">
                  <td className="whitespace-nowrap px-5 py-3">{formatoFecha(f.fecha)}</td>
                  <td className="px-5 py-3">{f.usuario}</td>
                  <td className="px-5 py-3" title={f.empresa_nombre ?? undefined}>
                    {f.id_empresa ? (
                      <Link to={`/company/${f.id_empresa}`} className="font-medium text-brand-700 hover:underline dark:text-brand-200">
                        {f.empresa}
                      </Link>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td className="whitespace-nowrap px-5 py-3">{f.periodo ?? '—'}</td>
                  <td className="px-5 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${resultado.clase}`} title={f.mensaje_error ?? undefined}>
                        {resultado.texto}
                      </span>
                      {enRevision && f.id_reporte && (
                        <Link to={`/reportes/${f.id_reporte}/revision`} className="text-xs font-semibold text-amber-800 hover:underline dark:text-amber-300">
                          En revisión · Revisar
                        </Link>
                      )}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-5 py-3 text-right tabular-nums">{formatoDuracion(f.duracion_segundos)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

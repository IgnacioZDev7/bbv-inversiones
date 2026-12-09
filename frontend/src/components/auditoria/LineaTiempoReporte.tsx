import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { getLineaTiempoReporte } from '../../services/apiServices';
import { ETIQUETA_HALLAZGO, type LineaTiempoReporte as Linea } from '../../types/revision';
import { IconoEtapa } from '../pipeline/ProgresoEjecucion';
import type { EstadoPeriodoEjecucion } from '../../services/apiServices';
import { formatoFechaHora, formatoNumero } from '../../utils/formatoBolivia';
import { mensajeErrorApi } from '../../utils/erroresApi';

const ETIQUETA_DECISION: Record<string, string> = {
  CONFIRMAR: 'Confirmó',
  EDITAR: 'Editó',
  APLICAR_SIGNO: 'Aplicó el signo sugerido',
  DESCARTAR: 'Descartó',
  AGREGAR: 'Agregó',
  APROBAR: 'Aprobó el periodo',
  RECHAZAR: 'Rechazó el periodo',
};

const ETIQUETA_ACCION: Record<string, string> = {
  ALTA: 'Alta del reporte',
  MODIFICACION: 'Modificación del reporte',
  BAJA: 'Baja',
  REVISION: 'Revisión',
  PROCESO: 'Proceso',
  CONSULTA: 'Consulta',
};

const duracion = (ms: number | null) => (ms === null ? '—' : ms < 1000 ? `${ms} ms` : `${formatoNumero(ms / 1000, 1)} s`);
const valor = (v: number | string | null) => (v === null || v === undefined ? '—' : typeof v === 'number' ? formatoNumero(v, 2) : v);

/** Detalle de auditoría de un reporte: etapas con duración, hallazgos y decisiones de la bitácora. */
export default function LineaTiempoReporte({ idReporte, alCerrar }: { idReporte: number; alCerrar: () => void }) {
  const [linea, setLinea] = useState<Linea | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getLineaTiempoReporte(idReporte)
      .then(setLinea)
      .catch((e) => setError(mensajeErrorApi(e, 'No se pudo cargar el detalle del reporte.')));
  }, [idReporte]);

  useEffect(() => {
    const alPresionar = (e: KeyboardEvent) => e.key === 'Escape' && alCerrar();
    window.addEventListener('keydown', alPresionar);
    return () => window.removeEventListener('keydown', alPresionar);
  }, [alCerrar]);

  return (
    <div className="fixed inset-0 z-[100000] flex justify-end bg-gray-900/50 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="titulo-linea" onClick={alCerrar}>
      <div className="h-full w-full max-w-2xl overflow-y-auto bg-white p-6 shadow-xl dark:bg-gray-900" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="titulo-linea" className="text-lg font-bold text-gray-900 dark:text-white">
              {linea ? `${linea.empresa} · ${linea.gestion}-T${linea.trimestre ?? '—'}` : 'Detalle del reporte'}
            </h2>
            {linea && (
              <p className="text-sm text-gray-700 dark:text-gray-300">
                Reporte n.º {linea.id_reporte} · Estado: {linea.estado_procesamiento}
              </p>
            )}
          </div>
          <button type="button" onClick={alCerrar} className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-semibold text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5">
            Cerrar
          </button>
        </div>

        {error && <p className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-900/30 dark:text-red-300">{error}</p>}
        {!linea && !error && <div className="mt-6 h-64 animate-pulse rounded-2xl bg-gray-100 motion-reduce:animate-none dark:bg-gray-800" />}

        {linea && (
          <div className="mt-6 space-y-6">
            <section>
              <h3 className="text-sm font-bold text-gray-900 dark:text-white">Etapas del procesamiento</h3>
              {linea.ejecucion ? (
                <>
                  <p className="mt-1 text-xs text-gray-700 dark:text-gray-300">
                    Ejecución n.º {linea.ejecucion.id_ejecucion} · {formatoFechaHora(linea.ejecucion.fecha_inicio)} · {linea.ejecucion.usuario ?? 'sistema'}
                    {linea.ejecucion.aprobado_por_regla && ' · aprobado por regla'}
                  </p>
                  <ol className="mt-3 space-y-2">
                    {linea.ejecucion.etapas.map((etapa) => (
                      <li key={etapa.clave} className="flex items-start gap-3 rounded-xl border border-gray-200 px-3 py-2 dark:border-gray-800">
                        <span className="mt-0.5">
                          <IconoEtapa estado={etapa.estado as EstadoPeriodoEjecucion} />
                        </span>
                        <span className="flex-1 text-sm text-gray-900 dark:text-gray-100">{etapa.nombre}</span>
                        <span className="text-xs tabular-nums text-gray-700 dark:text-gray-300">{duracion(etapa.duracion_ms)}</span>
                        {etapa.error && <span className="basis-full text-xs text-red-700 dark:text-red-300">{etapa.error}</span>}
                      </li>
                    ))}
                  </ol>
                </>
              ) : (
                <p className="mt-1 text-sm text-gray-700 dark:text-gray-300">
                  Cargado antes del seguimiento por etapas: no hay duraciones registradas.
                  {linea.mensaje_error && <span className="block text-red-700 dark:text-red-300">{linea.mensaje_error}</span>}
                </p>
              )}
            </section>

            <section>
              <h3 className="text-sm font-bold text-gray-900 dark:text-white">Hallazgos ({linea.hallazgos.length})</h3>
              {linea.hallazgos.length === 0 ? (
                <p className="mt-1 text-sm text-gray-700 dark:text-gray-300">Sin hallazgos de la validación contable.</p>
              ) : (
                <ul className="mt-2 space-y-1 text-sm text-gray-800 dark:text-gray-200">
                  {linea.hallazgos.map((h, i) => (
                    <li key={i}>
                      <span className="font-semibold">{ETIQUETA_HALLAZGO[h.tipo] ?? h.tipo}:</span> {h.detalle}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section>
              <h3 className="text-sm font-bold text-gray-900 dark:text-white">Línea de tiempo ({linea.eventos.length})</h3>
              <ol className="relative mt-3 space-y-4 border-l-2 border-gray-200 pl-5 dark:border-gray-700">
                {linea.eventos.map((e) => (
                  <li key={e.id} className="relative">
                    <span
                      aria-hidden="true"
                      className={`absolute -left-[27px] top-1 h-3 w-3 rounded-full ring-4 ring-white dark:ring-gray-900 ${
                        e.decision === 'RECHAZAR' ? 'bg-red-600' : e.decision === 'APROBAR' ? 'bg-emerald-600' : e.decision ? 'bg-brand-600' : 'bg-gray-400'
                      }`}
                    />
                    <p className="text-xs text-gray-700 dark:text-gray-300">
                      {formatoFechaHora(e.fecha, { conSegundos: true })} · {e.usuario ?? 'sistema'}
                    </p>
                    <p className="text-sm font-semibold text-gray-900 dark:text-white">
                      {e.decision ? ETIQUETA_DECISION[e.decision] ?? e.decision : ETIQUETA_ACCION[e.accion] ?? e.accion}
                      {e.cuenta && <span className="font-normal"> · {e.cuenta}</span>}
                    </p>
                    {e.decision && !['APROBAR', 'RECHAZAR'].includes(e.decision) && (
                      <p className="font-mono text-xs text-gray-800 dark:text-gray-200">
                        {valor(e.valor_anterior)} → {e.decision === 'DESCARTAR' ? 'descartada' : valor(e.valor_nuevo)}
                      </p>
                    )}
                    {e.motivo && <p className="text-xs text-red-800 dark:text-red-300">Motivo: {e.motivo}</p>}
                    {!e.decision && e.descripcion && <p className="text-xs text-gray-700 dark:text-gray-300">{e.descripcion}</p>}
                  </li>
                ))}
                {linea.eventos.length === 0 && <li className="text-sm text-gray-700 dark:text-gray-300">Sin eventos en la bitácora.</li>}
              </ol>
            </section>

            {(linea.estado_procesamiento === 'PROCESADO' || linea.estado_procesamiento === 'REVISION') && (
              <Link
                to={linea.estado_procesamiento === 'REVISION' ? `/reportes/${linea.id_reporte}/revision` : `/reportes/${linea.id_reporte}/revision?modo=lectura`}
                className="inline-flex rounded-lg bg-brand-600 px-4 py-2 text-sm font-bold text-white hover:bg-brand-700"
              >
                {linea.estado_procesamiento === 'REVISION' ? 'Revisar' : 'Ver extracción'}
              </Link>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router';
import EtiquetaRol from '../../components/common/EtiquetaRol';
import { useAuth } from '../../context/AuthContext';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import {
  aceptarRevision,
  aplicarSugerenciaRevision,
  corregirRevision,
  getDetalleRevision,
  getPdfReporte,
  rechazarRevision,
} from '../../services/apiServices';
import {
  CAMPOS_TOTALES,
  ETIQUETA_HALLAZGO,
  ETIQUETA_RESULTADO_REVISION,
  ETIQUETA_TOTAL,
} from '../../types/revision';
import type { CampoTotal, DetalleRevision } from '../../types/revision';
import { formatoNumero, formatoFechaHora } from '../../utils/formatoBolivia';
import { mensajeErrorApi } from '../../utils/erroresApi';

type Accion = 'aceptar' | 'corregir' | 'sugerencia' | 'rechazar';

const TEXTO_ACCION: Record<Accion, { titulo: string; boton: string; pide: string; obligatorio: boolean; peligro?: boolean }> = {
  aceptar: { titulo: 'Aceptar el reporte tal como está', boton: 'Aceptar', pide: 'Comentario (opcional)', obligatorio: false },
  corregir: { titulo: 'Guardar las correcciones y aceptar', boton: 'Guardar y aceptar', pide: 'Motivo de la corrección', obligatorio: true },
  sugerencia: { titulo: 'Aplicar la sugerencia de signo', boton: 'Aplicar y aceptar', pide: 'Comentario (opcional)', obligatorio: false },
  rechazar: { titulo: 'Rechazar el reporte', boton: 'Rechazar', pide: 'Motivo del rechazo', obligatorio: true, peligro: true },
};

const numero = (v: number | null | undefined) => (v === null || v === undefined ? '—' : formatoNumero(v, 2));

function ModalAccion({ accion, resumen, alCerrar, alConfirmar }: {
  accion: Accion;
  resumen: React.ReactNode;
  alCerrar: () => void;
  alConfirmar: (texto: string) => Promise<void>;
}) {
  const [texto, setTexto] = useState('');
  const [enviando, setEnviando] = useState(false);
  const config = TEXTO_ACCION[accion];
  const puedeEnviar = !enviando && (!config.obligatorio || texto.trim().length > 0);

  return (
    <div className="fixed inset-0 z-[100000] flex items-center justify-center bg-gray-900/50 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="titulo-accion">
      <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl dark:bg-gray-800">
        <h2 id="titulo-accion" className="text-lg font-bold text-gray-900 dark:text-white">{config.titulo}</h2>
        <div className="mt-3 text-sm text-gray-700 dark:text-gray-300">{resumen}</div>
        <label className="mt-4 block text-sm font-medium text-gray-800 dark:text-gray-200">
          {config.pide}
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            rows={3}
            maxLength={1000}
            className="mt-1.5 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
          />
        </label>
        <p className="mt-2 text-xs text-gray-600 dark:text-gray-400">La acción queda en la bitácora con los valores anterior y nuevo.</p>
        <div className="mt-5 flex justify-end gap-3">
          <button type="button" onClick={alCerrar} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-gray-700">
            Cancelar
          </button>
          <button
            type="button"
            disabled={!puedeEnviar}
            onClick={async () => {
              setEnviando(true);
              try {
                await alConfirmar(texto.trim());
              } finally {
                setEnviando(false);
              }
            }}
            className={`rounded-lg px-4 py-2 text-sm font-bold text-white disabled:opacity-60 ${config.peligro ? 'bg-red-600 hover:bg-red-700' : 'bg-brand-600 hover:bg-brand-700'}`}
          >
            {enviando ? 'Guardando…' : config.boton}
          </button>
        </div>
      </div>
    </div>
  );
}

function VisorPdf({ idReporte, tienePdf, urlOrigen }: { idReporte: number; tienePdf: boolean; urlOrigen: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [fallo, setFallo] = useState(false);

  useEffect(() => {
    if (!tienePdf) return;
    let actual: string | null = null;
    getPdfReporte(idReporte)
      .then((blob) => {
        actual = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
        setUrl(actual);
      })
      .catch(() => setFallo(true));
    return () => {
      if (actual) URL.revokeObjectURL(actual);
    };
  }, [idReporte, tienePdf]);

  if (!tienePdf || fallo) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center text-sm text-gray-700 dark:text-gray-300">
        <p>El PDF descargado no está disponible en el servidor.</p>
        {urlOrigen && (
          <a href={urlOrigen} target="_blank" rel="noopener noreferrer" className="font-semibold text-brand-700 underline dark:text-brand-300">
            Abrir el PDF en el sitio de la BBV
          </a>
        )}
      </div>
    );
  }
  if (!url) return <div className="h-full animate-pulse bg-gray-100 dark:bg-gray-800" />;
  return <iframe src={url} title="PDF original del reporte" className="h-full w-full border-0" />;
}

export default function RevisionReporte() {
  const { id } = useParams();
  const idReporte = Number(id);
  const { user } = useAuth();
  const { notify } = useUIFeedback();
  const [detalle, setDetalle] = useState<DetalleRevision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const [totalesEditados, setTotalesEditados] = useState<Partial<Record<CampoTotal, string>>>({});
  const [cuentasEditadas, setCuentasEditadas] = useState<Record<number, string>>({});
  const [accion, setAccion] = useState<Accion | null>(null);

  const puedeEditar = user?.role === 'Administrador' || user?.role === 'Analista';

  useEffect(() => {
    getDetalleRevision(idReporte)
      .then(setDetalle)
      .catch((e) => setError(mensajeErrorApi(e, 'No se pudo cargar el reporte.')));
  }, [idReporte]);

  const reiniciarEdicion = () => {
    setEditando(false);
    setTotalesEditados({});
    setCuentasEditadas({});
  };

  // Ecuación con los valores editados, para validar antes de enviar.
  const vistaPrevia = useMemo(() => {
    if (!detalle) return null;
    const valor = (campo: CampoTotal) => {
      const editado = totalesEditados[campo];
      return editado !== undefined && editado !== '' ? Number(editado) : detalle.totales[campo];
    };
    const activo = valor('total_activo');
    const pasivo = valor('total_pasivo');
    const patrimonio = valor('total_patrimonio');
    if ([activo, pasivo, patrimonio].some((v) => v === null || Number.isNaN(v))) return null;
    const diferencia = (activo as number) - ((pasivo as number) + (patrimonio as number));
    return { diferencia, cuadra: Math.abs(diferencia) <= detalle.ecuacion.tolerancia };
  }, [detalle, totalesEditados]);

  const hayValoresInvalidos =
    Object.values(totalesEditados).some((v) => v !== '' && v !== undefined && Number.isNaN(Number(v))) ||
    Object.values(cuentasEditadas).some((v) => v === '' || Number.isNaN(Number(v)));

  const ejecutar = async (texto: string) => {
    if (!detalle || !accion) return;
    try {
      let nuevo: DetalleRevision;
      if (accion === 'aceptar') nuevo = await aceptarRevision(idReporte, texto);
      else if (accion === 'sugerencia') nuevo = await aplicarSugerenciaRevision(idReporte, 0, texto);
      else if (accion === 'rechazar') nuevo = await rechazarRevision(idReporte, texto);
      else {
        const totales = Object.fromEntries(
          Object.entries(totalesEditados).filter(([, v]) => v !== '' && v !== undefined).map(([k, v]) => [k, Number(v)]),
        ) as Partial<Record<CampoTotal, number>>;
        const cuentas = Object.entries(cuentasEditadas).map(([idCuenta, v]) => ({ id_cuenta: Number(idCuenta), valor: Number(v) }));
        nuevo = await corregirRevision(idReporte, { totales, cuentas, comentario: texto });
      }
      setDetalle(nuevo);
      reiniciarEdicion();
      setAccion(null);
      notify(accion === 'rechazar' ? 'Reporte rechazado: no se usará.' : 'Reporte validado y guardado.', accion === 'rechazar' ? 'warning' : 'success');
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudo completar la acción.'), 'error');
    }
  };

  if (error) {
    return <div className="m-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-800 dark:bg-red-900/30 dark:text-red-300">{error}</div>;
  }
  if (!detalle) return <div className="p-10 text-gray-600 dark:text-gray-400">Cargando reporte…</div>;

  const revisado = detalle.revision.resultado;
  const sugerencia = detalle.sugerencias[0];

  return (
    <div className="space-y-4 p-4 sm:p-6">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <EtiquetaRol modulo="Revisión" />
          <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">
            {detalle.empresa.nombre} · {detalle.gestion}-T{detalle.trimestre ?? '—'}
          </h1>
          <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
            {detalle.empresa.codigo_bbv} · Valores en {detalle.unidad === 'MILES_BS' ? 'miles de bolivianos' : 'la unidad del PDF'}
          </p>
        </div>
        <Link to="/reportes/revision" className="text-sm font-semibold text-brand-700 hover:underline dark:text-brand-300">
          ← Volver a la cola de revisión
        </Link>
      </div>

      {revisado && (
        <div className="rounded-xl border border-gray-200 bg-gray-50 px-4 py-3 text-sm text-gray-800 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200">
          <strong>{ETIQUETA_RESULTADO_REVISION[revisado]}</strong> por {detalle.revision.revisado_por ?? '—'}
          {detalle.revision.revisado_en && ` el ${formatoFechaHora(detalle.revision.revisado_en)}`}
          {detalle.revision.comentario && <> · «{detalle.revision.comentario}»</>}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {/* Izquierda: PDF original */}
        <section className="h-[75vh] overflow-hidden rounded-2xl border border-gray-200 bg-white dark:border-gray-800 dark:bg-gray-900" aria-label="PDF original">
          <VisorPdf idReporte={idReporte} tienePdf={detalle.tiene_pdf} urlOrigen={detalle.url_pdf} />
        </section>

        {/* Derecha: datos extraídos */}
        <section className="h-[75vh] space-y-4 overflow-y-auto pr-1" aria-label="Datos extraídos">
          <div className={`rounded-2xl border p-4 ${detalle.ecuacion.cuadra ? 'border-emerald-300 bg-emerald-50 dark:border-emerald-700 dark:bg-emerald-500/10' : 'border-red-300 bg-red-50 dark:border-red-700 dark:bg-red-500/10'}`}>
            <p className={`text-sm font-bold ${detalle.ecuacion.cuadra ? 'text-emerald-800 dark:text-emerald-300' : 'text-red-800 dark:text-red-300'}`}>
              {detalle.ecuacion.cuadra ? 'La ecuación contable cuadra' : 'La ecuación contable no cuadra'}
            </p>
            <p className="mt-1 font-mono text-sm text-gray-800 dark:text-gray-200">
              Activo {numero(detalle.ecuacion.activo)} − (Pasivo {numero(detalle.ecuacion.pasivo)} + Patrimonio {numero(detalle.ecuacion.patrimonio)}) = {numero(detalle.ecuacion.diferencia)}
            </p>
            <p className="text-xs text-gray-700 dark:text-gray-300">Tolerancia por redondeo: ±{detalle.ecuacion.tolerancia}</p>
          </div>

          {(detalle.hallazgos.length > 0 || detalle.observaciones.length > 0) && (
            <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-700 dark:bg-amber-500/10">
              <h2 className="text-sm font-bold text-amber-900 dark:text-amber-200">Hallazgos</h2>
              <ul className="mt-2 space-y-1.5 text-sm text-gray-800 dark:text-gray-200">
                {detalle.hallazgos.map((h, i) => (
                  <li key={`h-${i}`}>
                    <span className="font-semibold">{ETIQUETA_HALLAZGO[h.tipo] ?? h.tipo}:</span> {h.detalle}
                  </li>
                ))}
                {detalle.observaciones.map((o, i) => (
                  <li key={`o-${i}`} className="text-gray-700 dark:text-gray-300">{o}</li>
                ))}
              </ul>
            </div>
          )}

          {sugerencia && (
            <div className="rounded-2xl border border-brand-300 bg-brand-50 p-4 dark:border-brand-700 dark:bg-brand-500/10">
              <h2 className="text-sm font-bold text-brand-900 dark:text-brand-100">Signo dudoso: sugerencia del sistema</h2>
              <p className="mt-1 text-sm text-gray-800 dark:text-gray-200">{sugerencia.descripcion}</p>
              {puedeEditar && !editando && (
                <button type="button" onClick={() => setAccion('sugerencia')} className="mt-3 rounded-lg bg-brand-600 px-3 py-1.5 text-sm font-bold text-white hover:bg-brand-700">
                  Aceptar la sugerencia
                </button>
              )}
            </div>
          )}

          <div className="rounded-2xl border border-gray-200 bg-white dark:border-gray-800 dark:bg-white/[0.03]">
            <h2 className="border-b border-gray-200 px-4 py-3 text-sm font-bold text-gray-900 dark:border-gray-800 dark:text-white">Totales</h2>
            <table className="w-full text-sm">
              <tbody className="divide-y divide-gray-200 dark:divide-gray-800">
                {CAMPOS_TOTALES.map((campo) => {
                  const valor = detalle.totales[campo];
                  const negativo = valor !== null && valor < 0;
                  return (
                    <tr key={campo}>
                      <td className={`px-4 py-2 text-gray-800 dark:text-gray-200 ${campo.startsWith('total_activo') && campo === 'total_activo' ? 'font-semibold' : ''}`}>{ETIQUETA_TOTAL[campo]}</td>
                      <td className="px-4 py-2 text-right">
                        {editando ? (
                          <input
                            inputMode="decimal"
                            aria-label={ETIQUETA_TOTAL[campo]}
                            defaultValue={valor ?? ''}
                            onChange={(e) => setTotalesEditados((p) => ({ ...p, [campo]: e.target.value.replace(',', '.') }))}
                            className="w-40 rounded border border-gray-300 bg-white px-2 py-1 text-right font-mono text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-white"
                          />
                        ) : (
                          <span className={`font-mono ${negativo ? 'font-bold text-red-700 dark:text-red-400' : 'text-gray-900 dark:text-white'}`}>{numero(valor)}</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {editando && vistaPrevia && (
              <p className={`px-4 py-2 text-xs font-semibold ${vistaPrevia.cuadra ? 'text-emerald-800 dark:text-emerald-300' : 'text-red-800 dark:text-red-300'}`}>
                Con los cambios: diferencia = {numero(vistaPrevia.diferencia)} {vistaPrevia.cuadra ? '(cuadra)' : '(no cuadra)'}
              </p>
            )}
          </div>

          <div className="rounded-2xl border border-gray-200 bg-white dark:border-gray-800 dark:bg-white/[0.03]">
            <h2 className="border-b border-gray-200 px-4 py-3 text-sm font-bold text-gray-900 dark:border-gray-800 dark:text-white">
              Cuentas extraídas ({detalle.cuentas.length})
            </h2>
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-xs text-gray-700 dark:bg-gray-900/50 dark:text-gray-300">
                <tr>
                  <th className="px-4 py-2 text-left font-semibold">Código</th>
                  <th className="px-4 py-2 text-left font-semibold">Cuenta</th>
                  <th className="px-4 py-2 text-right font-semibold">Valor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-200 dark:divide-gray-800">
                {detalle.cuentas.map((c) => {
                  const activoNegativo = c.codigo.startsWith('1') && c.valor < 0;
                  return (
                    <tr key={c.id_cuenta} className={activoNegativo ? 'bg-red-50 dark:bg-red-500/10' : ''}>
                      <td className="px-4 py-1.5 font-mono text-xs text-gray-700 dark:text-gray-300">{c.codigo}</td>
                      <td className="px-4 py-1.5 text-gray-800 dark:text-gray-200">{c.nombre}</td>
                      <td className="px-4 py-1.5 text-right">
                        {editando ? (
                          <input
                            inputMode="decimal"
                            aria-label={`Valor de ${c.nombre}`}
                            defaultValue={c.valor}
                            onChange={(e) => setCuentasEditadas((p) => ({ ...p, [c.id_cuenta]: e.target.value.replace(',', '.') }))}
                            className="w-36 rounded border border-gray-300 bg-white px-2 py-0.5 text-right font-mono text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-white"
                          />
                        ) : (
                          <span className={`font-mono ${c.valor < 0 ? 'text-red-700 dark:text-red-400' : 'text-gray-900 dark:text-white'}`}>{numero(c.valor)}</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {puedeEditar && (
        <div className="sticky bottom-0 z-10 flex flex-wrap justify-end gap-3 rounded-2xl border border-gray-200 bg-white/95 p-4 shadow-theme-lg backdrop-blur dark:border-gray-800 dark:bg-gray-900/95">
          {editando ? (
            <>
              <button type="button" onClick={reiniciarEdicion} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-800 dark:border-gray-600 dark:text-gray-200">
                Descartar cambios
              </button>
              <button
                type="button"
                disabled={hayValoresInvalidos || (Object.keys(totalesEditados).length === 0 && Object.keys(cuentasEditadas).length === 0) || (vistaPrevia !== null && !vistaPrevia.cuadra)}
                onClick={() => setAccion('corregir')}
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-bold text-white hover:bg-brand-700 disabled:opacity-60"
                title={vistaPrevia && !vistaPrevia.cuadra ? 'La ecuación contable debe cuadrar' : undefined}
              >
                Guardar y aceptar
              </button>
            </>
          ) : (
            <>
              <button type="button" onClick={() => setAccion('rechazar')} className="rounded-lg border border-red-300 px-4 py-2 text-sm font-bold text-red-700 hover:bg-red-50 dark:border-red-700 dark:text-red-300 dark:hover:bg-red-500/10">
                Rechazar (no usar)
              </button>
              <button type="button" onClick={() => setEditando(true)} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-bold text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5">
                Editar valores
              </button>
              <button
                type="button"
                onClick={() => setAccion('aceptar')}
                disabled={!detalle.ecuacion.cuadra}
                title={detalle.ecuacion.cuadra ? undefined : 'Corrige los valores, aplica la sugerencia o rechaza el reporte'}
                className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-bold text-white hover:bg-emerald-800 disabled:opacity-60"
              >
                Aceptar tal como está
              </button>
            </>
          )}
        </div>
      )}

      {accion && (
        <ModalAccion
          accion={accion}
          alCerrar={() => setAccion(null)}
          alConfirmar={ejecutar}
          resumen={
            accion === 'corregir'
              ? `${Object.keys(totalesEditados).length} totales y ${Object.keys(cuentasEditadas).length} cuentas modificadas. El reporte quedará procesado y se recalcularán sus indicadores.`
              : accion === 'rechazar'
                ? 'El reporte quedará en estado Error y no se usará en indicadores, gráficos ni en el entrenamiento.'
                : accion === 'sugerencia'
                  ? sugerencia?.descripcion
                  : 'Se confirman los valores extraídos y se recalculan los indicadores.'
          }
        />
      )}
    </div>
  );
}

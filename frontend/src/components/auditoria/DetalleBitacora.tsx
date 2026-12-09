import { useEffect, useId, useRef, type ReactNode } from 'react';
import Badge from '../ui/badge/Badge';
import { Cargando, MensajeInfo } from '../proyeccion/ui';
import { tabla as estilos } from '../proyeccion/estilosTabla';
import { useConsulta } from '../../hooks/useConsulta';
import { getEntradaBitacora } from '../../services/apiServices';
import { formatoFechaHora } from '../../utils/formatoBolivia';
import type { DetalleBitacora as Detalle } from '../../types/auditoria';
import { COLOR_ACCION, nombreAutor } from './etiquetas';

interface DetalleBitacoraProps {
  /** Evento a mostrar; null = diálogo cerrado. */
  idEntrada: number | null;
  onCerrar: () => void;
}

function Valor({ valor }: { valor: unknown }) {
  if (valor === null || valor === undefined || valor === '') {
    return <span className="italic text-gray-400">—</span>;
  }
  if (typeof valor === 'object') {
    return (
      <pre className="max-h-48 max-w-md overflow-auto whitespace-pre-wrap break-words rounded-lg bg-gray-50 p-2 font-mono text-xs dark:bg-white/[0.03]">
        {JSON.stringify(valor, null, 2)}
      </pre>
    );
  }
  return <span className="whitespace-pre-wrap break-words">{String(valor)}</span>;
}

function Dato({ etiqueta, children }: { etiqueta: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">{etiqueta}</dt>
      <dd className="mt-0.5 break-words text-sm text-gray-800 dark:text-white/90">{children}</dd>
    </div>
  );
}

function Contenido({ detalle }: { detalle: Detalle }) {
  return (
    <>
      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Dato etiqueta="Fecha y hora">
          <time dateTime={detalle.fecha}>{formatoFechaHora(detalle.fecha, { conSegundos: true })}</time>
        </Dato>
        <Dato etiqueta="Usuario">{nombreAutor(detalle.usuario_nombre, detalle.usuario)}</Dato>
        <Dato etiqueta="Rol">{detalle.rol || '—'}</Dato>
        <Dato etiqueta="Módulo">{detalle.modulo_display}</Dato>
        <Dato etiqueta="Acción">
          <Badge size="sm" color={COLOR_ACCION[detalle.accion] ?? 'light'}>{detalle.accion_display}</Badge>
        </Dato>
        <Dato etiqueta="Origen">{detalle.origen_display}</Dato>
        <Dato etiqueta="Tabla"><span className="font-mono text-xs">{detalle.tabla}</span></Dato>
        <Dato etiqueta="Registro">{detalle.id_registro || '—'}</Dato>
        <Dato etiqueta="IP"><span className="font-mono text-xs">{detalle.ip || '—'}</span></Dato>
        <Dato etiqueta="Agente de usuario">
          <span className="text-xs">{detalle.user_agent || '—'}</span>
        </Dato>
      </dl>

      {detalle.descripcion && (
        <p className="mt-4 rounded-xl bg-gray-50 p-3 text-sm text-gray-700 dark:bg-white/[0.03] dark:text-gray-300">
          {detalle.descripcion}
        </p>
      )}

      <h2 className="mb-2 mt-6 text-sm font-bold uppercase tracking-wider text-gray-900 dark:text-white">
        Cambios
      </h2>
      {detalle.cambios.length === 0 ? (
        <MensajeInfo>Este evento no registra valores de campos.</MensajeInfo>
      ) : (
        <div className={estilos.contenedor}>
          <table className={estilos.tabla}>
            <thead className={estilos.thead}>
              <tr>
                <th scope="col" className={estilos.th}>Campo</th>
                <th scope="col" className={estilos.th}>Valor anterior</th>
                <th scope="col" className={estilos.th}>Valor nuevo</th>
              </tr>
            </thead>
            <tbody>
              {detalle.cambios.map((cambio) => (
                <tr key={cambio.campo} className={`${estilos.fila} align-top`}>
                  <th scope="row" className={`${estilos.td} text-left font-mono text-xs font-semibold`}>
                    {cambio.campo}
                  </th>
                  <td className="px-3 py-2.5 text-red-700 dark:text-red-300">
                    <Valor valor={cambio.anterior} />
                  </td>
                  <td className="px-3 py-2.5 text-emerald-700 dark:text-emerald-300">
                    <Valor valor={cambio.nuevo} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

/** Diálogo modal nativo con los datos del evento y la tabla campo | anterior | nuevo. */
export default function DetalleBitacora({ idEntrada, onCerrar }: DetalleBitacoraProps) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const idTitulo = useId();
  const { datos, cargando, error, recargar } = useConsulta<Detalle>(
    idEntrada === null ? null : () => getEntradaBitacora(idEntrada),
    [idEntrada],
  );

  useEffect(() => {
    const elemento = dialogo.current;
    if (!elemento) return;
    if (idEntrada !== null && !elemento.open) elemento.showModal();
    if (idEntrada === null && elemento.open) elemento.close();
  }, [idEntrada]);

  return (
    <dialog
      ref={dialogo}
      aria-labelledby={idTitulo}
      onClose={onCerrar}
      // Cierre al hacer clic fuera donde el navegador lo soporta; Esc funciona siempre.
      {...({ closedby: 'any' } as Record<string, string>)}
      className="m-auto w-[min(64rem,calc(100vw-2rem))] max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-2xl border border-gray-200 bg-white p-0 text-gray-800 shadow-xl dark:border-gray-800 dark:bg-gray-900 dark:text-white/90"
    >
      <div className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-gray-200 bg-white px-5 py-4 dark:border-gray-800 dark:bg-gray-900">
        <h1 id={idTitulo} className="text-lg font-bold text-gray-900 dark:text-white">
          Evento de auditoría{idEntrada !== null ? ` #${idEntrada}` : ''}
        </h1>
        <form method="dialog">
          <button
            type="submit"
            autoFocus
            className="rounded-lg border border-gray-200 px-3 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-white/[0.05]"
          >
            Cerrar
          </button>
        </form>
      </div>
      <div className="p-5">
        {cargando && <Cargando texto="Cargando el evento…" alto="h-40" />}
        {error && (
          <MensajeInfo tono="error">
            {error}{' '}
            <button type="button" onClick={recargar} className="font-semibold underline">Reintentar</button>
          </MensajeInfo>
        )}
        {datos && <Contenido detalle={datos} />}
      </div>
    </dialog>
  );
}

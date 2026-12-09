import { useEffect, useId, useRef } from 'react';
import { Cargando, MensajeInfo } from '../proyeccion/ui';
import { useConsulta } from '../../hooks/useConsulta';
import { getDetalleRespaldo, type DetalleRespaldo as Detalle } from '../../services/apiServices';
import { formatBytes } from '../../utils/fileDownload';
import { formatoFechaHora } from '../../utils/formatoBolivia';

export const ETIQUETA_MODULO_RESPALDO: Record<string, string> = {
  usuarios_roles: 'Usuarios y roles',
  empresas_sectores: 'Empresas y sectores',
  reportes: 'Reportes',
  indicadores: 'Indicadores',
  bitacora: 'Bitácora',
  otros: 'Otros datos del sistema',
};

const ETIQUETA_TABLA: Record<string, string> = {
  'accounts.genero': 'Géneros',
  'auth.group': 'Roles',
  'accounts.usuario': 'Usuarios',
  'accounts.perfilusuario': 'Perfiles de usuario',
  'accounts.direccion': 'Direcciones',
  'financials.sectorempresa': 'Sectores',
  'financials.empresa': 'Empresas',
  'financials.reportefinanciero': 'Reportes financieros',
  'financials.cuentareporte': 'Cuentas de reportes',
  'analytics.catalogoindicador': 'Catálogo de indicadores',
  'analytics.indicadorfinanciero': 'Indicadores financieros',
  'analytics.valorindicador': 'Valores de indicadores',
  'audit.bitacorasistema': 'Bitácora del sistema',
};

/** "sistema" en los metadatos = generado por un comando o tarea programada. */
export const autorRespaldo = (usuario: string) =>
  !usuario ? 'Sin registro' : usuario === 'sistema' ? 'Sistema (automático)' : usuario;

interface Props {
  nombre: string | null;
  onCerrar: () => void;
}

export default function DetalleRespaldo({ nombre, onCerrar }: Props) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const idTitulo = useId();
  const { datos, cargando, error, recargar } = useConsulta<Detalle>(
    nombre === null ? null : () => getDetalleRespaldo(nombre),
    [nombre],
  );

  useEffect(() => {
    const elemento = dialogo.current;
    if (!elemento) return;
    if (nombre !== null && !elemento.open) elemento.showModal();
    if (nombre === null && elemento.open) elemento.close();
  }, [nombre]);

  return (
    <dialog
      ref={dialogo}
      aria-labelledby={idTitulo}
      onClose={onCerrar}
      {...({ closedby: 'any' } as Record<string, string>)}
      className="m-auto w-[min(44rem,calc(100vw-2rem))] max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-2xl border border-gray-200 bg-white p-0 text-gray-800 shadow-xl dark:border-gray-800 dark:bg-gray-900 dark:text-white/90"
    >
      <div className="sticky top-0 z-10 flex items-start justify-between gap-4 border-b border-gray-200 bg-white px-5 py-4 dark:border-gray-800 dark:bg-gray-900">
        <div className="min-w-0">
          <h1 id={idTitulo} className="text-lg font-bold text-gray-900 dark:text-white">Detalle del respaldo</h1>
          <p className="mt-0.5 break-all font-mono text-xs text-gray-600 dark:text-gray-400">{nombre}</p>
        </div>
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
      <div className="space-y-5 p-5">
        {cargando && <Cargando texto="Leyendo el respaldo…" alto="h-32" />}
        {error && (
          <MensajeInfo tono="error">
            {error}{' '}
            <button type="button" onClick={recargar} className="font-semibold underline">Reintentar</button>
          </MensajeInfo>
        )}
        {datos && (
          <>
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ['Generado', datos.fecha ? formatoFechaHora(datos.fecha) : 'Sin fecha'],
                ['Por', autorRespaldo(datos.usuario)],
                ['Registros', datos.registros.toLocaleString('es-BO')],
                ['Tamaño', formatBytes(datos.tamano_bytes)],
              ].map(([etiqueta, valor]) => (
                <div key={etiqueta} className="rounded-xl bg-gray-50 p-3 dark:bg-white/[0.03]">
                  <dt className="text-xs text-gray-600 dark:text-gray-400">{etiqueta}</dt>
                  <dd className="mt-0.5 break-words text-sm font-semibold text-gray-900 dark:text-white">{valor}</dd>
                </div>
              ))}
            </dl>
            {datos.motivo && (
              <p className="text-sm text-gray-700 dark:text-gray-300">Motivo: {datos.motivo}</p>
            )}
            {datos.por_modulo.length === 0 ? (
              <MensajeInfo>El respaldo no contiene registros.</MensajeInfo>
            ) : (
              <div className="space-y-3">
                {datos.por_modulo.map((grupo) => (
                  <section key={grupo.modulo} className="rounded-xl border border-gray-200 dark:border-gray-800">
                    <h2 className="flex items-center justify-between border-b border-gray-200 px-4 py-2.5 text-sm font-semibold text-gray-900 dark:border-gray-800 dark:text-white">
                      {ETIQUETA_MODULO_RESPALDO[grupo.modulo] ?? grupo.modulo}
                      <span className="font-normal text-gray-600 dark:text-gray-400">
                        {grupo.registros.toLocaleString('es-BO')} registros
                      </span>
                    </h2>
                    <table className="w-full text-sm">
                      <caption className="sr-only">Registros por tabla del módulo</caption>
                      <tbody>
                        {grupo.tablas.map((t) => (
                          <tr key={t.tabla} className="border-t border-gray-100 first:border-t-0 dark:border-gray-800">
                            <th scope="row" className="px-4 py-2 text-left font-normal text-gray-700 dark:text-gray-300">
                              {ETIQUETA_TABLA[t.tabla] ?? t.tabla}
                            </th>
                            <td className="px-4 py-2 text-right tabular-nums text-gray-900 dark:text-white">
                              {t.registros.toLocaleString('es-BO')}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </section>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </dialog>
  );
}

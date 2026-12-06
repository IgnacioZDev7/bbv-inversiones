import { useCallback, useState } from 'react';
import PageMeta from '../../components/common/PageMeta';
import FiltrosBitacora from '../../components/auditoria/FiltrosBitacora';
import TablaBitacora from '../../components/auditoria/TablaBitacora';
import DetalleBitacora from '../../components/auditoria/DetalleBitacora';
import { Cargando, MensajeInfo } from '../../components/proyeccion/ui';
import { useConsulta } from '../../hooks/useConsulta';
import { getBitacora, getOpcionesBitacora } from '../../services/apiServices';
import type { FiltrosBitacora as Filtros } from '../../types/auditoria';

const TAMANO_PAGINA = 20;

/**
 * Bitácora de auditoría (Administrador y Auditor): altas, bajas y
 * modificaciones de registros, inicios de sesión, cambios de rol y de
 * contraseña. Contenedor: maneja filtros, página y evento seleccionado.
 */
export default function BitacoraAuditoria() {
  const [filtros, setFiltros] = useState<Filtros>({});
  const [pagina, setPagina] = useState(1);
  const [seleccion, setSeleccion] = useState<number | null>(null);

  const opciones = useConsulta(getOpcionesBitacora, []);
  const listado = useConsulta(
    () => getBitacora({ ...filtros, page: pagina, page_size: TAMANO_PAGINA }),
    [filtros, pagina],
  );

  const aplicarFiltros = useCallback((nuevos: Filtros) => {
    setFiltros(nuevos);
    setPagina(1);
  }, []);
  const cerrarDetalle = useCallback(() => setSeleccion(null), []);

  const total = listado.datos?.count ?? 0;
  const totalPaginas = Math.max(1, Math.ceil(total / TAMANO_PAGINA));

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <PageMeta title="Bitácora de auditoría | BBV Inversiones" description="Registro de cambios y eventos de seguridad" />
      <div>
        <p className="text-xs font-bold uppercase tracking-wide text-emerald-600 dark:text-emerald-400">Auditoría</p>
        <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">Bitácora del sistema</h1>
        <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
          Altas, bajas y modificaciones de registros, inicios de sesión y cambios de rol o de contraseña, con el
          usuario, la fecha, el origen y los valores anterior y nuevo. La bitácora es de solo lectura.
        </p>
      </div>

      <FiltrosBitacora filtros={filtros} opciones={opciones.datos} onAplicar={aplicarFiltros} />

      <section
        aria-labelledby="titulo-eventos"
        aria-busy={listado.cargando}
        className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm sm:p-5 dark:border-gray-800 dark:bg-white/[0.03]"
      >
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 id="titulo-eventos" className="text-sm font-bold uppercase tracking-wider text-gray-900 dark:text-white">
            Eventos
          </h2>
          {listado.datos && (
            <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-semibold text-gray-600 dark:bg-white/5 dark:text-gray-300">
              {total.toLocaleString('es-BO')} {total === 1 ? 'evento' : 'eventos'}
            </span>
          )}
        </div>

        {listado.cargando && <Cargando texto="Cargando la bitácora…" />}
        {listado.error && (
          <MensajeInfo tono="error">
            {listado.error}{' '}
            <button type="button" onClick={listado.recargar} className="font-semibold underline">Reintentar</button>
          </MensajeInfo>
        )}
        {listado.datos && listado.datos.results.length === 0 && (
          <MensajeInfo>No hay eventos que coincidan con los filtros.</MensajeInfo>
        )}
        {listado.datos && listado.datos.results.length > 0 && (
          <TablaBitacora entradas={listado.datos.results} onVerDetalle={setSeleccion} />
        )}

        {listado.datos && total > TAMANO_PAGINA && (
          <nav aria-label="Paginación de la bitácora" className="mt-4 flex items-center justify-between gap-3">
            <span className="text-xs text-gray-500 dark:text-gray-400">
              Página {pagina} de {totalPaginas}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={pagina <= 1 || listado.cargando}
                onClick={() => setPagina((p) => p - 1)}
                className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 transition-colors hover:bg-gray-50 disabled:opacity-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-300"
              >
                Anterior
              </button>
              <button
                type="button"
                disabled={pagina >= totalPaginas || listado.cargando}
                onClick={() => setPagina((p) => p + 1)}
                className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 transition-colors hover:bg-gray-50 disabled:opacity-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-300"
              >
                Siguiente
              </button>
            </div>
          </nav>
        )}
      </section>

      <DetalleBitacora idEntrada={seleccion} onCerrar={cerrarDetalle} />
    </div>
  );
}

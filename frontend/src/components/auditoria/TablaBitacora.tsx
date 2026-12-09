import Badge from '../ui/badge/Badge';
import { tabla as estilos } from '../proyeccion/estilosTabla';
import { formatoFechaHora } from '../../utils/formatoBolivia';
import type { CampoOrdenBitacora, EntradaBitacora, OrdenBitacora } from '../../types/auditoria';
import { COLOR_ACCION, nombreAutor } from './etiquetas';

interface TablaBitacoraProps {
  entradas: EntradaBitacora[];
  orden: OrdenBitacora;
  onOrdenar: (orden: OrdenBitacora) => void;
  onVerDetalle: (id: number) => void;
}

interface EncabezadoOrdenableProps {
  campo: CampoOrdenBitacora;
  etiqueta: string;
  orden: OrdenBitacora;
  onOrdenar: (orden: OrdenBitacora) => void;
}

/** Encabezado que alterna ascendente / descendente; expone el estado con aria-sort. */
function EncabezadoOrdenable({ campo, etiqueta, orden, onOrdenar }: EncabezadoOrdenableProps) {
  const activo = orden === campo || orden === `-${campo}`;
  const descendente = orden === `-${campo}`;
  const siguiente: OrdenBitacora = activo && !descendente ? `-${campo}` : campo;
  return (
    <th
      scope="col"
      className={estilos.th}
      aria-sort={activo ? (descendente ? 'descending' : 'ascending') : 'none'}
    >
      <button
        type="button"
        onClick={() => onOrdenar(siguiente)}
        className="inline-flex items-center gap-1 uppercase hover:text-brand-500"
      >
        {etiqueta}
        <span aria-hidden="true" className={activo ? 'text-brand-500' : 'text-gray-300 dark:text-gray-600'}>
          {activo ? (descendente ? '▼' : '▲') : '↕'}
        </span>
      </button>
    </th>
  );
}

/** Listado de la bitácora; cada fila abre el detalle con las diferencias. */
export default function TablaBitacora({ entradas, orden, onOrdenar, onVerDetalle }: TablaBitacoraProps) {
  const ordenable = { orden, onOrdenar };
  return (
    <div className={estilos.contenedor}>
      <table className={estilos.tabla}>
        <caption className="sr-only">Bitácora de auditoría; las columnas con botón se pueden ordenar</caption>
        <thead className={estilos.thead}>
          <tr>
            <EncabezadoOrdenable campo="fecha" etiqueta="Fecha y hora" {...ordenable} />
            <EncabezadoOrdenable campo="usuario" etiqueta="Usuario" {...ordenable} />
            <th scope="col" className={estilos.th}>Rol</th>
            <EncabezadoOrdenable campo="accion" etiqueta="Acción" {...ordenable} />
            <EncabezadoOrdenable campo="modulo" etiqueta="Módulo" {...ordenable} />
            <th scope="col" className={estilos.th}>Tabla</th>
            <th scope="col" className={estilos.th}>Registro</th>
            <th scope="col" className={estilos.th}>IP</th>
            <th scope="col" className={estilos.th}><span className="sr-only">Detalle</span></th>
          </tr>
        </thead>
        <tbody>
          {entradas.map((entrada) => (
            <tr key={entrada.id_bitacora} className={`${estilos.fila} hover:bg-gray-50 dark:hover:bg-white/[0.02]`}>
              <td className={`${estilos.td} tabular-nums`}>
                <time dateTime={entrada.fecha}>{formatoFechaHora(entrada.fecha, { conSegundos: true })}</time>
              </td>
              <td className={estilos.td}>
                <span className={entrada.usuario_nombre ? '' : 'italic text-gray-400'}>
                  {nombreAutor(entrada.usuario_nombre, entrada.usuario)}
                </span>
              </td>
              <td className={estilos.td}>{entrada.rol || '—'}</td>
              <td className={estilos.td}>
                <Badge size="sm" color={COLOR_ACCION[entrada.accion] ?? 'light'}>{entrada.accion_display}</Badge>
              </td>
              <td className={estilos.td}>{entrada.modulo_display}</td>
              <td className={`${estilos.td} font-mono text-xs`}>{entrada.tabla}</td>
              <td className={`${estilos.td} tabular-nums`}>{entrada.id_registro || '—'}</td>
              <td className={`${estilos.td} font-mono text-xs`}>{entrada.ip || '—'}</td>
              <td className={`${estilos.td} text-right`}>
                <button
                  type="button"
                  onClick={() => onVerDetalle(entrada.id_bitacora)}
                  className="rounded-lg px-2.5 py-1 text-xs font-semibold text-brand-500 transition-colors hover:bg-brand-50 dark:text-brand-400 dark:hover:bg-brand-500/10"
                >
                  Ver detalle<span className="sr-only"> del evento {entrada.id_bitacora}</span>
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

import Badge from '../ui/badge/Badge';
import { tabla as estilos } from '../proyeccion/estilosTabla';
import { formatoFechaHora } from '../../utils/formatoBolivia';
import type { EntradaBitacora } from '../../types/auditoria';
import { COLOR_ACCION, nombreAutor } from './etiquetas';

interface TablaBitacoraProps {
  entradas: EntradaBitacora[];
  onVerDetalle: (id: number) => void;
}

/** Listado de la bitácora; cada fila abre el detalle con las diferencias. */
export default function TablaBitacora({ entradas, onVerDetalle }: TablaBitacoraProps) {
  return (
    <div className={estilos.contenedor}>
      <table className={estilos.tabla}>
        <caption className="sr-only">Bitácora de auditoría, de la más reciente a la más antigua</caption>
        <thead className={estilos.thead}>
          <tr>
            <th scope="col" className={estilos.th}>Fecha y hora</th>
            <th scope="col" className={estilos.th}>Usuario</th>
            <th scope="col" className={estilos.th}>Acción</th>
            <th scope="col" className={estilos.th}>Tabla</th>
            <th scope="col" className={estilos.th}>Registro</th>
            <th scope="col" className={estilos.th}>Origen</th>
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
              <td className={estilos.td}>
                <Badge size="sm" color={COLOR_ACCION[entrada.accion] ?? 'light'}>{entrada.accion_display}</Badge>
              </td>
              <td className={`${estilos.td} font-mono text-xs`}>{entrada.tabla}</td>
              <td className={`${estilos.td} tabular-nums`}>{entrada.id_registro || '—'}</td>
              <td className={estilos.td}>{entrada.origen_display}</td>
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

import type { RespuestaProyeccionSector, VariableProyeccion } from '../../types/proyeccion';
import { formatoPorcentaje } from '../../utils/formatoBolivia';
import AvisoBandas from './AvisoBandas';
import { ETIQUETA_VARIABLE, HORIZONTE_MAXIMO } from './etiquetas';
import { tabla } from './estilosTabla';
import { MensajeInfo, Tarjeta } from './ui';

interface TablaSectorProps {
  datos: RespuestaProyeccionSector;
  variable: VariableProyeccion;
  onSeleccionarEmpresa: (codigo: string) => void;
}

const HORIZONTES = Array.from({ length: HORIZONTE_MAXIMO }, (_, i) => i + 1);

const colorVariacion = (valor: number) =>
  valor > 0 ? 'text-emerald-700 dark:text-emerald-400' : valor < 0 ? 'text-red-700 dark:text-red-400' : '';

export default function TablaSector({ datos, variable, onSeleccionarEmpresa }: TablaSectorProps) {
  const trimestres = datos.empresas[0]?.variaciones[variable].map((p) => p.trimestre) ?? [];

  return (
    <Tarjeta
      titulo={`Sector ${datos.sector.nombre} · ${ETIQUETA_VARIABLE[variable]}`}
      descripcion={`Variación trimestral proyectada (%) por empresa, h=1..${HORIZONTE_MAXIMO}. Haga clic en una empresa para ver su detalle. Modelo ${datos.version.etiqueta}.`}
    >
      <div className="space-y-4">
        <AvisoBandas aviso={datos.aviso} />
        {datos.empresas.length === 0 ? (
          <MensajeInfo>Ninguna empresa de este sector tiene proyección en el modelo activo.</MensajeInfo>
        ) : (
          <div className={tabla.contenedor}>
            <table className={tabla.tabla}>
              <thead className={tabla.thead}>
                <tr>
                  <th className={tabla.th}>Empresa</th>
                  <th className={tabla.th}>Último real</th>
                  {HORIZONTES.map((h, i) => (
                    <th key={h} className={tabla.thNumero}>
                      h={h}
                      {trimestres[i] ? <span className="block font-normal normal-case">{trimestres[i]}</span> : null}
                    </th>
                  ))}
                  <th className={tabla.thNumero}>Acumulada h={HORIZONTE_MAXIMO}</th>
                </tr>
              </thead>
              <tbody>
                {datos.empresas.map((empresa) => {
                  const pasos = empresa.variaciones[variable];
                  const acumulada = pasos[pasos.length - 1]?.variacion_acumulada_pct;
                  return (
                    <tr key={empresa.codigo} className={`${tabla.fila} hover:bg-gray-50 dark:hover:bg-white/[0.03]`}>
                      <td className={tabla.td}>
                        <button
                          type="button"
                          onClick={() => onSeleccionarEmpresa(empresa.codigo)}
                          className="text-left font-semibold text-brand-600 hover:underline dark:text-brand-400"
                        >
                          {empresa.codigo}
                          <span className="block max-w-[260px] truncate text-xs font-normal text-gray-500 dark:text-gray-400">
                            {empresa.nombre}
                          </span>
                        </button>
                      </td>
                      <td className={tabla.td}>{empresa.ultimo_trimestre}</td>
                      {HORIZONTES.map((h) => {
                        const paso = pasos.find((p) => p.h === h);
                        return (
                          <td key={h} className={`${tabla.tdNumero} ${paso ? colorVariacion(paso.variacion_pct) : ''}`}>
                            {formatoPorcentaje(paso?.variacion_pct, { conSigno: true })}
                          </td>
                        );
                      })}
                      <td className={`${tabla.tdNumero} font-semibold`}>
                        {formatoPorcentaje(acumulada, { conSigno: true })}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {datos.sin_proyeccion.length > 0 && (
          <div>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-gray-700 dark:text-gray-300">
              Empresas sin proyección ({datos.sin_proyeccion.length})
            </h3>
            <ul className="space-y-1.5 text-sm">
              {datos.sin_proyeccion.map((e) => (
                <li key={e.codigo} className="text-gray-600 dark:text-gray-300">
                  <button
                    type="button"
                    onClick={() => onSeleccionarEmpresa(e.codigo)}
                    className="font-semibold text-brand-600 hover:underline dark:text-brand-400"
                  >
                    {e.codigo}
                  </button>{' '}
                  · {e.nombre}: <span className="text-gray-500 dark:text-gray-400">{e.motivo}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Tarjeta>
  );
}

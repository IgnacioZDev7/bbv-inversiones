import { useMemo } from 'react';
import type { RespuestaProyeccionEmpresa, VariableProyeccion } from '../../types/proyeccion';
import { formatoBs, formatoPorcentaje } from '../../utils/formatoBolivia';
import AvisoBandas from './AvisoBandas';
import GraficoConBandas, { type PuntoGrafico } from './GraficoConBandas';
import { ETIQUETAS_BANDA, ETIQUETA_VARIABLE, HORIZONTE_MAXIMO } from './etiquetas';
import { tabla } from './estilosTabla';
import { MensajeInfo, Tarjeta } from './ui';

const TRIMESTRES_REALES = 12;

interface SeccionProyeccionProps {
  datos: RespuestaProyeccionEmpresa;
  variable: VariableProyeccion;
}

function armarPuntosProyeccion(
  datos: RespuestaProyeccionEmpresa,
  variable: VariableProyeccion,
): PuntoGrafico[] {
  const historia = datos.historia.slice(-TRIMESTRES_REALES);
  const puntos: PuntoGrafico[] = historia.map((p) => ({
    trimestre: p.trimestre,
    real: p[variable],
    central: null,
    banda: null,
  }));
  if (!datos.proyeccion?.length) return puntos;

  // La línea central y la banda arrancan en el último real para que el tramo
  // proyectado quede unido a la historia.
  const ultimo = puntos[puntos.length - 1];
  if (ultimo && ultimo.real !== null) {
    ultimo.central = ultimo.real;
    ultimo.banda = [ultimo.real, ultimo.real];
  }
  for (const paso of datos.proyeccion) {
    const celda = paso[variable];
    const inferior = celda.banda_inferior_bs ?? celda.nivel_bs;
    const superior = celda.banda_superior_bs ?? celda.nivel_bs;
    puntos.push({ trimestre: paso.trimestre, real: null, central: celda.nivel_bs, banda: [inferior, superior] });
  }
  return puntos;
}

export default function SeccionProyeccion({ datos, variable }: SeccionProyeccionProps) {
  const puntos = useMemo(() => armarPuntosProyeccion(datos, variable), [datos, variable]);
  const nombreVariable = ETIQUETA_VARIABLE[variable];

  return (
    <Tarjeta
      titulo={`Proyección · ${nombreVariable}`}
      descripcion={
        <>
          {datos.empresa.nombre} ({datos.empresa.codigo}) · Últimos {TRIMESTRES_REALES} trimestres reales y hasta{' '}
          {HORIZONTE_MAXIMO} proyectados · Modelo {datos.version.etiqueta} (datos hasta {datos.version.datos_hasta})
        </>
      }
    >
      <div className="space-y-4">
        <AvisoBandas aviso={datos.aviso} />

        {!datos.proyeccion ? (
          <MensajeInfo>
            <span className="font-semibold">Sin proyección para esta empresa.</span>{' '}
            {datos.motivo_sin_proyeccion ?? 'El modelo no generó una proyección.'}
          </MensajeInfo>
        ) : null}

        <GraficoConBandas datos={puntos} nombreCentral={ETIQUETAS_BANDA.central} />

        {datos.proyeccion && (
          <div className={tabla.contenedor}>
            <table className={tabla.tabla}>
              <thead className={tabla.thead}>
                <tr>
                  <th className={tabla.th}>Trimestre</th>
                  <th className={tabla.thNumero}>{ETIQUETAS_BANDA.central} ({datos.unidad})</th>
                  <th className={tabla.thNumero}>Variación trimestral</th>
                  <th className={tabla.thNumero}>Variación acumulada</th>
                  <th className={tabla.thNumero}>{ETIQUETAS_BANDA.inferior} ({datos.unidad})</th>
                  <th className={tabla.thNumero}>{ETIQUETAS_BANDA.superior} ({datos.unidad})</th>
                </tr>
              </thead>
              <tbody>
                {datos.proyeccion.map((paso) => {
                  const celda = paso[variable];
                  return (
                    <tr key={paso.trimestre} className={tabla.fila}>
                      <td className={tabla.td}>
                        {paso.trimestre} <span className="text-xs text-gray-400">(h={paso.h})</span>
                      </td>
                      <td className={`${tabla.tdNumero} font-semibold`}>{formatoBs(celda.nivel_bs)}</td>
                      <td className={tabla.tdNumero}>{formatoPorcentaje(celda.variacion_pct, { conSigno: true })}</td>
                      <td className={tabla.tdNumero}>
                        {formatoPorcentaje(celda.variacion_acumulada_pct, { conSigno: true })}
                      </td>
                      <td className={tabla.tdNumero}>{formatoBs(celda.banda_inferior_bs)}</td>
                      <td className={tabla.tdNumero}>{formatoBs(celda.banda_superior_bs)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Último trimestre real: {datos.ultimo_trimestre ?? '—'}. Variaciones respecto del trimestre anterior
          (trimestral) y del último real (acumulada).
        </p>
      </div>
    </Tarjeta>
  );
}

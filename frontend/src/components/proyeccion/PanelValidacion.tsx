import { useMemo } from 'react';
import type { EstadoConsulta } from '../../hooks/useConsulta';
import type {
  ModeloValidacion,
  RespuestaValidacion,
  RespuestaValidacionEmpresa,
  VariableProyeccion,
} from '../../types/proyeccion';
import { formatoBs, formatoFraccion, formatoNumero, formatoPorcentaje } from '../../utils/formatoBolivia';
import AvisoBandas from './AvisoBandas';
import GraficoConBandas, { type PuntoGrafico } from './GraficoConBandas';
import { ETIQUETAS_BANDA, ETIQUETA_MODELO, ETIQUETA_VARIABLE, HORIZONTE_MAXIMO } from './etiquetas';
import { tabla } from './estilosTabla';
import { Cargando, MensajeInfo, Tarjeta } from './ui';

const MODELOS: ModeloValidacion[] = ['red', 'naive', 'naive_estacional'];
const HORIZONTES = Array.from({ length: HORIZONTE_MAXIMO }, (_, i) => String(i + 1));

interface PanelValidacionProps {
  agregado: EstadoConsulta<RespuestaValidacion>;
  /** Detalle por empresa; sin él, el panel muestra solo las métricas agregadas. */
  detalle?: EstadoConsulta<RespuestaValidacionEmpresa>;
  hayEmpresa?: boolean;
  variable: VariableProyeccion;
}

/** Índice del menor valor no nulo (el mejor MAE de la columna). */
function indiceMinimo(valores: (number | null | undefined)[]): number {
  let mejor = -1;
  valores.forEach((v, i) => {
    if (typeof v === 'number' && (mejor === -1 || v < (valores[mejor] as number))) mejor = i;
  });
  return mejor;
}

function ResumenAgregado({ datos, variable }: { datos: RespuestaValidacion; variable: VariableProyeccion }) {
  const metricas = datos.metricas;
  if (!metricas) return <MensajeInfo>La versión activa no tiene métricas de validación.</MensajeInfo>;

  const columnas = HORIZONTES.map((h) => MODELOS.map((m) => metricas.mae_variacion?.[m]?.[h]?.[variable] ?? null));
  const promedios = MODELOS.map((m) => metricas.mae_variacion_promedio?.[m] ?? null);
  const mejorPorColumna = columnas.map(indiceMinimo);
  const mejorPromedio = indiceMinimo(promedios);
  const cobertura = metricas.cobertura_banda;

  const celda = (valor: number | null, esMejor: boolean) => (
    <span className={esMejor ? 'font-bold text-emerald-700 dark:text-emerald-400' : undefined}>
      {formatoNumero(valor, 4)}
      {esMejor && <span className="sr-only"> (menor error)</span>}
    </span>
  );

  return (
    <div className="space-y-3">
      <dl className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
        <div className="rounded-xl bg-gray-50 p-3 dark:bg-white/[0.03]">
          <dt className="text-gray-500 dark:text-gray-400">Pronóstico desde (origen)</dt>
          <dd className="mt-1 text-sm font-semibold text-gray-900 dark:text-white">{datos.origen ?? '—'}</dd>
        </div>
        <div className="rounded-xl bg-gray-50 p-3 dark:bg-white/[0.03]">
          <dt className="text-gray-500 dark:text-gray-400">Trimestres evaluados</dt>
          <dd className="mt-1 text-sm font-semibold text-gray-900 dark:text-white">
            {datos.trimestres?.join(', ') ?? '—'}
          </dd>
        </div>
        <div className="rounded-xl bg-gray-50 p-3 dark:bg-white/[0.03]">
          {cobertura?.global ? (
            <>
              <dt className="text-gray-500 dark:text-gray-400">
                Cobertura de la banda (objetivo {formatoFraccion(cobertura.objetivo, 0)})
              </dt>
              <dd className="mt-1 text-sm font-semibold text-gray-900 dark:text-white">
                {formatoFraccion(cobertura.global.cobertura)}{' '}
                <span className="font-normal text-gray-500 dark:text-gray-400">({cobertura.global.n} casos)</span>
              </dd>
            </>
          ) : (
            <>
              <dt className="text-gray-500 dark:text-gray-400">Cobertura de la banda</dt>
              <dd className="mt-1 text-sm font-semibold text-gray-900 dark:text-white">No medida</dd>
            </>
          )}
        </div>
      </dl>

      <div className={tabla.contenedor}>
        <table className={tabla.tabla}>
          <caption className="caption-top px-3 py-2 text-left text-xs text-gray-500 dark:text-gray-400">
            MAE de la variación logarítmica · {ETIQUETA_VARIABLE[variable]} por horizonte y promedio general.{' '}
            <strong className="text-gray-700 dark:text-gray-200">Menor es mejor</strong>; en verde, el menor de cada columna.
          </caption>
          <thead className={tabla.thead}>
            <tr>
              <th className={tabla.th}>Modelo</th>
              {HORIZONTES.map((h) => (
                <th key={h} className={tabla.thNumero}>
                  h={h}
                </th>
              ))}
              <th className={tabla.thNumero}>Promedio (3 variables)</th>
            </tr>
          </thead>
          <tbody>
            {MODELOS.map((m, i) => (
              <tr key={m} className={tabla.fila}>
                <td className={tabla.td}>{ETIQUETA_MODELO[m]}</td>
                {columnas.map((valores, j) => (
                  <td key={HORIZONTES[j]} className={tabla.tdNumero}>
                    {celda(valores[i], mejorPorColumna[j] === i)}
                  </td>
                ))}
                <td className={tabla.tdNumero}>{celda(promedios[i], mejorPromedio === i)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {datos.nota && <p className="text-xs text-gray-500 dark:text-gray-400">{datos.nota}</p>}
      {datos.fuente && <p className="text-xs text-gray-400 dark:text-gray-500">Fuente: {datos.fuente}</p>}
    </div>
  );
}

function DetalleEmpresa({ datos, variable }: { datos: RespuestaValidacionEmpresa; variable: VariableProyeccion }) {
  const filas = useMemo(() => datos.series[variable] ?? [], [datos, variable]);
  const puntos = useMemo<PuntoGrafico[]>(
    () =>
      filas.map((f) => ({
        trimestre: f.trimestre,
        real: f.real_bs,
        central: f.predicho_bs,
        banda:
          f.banda_inferior_bs !== null && f.banda_superior_bs !== null
            ? [f.banda_inferior_bs, f.banda_superior_bs]
            : null,
      })),
    [filas],
  );

  if (filas.length === 0) {
    return <MensajeInfo>Sin filas de validación para {ETIQUETA_VARIABLE[variable]} en esta empresa.</MensajeInfo>;
  }

  return (
    <div className="space-y-4">
      <AvisoBandas aviso={datos.aviso} />
      <GraficoConBandas datos={puntos} nombreCentral="Predicho" alto={280} />
      <div className={tabla.contenedor}>
        <table className={tabla.tabla}>
          <thead className={tabla.thead}>
            <tr>
              <th className={tabla.th}>Trimestre</th>
              <th className={tabla.thNumero}>Predicho</th>
              <th className={tabla.thNumero}>Real</th>
              <th className={tabla.thNumero}>Error absoluto</th>
              <th className={tabla.thNumero}>Error %</th>
              <th className={tabla.thNumero}>{ETIQUETAS_BANDA.inferior}</th>
              <th className={tabla.thNumero}>{ETIQUETAS_BANDA.superior}</th>
              <th className={tabla.th}>Dentro de banda</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => {
              const sinReal = f.real_bs === null;
              return (
                <tr key={f.trimestre} className={tabla.fila}>
                  <td className={tabla.td}>
                    {f.trimestre} <span className="text-xs text-gray-400">(h={f.h})</span>
                  </td>
                  <td className={tabla.tdNumero}>{formatoBs(f.predicho_bs)}</td>
                  <td className={tabla.tdNumero}>
                    {sinReal ? <span className="italic text-gray-400">No publicado aún</span> : formatoBs(f.real_bs)}
                  </td>
                  <td className={tabla.tdNumero}>{sinReal ? '—' : formatoBs(f.error_abs_bs)}</td>
                  <td className={tabla.tdNumero}>{sinReal ? '—' : formatoPorcentaje(f.error_pct)}</td>
                  <td className={tabla.tdNumero}>{formatoBs(f.banda_inferior_bs)}</td>
                  <td className={tabla.tdNumero}>{formatoBs(f.banda_superior_bs)}</td>
                  <td className={tabla.td}>
                    {f.dentro_banda === null ? (
                      '—'
                    ) : f.dentro_banda ? (
                      <span className="font-semibold text-emerald-700 dark:text-emerald-400">✓ Sí</span>
                    ) : (
                      <span className="font-semibold text-red-700 dark:text-red-400">✗ No</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function PanelValidacion({ agregado, detalle, hayEmpresa, variable }: PanelValidacionProps) {
  const origen = agregado.datos?.origen;
  return (
    <Tarjeta
      titulo="Panel de validación 2026"
      descripcion={
        <>
          Qué tan bien predijo el modelo los trimestres de 2026 que no vio al entrenar
          {origen ? ` (pronóstico desde ${origen})` : ''}.
        </>
      }
    >
      <div className="space-y-6">
        {agregado.cargando && <Cargando texto="Cargando métricas de validación…" alto="h-40" />}
        {agregado.error && <MensajeInfo tono="error">{agregado.error}</MensajeInfo>}
        {agregado.datos && <ResumenAgregado datos={agregado.datos} variable={variable} />}

        {detalle && (
        <div>
          <h3 className="mb-3 text-xs font-bold uppercase tracking-wider text-gray-700 dark:text-gray-300">
            Predicho vs. real · {ETIQUETA_VARIABLE[variable]}
            {detalle.datos ? ` · ${detalle.datos.empresa.nombre}` : ''}
          </h3>
          {!hayEmpresa && <MensajeInfo>Seleccione una empresa para ver su validación trimestre a trimestre.</MensajeInfo>}
          {hayEmpresa && detalle.cargando && <Cargando texto="Cargando validación de la empresa…" />}
          {hayEmpresa && detalle.error && (
            <MensajeInfo tono={detalle.estadoHttp === 404 ? 'neutro' : 'error'}>{detalle.error}</MensajeInfo>
          )}
          {hayEmpresa && detalle.datos && <DetalleEmpresa datos={detalle.datos} variable={variable} />}
        </div>
        )}
      </div>
    </Tarjeta>
  );
}

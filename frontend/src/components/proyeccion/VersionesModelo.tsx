import { useCallback, useEffect, useState } from 'react';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import { useConsulta } from '../../hooks/useConsulta';
import {
  getApiErrorMessage,
  getEstadoReentrenamiento,
  getVersionesProyeccion,
  reentrenarProyeccion,
} from '../../services/apiServices';
import type { EstadoReentrenamiento, EstadoVersion, VersionModeloProyeccion } from '../../types/proyeccion';
import { formatoFechaHora, formatoFraccion, formatoNumero } from '../../utils/formatoBolivia';
import { tabla } from './estilosTabla';
import { Cargando, MensajeInfo, Tarjeta } from './ui';

const INTERVALO_CONSULTA_MS = 5000;
const CLAVE_EJECUCION = 'proyeccion_reentrenamiento_en_curso';

const ESTILO_ESTADO: Record<EstadoVersion, string> = {
  ACTIVA: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300',
  CANDIDATA: 'bg-blue-100 text-blue-800 dark:bg-blue-500/15 dark:text-blue-300',
  RECHAZADA: 'bg-red-100 text-red-800 dark:bg-red-500/15 dark:text-red-300',
  RETIRADA: 'bg-gray-100 text-gray-700 dark:bg-white/10 dark:text-gray-300',
};

function Insignia({ texto, clases }: { texto: string; clases: string }) {
  return <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${clases}`}>{texto}</span>;
}

/** MAE en la ventana reciente (la propia versión) y, si fue retadora, el de la campeona. */
function metricasDeVersion(version: VersionModeloProyeccion) {
  const m = version.metricas ?? {};
  const ventana = m.evaluacion_ventana_reciente;
  return {
    ventana: ventana?.ventana?.length ? `${ventana.ventana[0]}..${ventana.ventana[ventana.ventana.length - 1]}` : null,
    maeVersion: m.campeon_retador?.puntaje_retadora ?? ventana?.puntajes?.retadora ?? null,
    maeCampeona: m.campeon_retador?.puntaje_campeona ?? null,
    maeNaive: m.campeon_retador?.puntaje_naive ?? ventana?.puntajes?.naive ?? null,
    cobertura: m.cobertura_ventana_reciente?.global?.cobertura ?? null,
  };
}

function EstadoEjecucion({ ejecucion }: { ejecucion: EstadoReentrenamiento }) {
  const r = ejecucion.resultado;
  if (ejecucion.estado === 'EN_PROCESO') {
    return (
      <MensajeInfo>
        <div className="flex items-center gap-3">
          <span className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
          <span>
            Reentrenamiento en curso (ejecución {ejecucion.id_ejecucion}, iniciada{' '}
            {formatoFechaHora(ejecucion.fecha_inicio)}). Puede tardar varios minutos; el estado se consulta cada{' '}
            {INTERVALO_CONSULTA_MS / 1000} s.
          </span>
        </div>
      </MensajeInfo>
    );
  }
  if (ejecucion.estado === 'ERROR') {
    return (
      <MensajeInfo tono="error">
        <span className="font-semibold">El reentrenamiento falló.</span> {r?.error ?? r?.mensaje ?? ''}
      </MensajeInfo>
    );
  }
  const activada = r?.decision === 'ACTIVADA';
  return (
    <MensajeInfo>
      <p>
        <span className="font-semibold">Reentrenamiento terminado ({formatoFechaHora(ejecucion.fecha_fin)}).</span>{' '}
        Versión {r?.etiqueta ?? '—'}:{' '}
        <Insignia
          texto={r?.decision ?? '—'}
          clases={activada ? ESTILO_ESTADO.ACTIVA : ESTILO_ESTADO.RECHAZADA}
        />
      </p>
      {r?.motivo && <p className="mt-1 text-xs">{r.motivo}</p>}
    </MensajeInfo>
  );
}

/** Sección solo para Administrador: historial de versiones y reentrenamiento. */
export default function VersionesModelo() {
  const { confirm } = useUIFeedback();
  const versiones = useConsulta<VersionModeloProyeccion[]>(getVersionesProyeccion, []);
  const [idEjecucion, setIdEjecucion] = useState<number | null>(() => {
    const guardado = Number(sessionStorage.getItem(CLAVE_EJECUCION));
    return Number.isFinite(guardado) && guardado > 0 ? guardado : null;
  });
  const [ejecucion, setEjecucion] = useState<EstadoReentrenamiento | null>(null);
  const [errorLanzar, setErrorLanzar] = useState<string | null>(null);
  const [lanzando, setLanzando] = useState(false);
  const { recargar } = versiones;

  // Consulta periódica del estado hasta que la ejecución termine.
  useEffect(() => {
    if (idEjecucion === null) return;
    let vigente = true;
    let temporizador: ReturnType<typeof setTimeout> | undefined;
    const consultar = async () => {
      try {
        const estado = await getEstadoReentrenamiento(idEjecucion);
        if (!vigente) return;
        setEjecucion(estado);
        setErrorLanzar(null);
        if (estado.estado === 'EN_PROCESO') {
          temporizador = setTimeout(consultar, INTERVALO_CONSULTA_MS);
        } else {
          sessionStorage.removeItem(CLAVE_EJECUCION);
          setIdEjecucion(null);
          recargar();
        }
      } catch (err) {
        if (!vigente) return;
        const estadoHttp = (err as { response?: { status?: number } })?.response?.status;
        const mensaje = await getApiErrorMessage(err, 'No se pudo consultar el estado del reentrenamiento.');
        if (!vigente) return; // el efecto pudo limpiarse durante el await
        if (estadoHttp === 403 || estadoHttp === 404) {
          // La ejecución no existe o el usuario ya no puede verla: se deja de seguir.
          setErrorLanzar(mensaje);
          sessionStorage.removeItem(CLAVE_EJECUCION);
          setIdEjecucion(null);
          return;
        }
        // Error transitorio (red, 5xx, token en renovación): se reintenta sin
        // perder el seguimiento, porque la ejecución sigue en el servidor.
        setErrorLanzar(`${mensaje} Se reintentará en unos segundos.`);
        temporizador = setTimeout(consultar, INTERVALO_CONSULTA_MS * 2);
      }
    };
    consultar();
    return () => {
      vigente = false;
      if (temporizador) clearTimeout(temporizador);
    };
  }, [idEjecucion, recargar]);

  const reentrenar = useCallback(async () => {
    const ok = await confirm({
      title: 'Reentrenar modelo',
      message:
        'Se entrenará una versión retadora con los datos validados actuales. Solo reemplaza a la versión activa si su error es menor o igual. El proceso corre en segundo plano y puede tardar varios minutos. ¿Desea continuar?',
      confirmText: 'Reentrenar',
    });
    if (!ok) return;
    setLanzando(true);
    setErrorLanzar(null);
    setEjecucion(null);
    try {
      const respuesta = await reentrenarProyeccion();
      sessionStorage.setItem(CLAVE_EJECUCION, String(respuesta.id_ejecucion));
      setIdEjecucion(respuesta.id_ejecucion);
    } catch (err) {
      const estadoHttp = (err as { response?: { status?: number } })?.response?.status;
      const mensaje = await getApiErrorMessage(err, 'No se pudo iniciar el reentrenamiento.');
      if (estadoHttp === 409) setErrorLanzar(`Ya hay un reentrenamiento en curso. ${mensaje}`);
      else if (estadoHttp === 503) setErrorLanzar(`El servidor no puede entrenar el modelo: ${mensaje}`);
      else setErrorLanzar(mensaje);
    } finally {
      setLanzando(false);
    }
  }, [confirm]);

  const enCurso = idEjecucion !== null;

  return (
    <Tarjeta
      titulo="Versiones del modelo"
      descripcion="Solo Administrador. La retadora se activa únicamente si su MAE en los últimos 4 trimestres es menor o igual al de la versión activa (menor es mejor)."
      acciones={
        <button
          type="button"
          onClick={reentrenar}
          disabled={lanzando || enCurso}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand-500 px-4 py-2 text-sm font-bold text-white transition-colors hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {(lanzando || enCurso) && (
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
          )}
          {enCurso ? 'Reentrenando…' : 'Reentrenar modelo'}
        </button>
      }
    >
      <div className="space-y-4">
        {errorLanzar && <MensajeInfo tono="error">{errorLanzar}</MensajeInfo>}
        {ejecucion && <EstadoEjecucion ejecucion={ejecucion} />}

        {versiones.cargando && <Cargando texto="Cargando versiones…" alto="h-32" />}
        {versiones.error && <MensajeInfo tono="error">{versiones.error}</MensajeInfo>}
        {versiones.datos && versiones.datos.length === 0 && <MensajeInfo>No hay versiones registradas.</MensajeInfo>}
        {versiones.datos && versiones.datos.length > 0 && (
          <div className={tabla.contenedor}>
            <table className={tabla.tabla}>
              <thead className={tabla.thead}>
                <tr>
                  <th className={tabla.th}>Versión</th>
                  <th className={tabla.th}>Estado</th>
                  <th className={tabla.th}>Entrenada</th>
                  <th className={tabla.th}>Datos hasta</th>
                  <th className={tabla.thNumero}>MAE versión</th>
                  <th className={tabla.thNumero}>MAE campeona</th>
                  <th className={tabla.thNumero}>MAE naive</th>
                  <th className={tabla.thNumero}>Cobertura bandas</th>
                  <th className={tabla.th}>Entrenada por</th>
                  <th className={tabla.th}>Activada por</th>
                  <th className={tabla.th}>Motivo de la decisión</th>
                </tr>
              </thead>
              <tbody>
                {versiones.datos.map((v) => {
                  const m = metricasDeVersion(v);
                  return (
                    <tr key={v.id_version} className={tabla.fila}>
                      <td className={tabla.td}>
                        <span className="font-semibold text-gray-900 dark:text-white">{v.etiqueta}</span>
                        <span className="block text-xs text-gray-400">{v.receta}</span>
                      </td>
                      <td className={tabla.td}>
                        <Insignia texto={v.estado} clases={ESTILO_ESTADO[v.estado] ?? ESTILO_ESTADO.RETIRADA} />
                      </td>
                      <td className={tabla.td}>{formatoFechaHora(v.fecha_entrenamiento)}</td>
                      <td className={tabla.td}>{v.datos_hasta}</td>
                      <td className={tabla.tdNumero} title={m.ventana ? `Ventana ${m.ventana}` : undefined}>
                        {formatoNumero(m.maeVersion, 5)}
                        {m.ventana && <span className="block text-xs text-gray-400">{m.ventana}</span>}
                      </td>
                      <td className={tabla.tdNumero}>{formatoNumero(m.maeCampeona, 5)}</td>
                      <td className={tabla.tdNumero}>{formatoNumero(m.maeNaive, 5)}</td>
                      <td className={tabla.tdNumero}>{formatoFraccion(m.cobertura)}</td>
                      <td className={tabla.td}>{v.entrenada_por ?? '—'}</td>
                      <td className={tabla.td}>
                        {v.activada_por ?? '—'}
                        {v.fecha_activacion && (
                          <span className="block text-xs text-gray-400">{formatoFechaHora(v.fecha_activacion)}</span>
                        )}
                      </td>
                      <td className="min-w-[280px] px-3 py-2.5 text-xs text-gray-600 dark:text-gray-300">
                        {v.motivo_decision || '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Tarjeta>
  );
}

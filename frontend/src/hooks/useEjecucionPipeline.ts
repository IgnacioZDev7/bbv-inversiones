import { useCallback, useEffect, useRef, useState } from 'react';
import {
  cancelarEjecucionPipeline,
  getEjecucionPipeline,
  iniciarEjecucionPipeline,
  type EjecucionEnSegundoPlano,
} from '../services/apiServices';
import { mensajeErrorApi } from '../utils/erroresApi';

const INTERVALO_MS = 1200;

/**
 * Ejecución del pipeline en segundo plano: inicia, consulta el avance por
 * polling (≤ 1,5 s) y cancela de forma optimista (la UI se libera al instante
 * y el backend confirma el estado CANCELADO).
 */
export function useEjecucionPipeline(onTerminar?: (ejecucion: EjecucionEnSegundoPlano) => void) {
  const [ejecucion, setEjecucion] = useState<EjecucionEnSegundoPlano | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [iniciando, setIniciando] = useState(false);
  const temporizador = useRef<number | null>(null);
  const terminarRef = useRef(onTerminar);
  terminarRef.current = onTerminar;

  const detener = () => {
    if (temporizador.current !== null) window.clearTimeout(temporizador.current);
    temporizador.current = null;
  };

  const consultar = useCallback((id: number) => {
    detener();
    temporizador.current = window.setTimeout(async () => {
      try {
        const actual = await getEjecucionPipeline(id);
        setEjecucion((previa) => (previa?.estado === 'CANCELADO' ? { ...actual, estado: 'CANCELADO' } : actual));
        if (actual.estado === 'EN_CURSO') consultar(id);
        else terminarRef.current?.(actual);
      } catch {
        consultar(id); // un fallo puntual de red no corta el seguimiento
      }
    }, INTERVALO_MS);
  }, []);

  useEffect(() => detener, []);

  const iniciar = async (
    empresa: number,
    periodos: { gestion: number; trimestre: number }[],
    aprobarAutomatico = true,
  ) => {
    setIniciando(true);
    setError(null);
    try {
      const creada = await iniciarEjecucionPipeline(empresa, periodos, aprobarAutomatico);
      setEjecucion(creada);
      consultar(creada.id_ejecucion);
      return creada;
    } catch (err) {
      setError(mensajeErrorApi(err, 'No se pudo iniciar la ejecución.'));
      return null;
    } finally {
      setIniciando(false);
    }
  };

  const cancelar = async () => {
    if (!ejecucion) return;
    // Optimista: se muestra cancelada sin esperar la respuesta.
    setEjecucion({ ...ejecucion, estado: 'CANCELADO' });
    try {
      const confirmada = await cancelarEjecucionPipeline(ejecucion.id_ejecucion);
      setEjecucion(confirmada);
    } catch (err) {
      setError(mensajeErrorApi(err, 'No se pudo confirmar la cancelación.'));
    }
    // Se sigue consultando un momento para reflejar los periodos marcados como cancelados.
    consultar(ejecucion.id_ejecucion);
  };

  const reiniciar = () => {
    detener();
    setEjecucion(null);
    setError(null);
  };

  return {
    ejecucion,
    error,
    iniciando,
    enCurso: ejecucion?.estado === 'EN_CURSO',
    iniciar,
    cancelar,
    reiniciar,
  };
}

// ============================================================
// src/hooks/useConsulta.ts
// Data-fetching con loading/error que descarta respuestas viejas
// (si cambian las dependencias antes de que llegue la anterior) y
// muestra el mensaje de error del backend ({"error": "..."}).
// `fn` null = no consultar (p. ej. sin empresa seleccionada).
// ============================================================

import { useCallback, useEffect, useState } from 'react';
import { getApiErrorMessage } from '../services/apiServices';

export interface EstadoConsulta<T> {
  datos: T | null;
  cargando: boolean;
  error: string | null;
  /** Código HTTP del error (404, 503...), si lo hubo. */
  estadoHttp: number | null;
  recargar: () => void;
}

export function useConsulta<T>(fn: (() => Promise<T>) | null, deps: unknown[]): EstadoConsulta<T> {
  const [datos, setDatos] = useState<T | null>(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [estadoHttp, setEstadoHttp] = useState<number | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    setDatos(null);
    setError(null);
    setEstadoHttp(null);
    if (!fn) {
      setCargando(false);
      return;
    }
    let vigente = true;
    setCargando(true);
    fn()
      .then((resultado) => {
        if (vigente) setDatos(resultado);
      })
      .catch(async (err: unknown) => {
        const mensaje = await getApiErrorMessage(err, 'No se pudo obtener la información.');
        if (!vigente) return;
        setError(mensaje);
        setEstadoHttp((err as { response?: { status?: number } })?.response?.status ?? null);
      })
      .finally(() => {
        if (vigente) setCargando(false);
      });
    return () => {
      vigente = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);

  const recargar = useCallback(() => setVersion((v) => v + 1), []);

  return { datos, cargando, error, estadoHttp, recargar };
}

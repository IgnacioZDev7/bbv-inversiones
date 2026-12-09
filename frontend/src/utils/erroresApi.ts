// ============================================================
// src/utils/erroresApi.ts
// Convierte la respuesta de error de DRF en mensajes por campo, y reúne
// las validaciones de formularios que comparten varias pantallas.
// ============================================================

export type ErroresCampo = Record<string, string>;

export interface ErroresApi {
  /** Mensaje general (error, detail o non_field_errors). */
  general: string | null;
  /** Primer mensaje de cada campo que el backend rechazó. */
  campos: ErroresCampo;
}

const CLAVES_GENERALES = new Set(['error', 'detail', 'non_field_errors', 'status']);

function primerMensaje(valor: unknown): string | null {
  if (typeof valor === 'string') return valor;
  if (Array.isArray(valor)) {
    for (const item of valor) {
      const mensaje = primerMensaje(item);
      if (mensaje) return mensaje;
    }
  }
  return null;
}

/** Extrae los errores por campo de un error de axios (respuesta JSON de DRF). */
export function leerErroresApi(error: unknown): ErroresApi {
  const data = (error as { response?: { data?: unknown } })?.response?.data;
  const resultado: ErroresApi = { general: null, campos: {} };

  if (typeof data === 'string') {
    resultado.general = data.length < 300 ? data : null;
    return resultado;
  }
  if (!data || typeof data !== 'object' || Array.isArray(data)) return resultado;

  const registro = data as Record<string, unknown>;
  resultado.general =
    primerMensaje(registro.error) ??
    primerMensaje(registro.detail) ??
    primerMensaje(registro.non_field_errors);

  for (const [campo, valor] of Object.entries(registro)) {
    if (CLAVES_GENERALES.has(campo)) continue;
    const mensaje = primerMensaje(valor);
    if (mensaje) resultado.campos[campo] = mensaje;
  }
  return resultado;
}

/**
 * Un solo texto para avisos (toasts): el mensaje general o la lista
 * "campo: mensaje" que devolvió el backend; si no hay nada, el texto de respaldo.
 */
export function mensajeErrorApi(
  error: unknown,
  respaldo: string,
  etiquetas: Record<string, string> = {},
): string {
  const { general, campos } = leerErroresApi(error);
  const detalle = Object.entries(campos).map(
    ([campo, mensaje]) => `${etiquetas[campo] ?? campo}: ${mensaje}`,
  );
  if (general && detalle.length) return `${general} ${detalle.join(' ')}`;
  if (general) return general;
  if (detalle.length) return detalle.join(' ');
  return respaldo;
}

// ── Validaciones compartidas ────────────────────────────────

export const GESTION_MINIMA = 2000;
export const anioActual = () => new Date().getFullYear();

export function validarGestion(valor: number | string): string | null {
  const numero = Number(valor);
  const maxima = anioActual();
  if (!Number.isInteger(numero) || numero < GESTION_MINIMA || numero > maxima) {
    return `La gestión debe estar entre ${GESTION_MINIMA} y ${maxima}.`;
  }
  return null;
}

export function validarTrimestre(valor: number | string): string | null {
  const numero = Number(valor);
  if (!Number.isInteger(numero) || numero < 1 || numero > 4) {
    return 'El trimestre debe estar entre 1 y 4.';
  }
  return null;
}

export const PATRON_CODIGO_BBV = /^[A-Z0-9]{2,20}$/;
export const PATRON_EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const PATRON_CI = /^\d{5,10}$/;
export const PATRON_CELULAR = /^\d{8}$/;
export const LONGITUD_MINIMA_PASSWORD = 8;

// ============================================================
// src/types/auditoria.ts
// Bitácora de auditoría (GET /api/auditoria/, solo Administrador y Auditor).
// ============================================================

export type AccionBitacora =
  | 'ALTA'
  | 'BAJA'
  | 'MODIFICACION'
  | 'LOGIN'
  | 'LOGIN_FALLIDO'
  | 'LOGOUT'
  | 'CAMBIO_ROL'
  | 'CAMBIO_CONTRASENA'
  | 'PROCESO';

export type OrigenBitacora = 'api' | 'admin' | 'comando' | 'pipeline';

/** Fila del listado (sin los valores anterior/nuevo). */
export interface EntradaBitacora {
  id_bitacora: number;
  fecha: string;
  /** Null si fue el sistema (comando) o si el usuario se eliminó. */
  usuario: number | null;
  /** Username al momento del cambio; vacío si fue el sistema. */
  usuario_nombre: string;
  accion: AccionBitacora;
  accion_display: string;
  tabla: string;
  id_registro: string;
  origen: OrigenBitacora;
  origen_display: string;
  ip: string | null;
  user_agent: string;
  descripcion: string;
}

export interface CambioCampo {
  campo: string;
  anterior: unknown;
  nuevo: unknown;
}

/** Alta y baja: instantánea completa. Modificación: solo los campos cambiados. */
export interface DetalleBitacora extends EntradaBitacora {
  valor_anterior: Record<string, unknown> | null;
  valor_nuevo: Record<string, unknown> | null;
  cambios: CambioCampo[];
}

export interface OpcionBitacora<T extends string = string> {
  valor: T;
  etiqueta: string;
}

export interface OpcionesBitacora {
  tablas: string[];
  acciones: OpcionBitacora<AccionBitacora>[];
  origenes: OpcionBitacora<OrigenBitacora>[];
}

export interface FiltrosBitacora {
  /** Id numérico o parte del nombre de usuario. */
  usuario?: string;
  tabla?: string;
  accion?: AccionBitacora | '';
  /** Fechas YYYY-MM-DD, inclusivas. */
  desde?: string;
  hasta?: string;
  texto?: string;
}

import type { AccionBitacora } from '../../types/auditoria';

type ColorInsignia = 'primary' | 'success' | 'error' | 'warning' | 'info' | 'light' | 'dark';

export const COLOR_ACCION: Record<AccionBitacora, ColorInsignia> = {
  ALTA: 'success',
  BAJA: 'error',
  MODIFICACION: 'warning',
  LOGIN: 'info',
  LOGIN_FALLIDO: 'error',
  LOGOUT: 'light',
  CAMBIO_ROL: 'primary',
  CAMBIO_CONTRASENA: 'primary',
  PROCESO: 'dark',
  CONSULTA: 'light',
  EXPORTACION: 'info',
  RESPALDO_GENERADO: 'success',
  RESPALDO_DESCARGADO: 'info',
  RESPALDO_RESTAURADO: 'warning',
  ACCESO_DENEGADO: 'error',
};

/** Nombre a mostrar del autor: el sistema cuando no hay usuario. */
export const nombreAutor = (usuarioNombre: string, usuario: number | null): string =>
  usuarioNombre || (usuario !== null ? `Usuario #${usuario}` : 'Sistema');

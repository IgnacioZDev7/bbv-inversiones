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
  REVISION: 'warning',
};

/** Severidad del evento: qué tanto importa para la auditoría. */
export type Severidad = 'Baja' | 'Media' | 'Alta' | 'Crítica';

export const SEVERIDAD_ACCION: Record<AccionBitacora, Severidad> = {
  LOGIN: 'Baja',
  LOGOUT: 'Baja',
  CONSULTA: 'Baja',
  ALTA: 'Media',
  MODIFICACION: 'Media',
  PROCESO: 'Media',
  EXPORTACION: 'Media',
  RESPALDO_GENERADO: 'Media',
  RESPALDO_DESCARGADO: 'Media',
  CAMBIO_CONTRASENA: 'Media',
  REVISION: 'Media',
  BAJA: 'Alta',
  CAMBIO_ROL: 'Alta',
  LOGIN_FALLIDO: 'Alta',
  ACCESO_DENEGADO: 'Alta',
  RESPALDO_RESTAURADO: 'Crítica',
};

/** Nombre a mostrar del autor: el sistema cuando no hay usuario. */
export const nombreAutor = (usuarioNombre: string, usuario: number | null): string =>
  usuarioNombre || (usuario !== null ? `Usuario #${usuario}` : 'Sistema');

const NAVEGADORES: [RegExp, string][] = [
  [/Edg\/(\d+)/, 'Edge'],
  [/OPR\/(\d+)/, 'Opera'],
  [/Firefox\/(\d+)/, 'Firefox'],
  [/Chrome\/(\d+)/, 'Chrome'],
  [/Version\/(\d+).*Safari/, 'Safari'],
];

const SISTEMAS: [RegExp, string][] = [
  [/Windows NT 10/, 'Windows 10/11'],
  [/Windows NT/, 'Windows'],
  [/Android ([\d.]+)/, 'Android'],
  [/iPhone|iPad/, 'iOS'],
  [/Mac OS X/, 'macOS'],
  [/Linux/, 'Linux'],
];

/** "Chrome 131 en Windows 10/11" a partir del user-agent; clientes no navegador tal cual. */
export function describirNavegador(userAgent: string): string {
  if (!userAgent) return 'Sin datos';
  const navegador = NAVEGADORES.find(([patron]) => patron.test(userAgent));
  const sistema = SISTEMAS.find(([patron]) => patron.test(userAgent));
  if (!navegador) {
    // Clientes como curl, python-requests o pruebas: se muestra el nombre corto.
    return userAgent.split(/[\s(]/)[0] || userAgent;
  }
  const version = userAgent.match(navegador[0])?.[1];
  const nombre = version ? `${navegador[1]} ${version}` : navegador[1];
  return sistema ? `${nombre} en ${sistema[1]}` : nombre;
}

/**
 * Historial del Asistente GEDECON en localStorage, con una clave por usuario
 * para que una cuenta no vea las conversaciones de otra en el mismo navegador.
 * Se borra al cerrar sesión (AuthContext.logout).
 */
const PREFIJO = 'gedecon-asistente-';
// Clave compartida de la versión anterior del chat: se elimina al cerrar sesión.
const CLAVE_ANTERIOR = 'bbv-chat-conversations';

export const claveHistorial = (idUsuario: string) => `${PREFIJO}${idUsuario}`;

export function borrarHistorialAsistente() {
  const claves: string[] = [];
  for (let i = 0; i < localStorage.length; i++) {
    const clave = localStorage.key(i);
    if (clave && (clave.startsWith(PREFIJO) || clave === CLAVE_ANTERIOR)) claves.push(clave);
  }
  claves.forEach((clave) => localStorage.removeItem(clave));
}

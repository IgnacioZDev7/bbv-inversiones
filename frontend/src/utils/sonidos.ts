/**
 * Sonidos cortos y discretos para las notificaciones, generados con Web Audio
 * (sin archivos). Éxito: dos notas ascendentes; error: dos descendentes;
 * advertencia: una nota media; información: una nota suave.
 *
 * La preferencia (activado o silenciado) se guarda en localStorage.
 */
export type TipoSonido = 'success' | 'error' | 'warning' | 'info';

const CLAVE_PREFERENCIA = 'gedecon-sonidos';
const EVENTO_CAMBIO = 'gedecon-sonidos-cambio';

export const sonidosActivados = (): boolean => localStorage.getItem(CLAVE_PREFERENCIA) !== 'silenciado';

export function guardarSonidosActivados(activados: boolean) {
  localStorage.setItem(CLAVE_PREFERENCIA, activados ? 'activado' : 'silenciado');
  window.dispatchEvent(new Event(EVENTO_CAMBIO));
}

export function alCambiarPreferenciaSonido(callback: () => void) {
  window.addEventListener(EVENTO_CAMBIO, callback);
  return () => window.removeEventListener(EVENTO_CAMBIO, callback);
}

const NOTAS: Record<TipoSonido, number[]> = {
  success: [660, 880],
  error: [440, 300],
  warning: [520],
  info: [600],
};

let contexto: AudioContext | null = null;

export function reproducirSonido(tipo: TipoSonido) {
  if (!sonidosActivados()) return;
  try {
    const Contexto = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Contexto) return;
    contexto ??= new Contexto();
    const inicio = contexto.currentTime;
    NOTAS[tipo].forEach((frecuencia, i) => {
      const oscilador = contexto!.createOscillator();
      const volumen = contexto!.createGain();
      const t = inicio + i * 0.11;
      oscilador.type = 'sine';
      oscilador.frequency.value = frecuencia;
      volumen.gain.setValueAtTime(0.0001, t);
      volumen.gain.exponentialRampToValueAtTime(0.06, t + 0.015);
      volumen.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
      oscilador.connect(volumen).connect(contexto!.destination);
      oscilador.start(t);
      oscilador.stop(t + 0.18);
    });
  } catch {
    // El navegador puede bloquear el audio sin interacción previa: se ignora.
  }
}

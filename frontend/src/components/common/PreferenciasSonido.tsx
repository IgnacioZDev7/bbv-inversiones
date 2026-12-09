import { useEffect, useState } from 'react';
import {
  alCambiarPreferenciaSonido,
  guardarSonidosActivados,
  reproducirSonido,
  sonidosActivados,
} from '../../utils/sonidos';

/** Interruptor "Sonidos de notificación" (perfil y campana comparten la preferencia). */
export function useSonidosActivados(): [boolean, (valor: boolean) => void] {
  const [activados, setActivados] = useState(sonidosActivados);
  useEffect(() => alCambiarPreferenciaSonido(() => setActivados(sonidosActivados())), []);
  const cambiar = (valor: boolean) => {
    guardarSonidosActivados(valor);
    if (valor) reproducirSonido('success');
  };
  return [activados, cambiar];
}

export default function PreferenciasSonido() {
  const [activados, cambiar] = useSonidosActivados();
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <div>
        <p className="text-sm font-medium text-gray-900 dark:text-white">Sonidos de notificación</p>
        <p className="text-xs text-gray-600 dark:text-gray-400">Un sonido corto distinto para éxito y para error.</p>
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={activados}
        onClick={() => cambiar(!activados)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors ${activados ? 'bg-brand-600' : 'bg-gray-300 dark:bg-gray-600'}`}
      >
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${activados ? 'translate-x-5' : 'translate-x-0.5'}`} />
        <span className="sr-only">Sonidos de notificación</span>
      </button>
    </div>
  );
}

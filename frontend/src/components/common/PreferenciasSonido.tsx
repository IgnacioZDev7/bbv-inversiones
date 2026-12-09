import { useEffect, useState } from 'react';
import {
  alCambiarPreferenciaSonido,
  guardarSonidosActivados,
  reproducirSonido,
  sonidosActivados,
} from '../../utils/sonidos';
import Interruptor from './Interruptor';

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
      <Interruptor activo={activados} onCambiar={cambiar} etiqueta="Sonidos de notificación" />
    </div>
  );
}

import { useEffect, useState } from 'react';
import { getMetodologiaSalud, type MetodologiaSalud } from '../services/apiServices';

// La metodología no cambia durante la sesión: se pide una sola vez y se comparte.
let pedido: Promise<MetodologiaSalud> | null = null;

/** Pesos y umbrales del puntaje de salud financiera (backend); null mientras carga o si falla. */
export function useMetodologiaSalud(): MetodologiaSalud | null {
  const [metodologia, setMetodologia] = useState<MetodologiaSalud | null>(null);
  useEffect(() => {
    let vigente = true;
    pedido ??= getMetodologiaSalud().catch((error) => {
      pedido = null;
      throw error;
    });
    pedido.then((m) => vigente && setMetodologia(m)).catch(() => undefined);
    return () => {
      vigente = false;
    };
  }, []);
  return metodologia;
}

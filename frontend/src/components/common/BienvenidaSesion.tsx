import { useEffect } from 'react';
import { CLAVE_BIENVENIDA, useAuth } from '../../context/AuthContext';
import { useUIFeedback } from '../../context/UIFeedbackContext';

/**
 * Saludo breve tras iniciar sesión: un toast verde que se cierra solo, en
 * lugar de un texto fijo en cada panel. Se muestra una vez por inicio de sesión.
 */
export default function BienvenidaSesion() {
  const { user } = useAuth();
  const { notify } = useUIFeedback();

  useEffect(() => {
    if (!user || sessionStorage.getItem(CLAVE_BIENVENIDA) !== '1') return;
    sessionStorage.removeItem(CLAVE_BIENVENIDA);
    const nombre = user.first_name || user.name;
    notify(`${nombre} · ${user.role}`, 'success', 'Bienvenido');
  }, [user, notify]);

  return null;
}

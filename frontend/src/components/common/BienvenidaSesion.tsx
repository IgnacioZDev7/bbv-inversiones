import { useEffect, useState } from 'react';
import { CLAVE_BIENVENIDA, useAuth } from '../../context/AuthContext';

const DURACION_MS = 2500;

/**
 * Saludo tras iniciar sesión: tarjeta centrada sobre un fondo semitransparente,
 * con entrada fade + scale (sin animación si se prefiere movimiento reducido).
 * Se cierra sola a los 2,5 s, o antes con un clic o Esc. Una vez por inicio de
 * sesión: la marca se borra al mostrarla, así que recargar no la repite.
 */
export default function BienvenidaSesion() {
  const { user } = useAuth();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (!user || sessionStorage.getItem(CLAVE_BIENVENIDA) !== '1') return;
    sessionStorage.removeItem(CLAVE_BIENVENIDA);
    setVisible(true);
  }, [user]);

  useEffect(() => {
    if (!visible) return;
    const cerrar = () => setVisible(false);
    const temporizador = window.setTimeout(cerrar, DURACION_MS);
    const alTeclear = (e: KeyboardEvent) => e.key === 'Escape' && cerrar();
    window.addEventListener('keydown', alTeclear);
    return () => {
      window.clearTimeout(temporizador);
      window.removeEventListener('keydown', alTeclear);
    };
  }, [visible]);

  if (!visible || !user) return null;
  const nombre = user.first_name || user.name;

  return (
    <div
      className="bienvenida-fondo fixed inset-0 z-[100000] flex items-center justify-center bg-gray-900/45 p-4 backdrop-blur-[2px]"
      onClick={() => setVisible(false)}
      role="dialog"
      aria-modal="true"
      aria-labelledby="titulo-bienvenida"
    >
      <div className="bienvenida-tarjeta w-full max-w-sm rounded-2xl border border-gray-200 bg-white px-8 py-7 text-center shadow-xl dark:border-gray-700 dark:bg-gray-900">
        <img
          src="/images/logo/logo-bbv-analisis-icono.png"
          alt=""
          className="mx-auto h-14 w-14 rounded-full bg-white p-1.5 shadow-sm ring-1 ring-gray-200 dark:ring-gray-700"
        />
        <h2 id="titulo-bienvenida" className="mt-4 text-xl font-semibold text-gray-900 dark:text-white">
          Bienvenido de vuelta, {nombre}
        </h2>
        <p className="mt-1 text-sm font-medium text-brand-700 dark:text-brand-300">{user.role}</p>
      </div>
    </div>
  );
}

import { useAuth } from '../../context/AuthContext';

/**
 * Antetítulo de las páginas: muestra el rol del usuario actual, no el de la
 * ruta. Así una página compartida (Reportes, Pipeline) dice "Administrador"
 * cuando la abre el Administrador.
 */
export default function EtiquetaRol({ modulo }: { modulo?: string }) {
  const { user } = useAuth();
  const rol = user?.role ?? '';
  return (
    <p className="text-xs font-bold uppercase tracking-wide text-brand-700 dark:text-brand-300">
      {modulo ? `${rol} · ${modulo}` : rol}
    </p>
  );
}

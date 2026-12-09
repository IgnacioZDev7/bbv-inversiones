import { Navigate } from 'react-router';
import { useAuth } from '../../context/AuthContext';
import { rutaInicio } from '../../utils/navegacion';

/**
 * Raíz "/": sin sesión lleva a la landing (/inicio); con sesión, al panel
 * del rol del usuario.
 */
export default function Home() {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-white dark:bg-gray-900">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-brand-500 border-t-transparent dark:border-brand-400 dark:border-t-transparent" />
      </div>
    );
  }

  if (!user) return <Navigate to="/inicio" replace />;
  return <Navigate to={rutaInicio(user.role)} replace />;
}

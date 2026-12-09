import { useAuth } from '../../context/AuthContext';

/** Foto de perfil del usuario actual, o sus iniciales si no subió una. */
export default function AvatarUsuario({ tamano = 44 }: { tamano?: number }) {
  const { user, fotoUrl } = useAuth();
  const iniciales = `${(user?.first_name || user?.name || '?').charAt(0)}${(user?.last_name || '').charAt(0)}`.toUpperCase();

  return (
    <span
      className="inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-brand-600 font-bold text-white ring-2 ring-white dark:ring-gray-800"
      style={{ width: tamano, height: tamano, fontSize: tamano * 0.38 }}
      aria-hidden="true"
    >
      {fotoUrl ? <img src={fotoUrl} alt="" className="h-full w-full object-cover" /> : iniciales}
    </span>
  );
}

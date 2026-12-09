import { useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router';
import { useApi } from '../../hooks/useApi';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../context/ThemeContext';
import {
  actualizarPerfilPropio,
  borrarFotoPerfil,
  cambiarPassword,
  establecerPassword,
  getCurrentUser,
  subirFotoPerfil,
} from '../../services/apiServices';
import type { DatosPerfilPropio } from '../../services/apiServices';
import type { Usuario } from '../../types/api';
import AvatarUsuario from '../../components/common/AvatarUsuario';
import EtiquetaRol from '../../components/common/EtiquetaRol';
import PreferenciasSonido from '../../components/common/PreferenciasSonido';
import { mensajeErrorApi } from '../../utils/erroresApi';

const MAXIMO_FOTO_BYTES = 2 * 1024 * 1024;

const CLASE_INPUT =
  'w-full rounded-lg border border-gray-300 bg-white px-4 py-2.5 text-sm text-gray-900 focus:border-brand-500 focus:outline-hidden focus:ring-3 focus:ring-brand-500/15 disabled:cursor-not-allowed disabled:bg-gray-100 disabled:text-gray-600 dark:border-gray-700 dark:bg-gray-900 dark:text-white dark:disabled:bg-gray-800 dark:disabled:text-gray-400';
const CLASE_ETIQUETA = 'mb-1.5 block text-sm font-medium text-gray-700 dark:text-gray-300';
const CLASE_TARJETA = 'rounded-2xl border border-gray-200 bg-white p-6 shadow-theme-xs dark:border-gray-800 dark:bg-white/[0.03]';
const CLASE_BOTON =
  'inline-flex items-center justify-center rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60';

const CAMPOS: Array<{ id: keyof DatosPerfilPropio; etiqueta: string; tipo?: string; ayuda?: string }> = [
  { id: 'nombre', etiqueta: 'Nombre' },
  { id: 'apellido_paterno', etiqueta: 'Apellido paterno' },
  { id: 'apellido_materno', etiqueta: 'Apellido materno' },
  { id: 'ci', etiqueta: 'Cédula de identidad' },
  { id: 'celular', etiqueta: 'Celular', tipo: 'tel' },
  { id: 'fecha_nacimiento', etiqueta: 'Fecha de nacimiento', tipo: 'date' },
];

const datosIniciales = (u: Usuario): DatosPerfilPropio => ({
  nombre: u.nombre || '',
  apellido_paterno: u.apellido_paterno || '',
  apellido_materno: u.apellido_materno || '',
  ci: u.ci || '',
  celular: u.celular || '',
  fecha_nacimiento: u.fecha_nacimiento || '',
});

// Los vacíos van como null: CI es único y la fecha no admite "".
const limpiar = (d: DatosPerfilPropio): DatosPerfilPropio => ({
  ...d,
  ci: d.ci?.trim() || null,
  celular: d.celular?.trim() || null,
  fecha_nacimiento: d.fecha_nacimiento || null,
});

function SeccionFoto() {
  const { notify, confirm } = useUIFeedback();
  const { fotoUrl, refrescarFoto, refreshUser } = useAuth();
  const entrada = useRef<HTMLInputElement>(null);
  const [subiendo, setSubiendo] = useState(false);

  const alElegir = async (evento: React.ChangeEvent<HTMLInputElement>) => {
    const archivo = evento.target.files?.[0];
    evento.target.value = '';
    if (!archivo) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(archivo.type)) {
      notify('Usa una imagen JPG, PNG o WEBP.', 'warning');
      return;
    }
    if (archivo.size > MAXIMO_FOTO_BYTES) {
      notify('La imagen supera los 2 MB.', 'warning');
      return;
    }
    setSubiendo(true);
    try {
      await subirFotoPerfil(archivo);
      await Promise.all([refrescarFoto(), refreshUser()]);
      notify('Foto de perfil actualizada.', 'success');
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudo subir la foto.'), 'error');
    } finally {
      setSubiendo(false);
    }
  };

  const quitar = async () => {
    const ok = await confirm({ title: 'Quitar foto', message: '¿Quitar tu foto de perfil?', confirmText: 'Quitar', variant: 'danger' });
    if (!ok) return;
    try {
      await borrarFotoPerfil();
      await Promise.all([refrescarFoto(), refreshUser()]);
      notify('Foto de perfil eliminada.', 'success');
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudo quitar la foto.'), 'error');
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-5">
      <AvatarUsuario tamano={80} />
      <div className="space-y-2">
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => entrada.current?.click()} disabled={subiendo} className={CLASE_BOTON}>
            {subiendo ? 'Subiendo…' : fotoUrl ? 'Cambiar foto' : 'Subir foto'}
          </button>
          {fotoUrl && (
            <button
              type="button"
              onClick={quitar}
              className="rounded-lg border border-gray-300 px-4 py-2.5 text-sm font-medium text-gray-700 hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-white/5"
            >
              Quitar
            </button>
          )}
        </div>
        <p className="text-xs text-gray-600 dark:text-gray-400">JPG, PNG o WEBP, hasta 2 MB.</p>
      </div>
      <input ref={entrada} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={alElegir} />
    </div>
  );
}

function SeccionContrasena({ tienePassword, alCrear }: { tienePassword: boolean; alCrear: () => Promise<void> }) {
  const { notify } = useUIFeedback();
  const [actual, setActual] = useState('');
  const [nueva, setNueva] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [guardando, setGuardando] = useState(false);

  const enviar = async (evento: React.FormEvent) => {
    evento.preventDefault();
    if (nueva.length < 8) {
      notify('La contraseña debe tener al menos 8 caracteres.', 'warning');
      return;
    }
    if (nueva !== confirmacion) {
      notify('Las contraseñas no coinciden.', 'warning');
      return;
    }
    setGuardando(true);
    try {
      if (tienePassword) {
        await cambiarPassword(actual, nueva);
        notify('Contraseña actualizada.', 'success');
      } else {
        await establecerPassword(nueva);
        await alCrear();
        notify('Contraseña creada. Ya puedes entrar también con tu correo.', 'success');
      }
      setActual('');
      setNueva('');
      setConfirmacion('');
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudo guardar la contraseña.'), 'error');
    } finally {
      setGuardando(false);
    }
  };

  return (
    <form onSubmit={enviar} className="grid grid-cols-1 gap-5 md:grid-cols-2">
      {!tienePassword && (
        <p className="md:col-span-2 rounded-lg border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-900 dark:border-brand-800 dark:bg-brand-500/10 dark:text-brand-100">
          Tu cuenta entra con Google y no tiene contraseña propia. Si creas una, también podrás iniciar sesión con tu correo y esa contraseña.
        </p>
      )}
      {tienePassword && (
        <div className="md:col-span-2">
          <label htmlFor="clave-actual" className={CLASE_ETIQUETA}>Contraseña actual</label>
          <input id="clave-actual" type="password" autoComplete="current-password" value={actual} onChange={(e) => setActual(e.target.value)} className={CLASE_INPUT} required />
        </div>
      )}
      <div>
        <label htmlFor="clave-nueva" className={CLASE_ETIQUETA}>Nueva contraseña</label>
        <input id="clave-nueva" type="password" autoComplete="new-password" minLength={8} value={nueva} onChange={(e) => setNueva(e.target.value)} placeholder="Mínimo 8 caracteres" className={CLASE_INPUT} required />
      </div>
      <div>
        <label htmlFor="clave-confirmacion" className={CLASE_ETIQUETA}>Confirmar contraseña</label>
        <input id="clave-confirmacion" type="password" autoComplete="new-password" minLength={8} value={confirmacion} onChange={(e) => setConfirmacion(e.target.value)} className={CLASE_INPUT} required />
      </div>
      <div className="md:col-span-2">
        <button type="submit" disabled={guardando} className={CLASE_BOTON}>
          {guardando ? 'Guardando…' : tienePassword ? 'Cambiar contraseña' : 'Crear contraseña'}
        </button>
      </div>
    </form>
  );
}

export default function CompleteProfile() {
  const { notify } = useUIFeedback();
  const { refreshUser } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const { hash } = useLocation();
  const { data: usuario, isLoading, refetch } = useApi<Usuario>(getCurrentUser, []);
  const [datos, setDatos] = useState<DatosPerfilPropio | null>(null);
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    if (usuario) setDatos(datosIniciales(usuario));
  }, [usuario]);

  // "Configuración" del menú de usuario abre directamente las preferencias.
  useEffect(() => {
    if (hash && datos) document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash, datos]);

  const guardar = async (evento: React.FormEvent) => {
    evento.preventDefault();
    if (!datos) return;
    if (!datos.nombre.trim()) {
      notify('El nombre es obligatorio.', 'warning');
      return;
    }
    setGuardando(true);
    try {
      await actualizarPerfilPropio(limpiar(datos));
      await refreshUser();
      notify('Datos personales actualizados.', 'success');
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudieron guardar los datos.'), 'error');
    } finally {
      setGuardando(false);
    }
  };

  if (isLoading || !datos) {
    return <div className="p-10 text-gray-600 dark:text-gray-400">Cargando perfil…</div>;
  }
  if (!usuario) return null;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header>
        <EtiquetaRol />
        <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">Mi perfil</h1>
      </header>

      <section className={CLASE_TARJETA} aria-labelledby="titulo-foto">
        <h2 id="titulo-foto" className="mb-4 text-base font-semibold text-gray-900 dark:text-white">Foto y cuenta</h2>
        <SeccionFoto />
        <dl className="mt-6 grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
          <div>
            <dt className="text-gray-600 dark:text-gray-400">Correo</dt>
            <dd className="font-medium text-gray-900 dark:text-white break-all">{usuario.email}</dd>
          </div>
          <div>
            <dt className="text-gray-600 dark:text-gray-400">Usuario</dt>
            <dd className="font-medium text-gray-900 dark:text-white">{usuario.username}</dd>
          </div>
          <div>
            <dt className="text-gray-600 dark:text-gray-400">Rol</dt>
            <dd className="font-medium text-gray-900 dark:text-white">{usuario.group_names.join(', ') || '—'}</dd>
          </div>
        </dl>
      </section>

      <section className={CLASE_TARJETA} aria-labelledby="titulo-datos">
        <h2 id="titulo-datos" className="mb-4 text-base font-semibold text-gray-900 dark:text-white">Datos personales</h2>
        <form onSubmit={guardar} className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {CAMPOS.map((campo) => (
            <div key={campo.id}>
              <label htmlFor={`perfil-${campo.id}`} className={CLASE_ETIQUETA}>{campo.etiqueta}</label>
              <input
                id={`perfil-${campo.id}`}
                type={campo.tipo ?? 'text'}
                value={datos[campo.id] ?? ''}
                onChange={(e) => setDatos({ ...datos, [campo.id]: e.target.value })}
                className={CLASE_INPUT}
                required={campo.id === 'nombre'}
              />
            </div>
          ))}
          <div className="md:col-span-2">
            <button type="submit" disabled={guardando} className={CLASE_BOTON}>
              {guardando ? 'Guardando…' : 'Guardar cambios'}
            </button>
          </div>
        </form>
      </section>

      <section className={CLASE_TARJETA} aria-labelledby="titulo-seguridad">
        <h2 id="titulo-seguridad" className="mb-4 text-base font-semibold text-gray-900 dark:text-white">Contraseña</h2>
        <SeccionContrasena
          tienePassword={usuario.tiene_password !== false}
          alCrear={async () => {
            await Promise.all([refetch(), refreshUser()]);
          }}
        />
      </section>

      <section id="preferencias" className={`${CLASE_TARJETA} scroll-mt-24`} aria-labelledby="titulo-preferencias">
        <h2 id="titulo-preferencias" className="mb-4 text-base font-semibold text-gray-900 dark:text-white">Configuración</h2>
        <div className="divide-y divide-gray-200 dark:divide-gray-800">
          <div className="flex items-center justify-between gap-4 py-3">
            <div>
              <p className="text-sm font-medium text-gray-900 dark:text-white">Tema oscuro</p>
              <p className="text-xs text-gray-600 dark:text-gray-400">Se guarda en este navegador.</p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={theme === 'dark'}
              onClick={toggleTheme}
              className={`relative h-6 w-11 rounded-full transition-colors ${theme === 'dark' ? 'bg-brand-600' : 'bg-gray-300'}`}
            >
              <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${theme === 'dark' ? 'translate-x-5' : 'translate-x-0.5'}`} />
              <span className="sr-only">Tema oscuro</span>
            </button>
          </div>
          <PreferenciasSonido />
        </div>
      </section>
    </div>
  );
}

import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { Dropdown } from '../ui/dropdown/Dropdown';
import { useAuth } from '../../context/AuthContext';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import { getNotificaciones, type Notificacion } from '../../services/apiServices';
import { useSonidosActivados } from '../common/PreferenciasSonido';

const INTERVALO_MS = 60_000;
const MAXIMO_VISTAS = 200;

const COLOR_NIVEL: Record<Notificacion['nivel'], string> = {
  success: 'bg-emerald-500',
  error: 'bg-red-500',
  warning: 'bg-amber-500',
  info: 'bg-brand-500',
};

const claveVistas = (idUsuario: string) => `gedecon-notificaciones-vistas-${idUsuario}`;

function leerVistas(idUsuario: string): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(claveVistas(idUsuario)) ?? '[]'));
  } catch {
    return new Set();
  }
}

function guardarVistas(idUsuario: string, ids: Set<string>) {
  localStorage.setItem(claveVistas(idUsuario), JSON.stringify([...ids].slice(-MAXIMO_VISTAS)));
}

function haceCuanto(fecha: string): string {
  const minutos = Math.round((Date.now() - new Date(fecha).getTime()) / 60_000);
  if (minutos < 1) return 'Hace un momento';
  if (minutos < 60) return `Hace ${minutos} min`;
  const horas = Math.round(minutos / 60);
  if (horas < 24) return `Hace ${horas} h`;
  const dias = Math.round(horas / 24);
  return `Hace ${dias} día${dias !== 1 ? 's' : ''}`;
}

function IconoCampana() {
  return (
    <svg className="fill-current" width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M10.75 2.29248C10.75 1.87827 10.4143 1.54248 10 1.54248C9.58583 1.54248 9.25004 1.87827 9.25004 2.29248V2.83613C6.08266 3.20733 3.62504 5.9004 3.62504 9.16748V14.4591H3.33337C2.91916 14.4591 2.58337 14.7949 2.58337 15.2091C2.58337 15.6234 2.91916 15.9591 3.33337 15.9591H4.37504H15.625H16.6667C17.0809 15.9591 17.4167 15.6234 17.4167 15.2091C17.4167 14.7949 17.0809 14.4591 16.6667 14.4591H16.375V9.16748C16.375 5.9004 13.9174 3.20733 10.75 2.83613V2.29248ZM14.875 14.4591V9.16748C14.875 6.47509 12.6924 4.29248 10 4.29248C7.30765 4.29248 5.12504 6.47509 5.12504 9.16748V14.4591H14.875ZM8.00004 17.7085C8.00004 18.1228 8.33583 18.4585 8.75004 18.4585H11.25C11.6643 18.4585 12 18.1228 12 17.7085C12 17.2943 11.6643 16.9585 11.25 16.9585H8.75004C8.33583 16.9585 8.00004 17.2943 8.00004 17.7085Z"
      />
    </svg>
  );
}

/** Campana de la cabecera: eventos del rol, con aviso sonoro de los nuevos. */
export default function NotificationDropdown() {
  const { user } = useAuth();
  const { notify } = useUIFeedback();
  const [sonidos, cambiarSonidos] = useSonidosActivados();
  const [abierta, setAbierta] = useState(false);
  const [items, setItems] = useState<Notificacion[]>([]);
  const [vistas, setVistas] = useState<Set<string>>(new Set());
  const [error, setError] = useState(false);
  const conocidas = useRef<Set<string> | null>(null);

  const idUsuario = user?.id ?? '';

  useEffect(() => {
    if (idUsuario) setVistas(leerVistas(idUsuario));
    conocidas.current = null;
  }, [idUsuario]);

  const cargar = useCallback(async () => {
    try {
      const nuevas = await getNotificaciones();
      setError(false);
      setItems(nuevas);
      // En la primera carga no se avisa: solo lo que llega mientras la sesión está abierta.
      if (conocidas.current) {
        const recientes = nuevas.filter((n) => !conocidas.current!.has(n.id));
        if (recientes.length === 1) notify(recientes[0].mensaje, recientes[0].nivel, recientes[0].titulo);
        else if (recientes.length > 1) notify(`${recientes.length} notificaciones nuevas.`, 'info', 'Notificaciones');
      }
      conocidas.current = new Set(nuevas.map((n) => n.id));
    } catch {
      setError(true);
    }
  }, [notify]);

  useEffect(() => {
    if (!idUsuario) return;
    cargar();
    const intervalo = window.setInterval(cargar, INTERVALO_MS);
    return () => window.clearInterval(intervalo);
  }, [idUsuario, cargar]);

  const sinLeer = items.filter((n) => !vistas.has(n.id)).length;

  const alternar = () => {
    const abrir = !abierta;
    setAbierta(abrir);
    if (abrir && sinLeer > 0 && idUsuario) {
      const todas = new Set([...vistas, ...items.map((n) => n.id)]);
      setVistas(todas);
      guardarVistas(idUsuario, todas);
    }
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={alternar}
        aria-label={sinLeer > 0 ? `Notificaciones: ${sinLeer} sin leer` : 'Notificaciones'}
        aria-expanded={abierta}
        className="dropdown-toggle relative flex h-11 w-11 items-center justify-center rounded-full border border-gray-200 bg-white text-gray-600 transition-colors hover:bg-gray-100 hover:text-gray-800 dark:border-gray-800 dark:bg-gray-900 dark:text-gray-400 dark:hover:bg-gray-800 dark:hover:text-white"
      >
        {sinLeer > 0 && (
          <span className="absolute -right-0.5 -top-0.5 z-10 flex h-5 min-w-5 items-center justify-center rounded-full bg-acento px-1 text-[10px] font-bold text-white">
            {sinLeer > 9 ? '9+' : sinLeer}
          </span>
        )}
        <IconoCampana />
      </button>
      <Dropdown
        isOpen={abierta}
        onClose={() => setAbierta(false)}
        className="absolute -right-[240px] mt-[17px] flex max-h-[480px] w-[350px] flex-col rounded-2xl border border-gray-200 bg-white p-3 shadow-theme-lg dark:border-gray-800 dark:bg-gray-dark sm:w-[361px] lg:right-0"
      >
        <div className="mb-2 flex items-center justify-between gap-3 border-b border-gray-100 pb-3 dark:border-gray-700">
          <h2 className="text-base font-semibold text-gray-900 dark:text-white">Notificaciones</h2>
          <button
            type="button"
            role="switch"
            aria-checked={sonidos}
            onClick={() => cambiarSonidos(!sonidos)}
            title={sonidos ? 'Silenciar sonidos' : 'Activar sonidos'}
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium text-gray-700 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-white/5"
          >
            <span aria-hidden="true">{sonidos ? '🔔' : '🔕'}</span>
            {sonidos ? 'Sonido activado' : 'Silenciado'}
          </button>
        </div>

        <ul className="custom-scrollbar flex flex-col overflow-y-auto">
          {error && items.length === 0 && (
            <li className="px-3 py-6 text-center text-sm text-gray-600 dark:text-gray-400">
              No se pudieron cargar las notificaciones.
            </li>
          )}
          {!error && items.length === 0 && (
            <li className="px-3 py-6 text-center text-sm text-gray-600 dark:text-gray-400">
              Sin novedades en los últimos 7 días.
            </li>
          )}
          {items.map((n) => {
            const contenido = (
              <>
                <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${COLOR_NIVEL[n.nivel]}`} aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-semibold text-gray-900 dark:text-white">{n.titulo}</span>
                  {n.mensaje && (
                    <span className="block truncate text-xs text-gray-600 dark:text-gray-400" title={n.mensaje}>
                      {n.mensaje}
                    </span>
                  )}
                  <span className="mt-0.5 block text-[11px] text-gray-500 dark:text-gray-400">{haceCuanto(n.fecha)}</span>
                </span>
              </>
            );
            const clases = 'flex gap-3 rounded-lg border-b border-gray-100 px-3 py-2.5 dark:border-gray-800';
            return (
              <li key={n.id}>
                {n.enlace ? (
                  <Link to={n.enlace} onClick={() => setAbierta(false)} className={`${clases} hover:bg-gray-50 dark:hover:bg-white/5`}>
                    {contenido}
                  </Link>
                ) : (
                  <div className={clases}>{contenido}</div>
                )}
              </li>
            );
          })}
        </ul>
      </Dropdown>
    </div>
  );
}

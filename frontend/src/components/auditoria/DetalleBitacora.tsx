import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { Cargando, MensajeInfo } from '../proyeccion/ui';
import { useConsulta } from '../../hooks/useConsulta';
import { getEntradaBitacora } from '../../services/apiServices';
import { formatoFechaHora } from '../../utils/formatoBolivia';
import type { AccionBitacora, DetalleBitacora as Detalle } from '../../types/auditoria';
import { COLOR_ACCION, SEVERIDAD_ACCION, describirNavegador, nombreAutor, type Severidad } from './etiquetas';

interface DetalleBitacoraProps {
  /** Evento a mostrar; null = diálogo cerrado. */
  idEntrada: number | null;
  onCerrar: () => void;
}

// ── Estilos por tipo de acción y severidad ─────────────────────────

const TONO: Record<string, { icono: string; fondo: string }> = {
  success: { icono: 'text-emerald-700 dark:text-emerald-300', fondo: 'bg-emerald-50 dark:bg-emerald-500/15' },
  error: { icono: 'text-red-700 dark:text-red-300', fondo: 'bg-red-50 dark:bg-red-500/15' },
  warning: { icono: 'text-amber-700 dark:text-amber-300', fondo: 'bg-amber-50 dark:bg-amber-500/15' },
  info: { icono: 'text-brand-700 dark:text-brand-200', fondo: 'bg-brand-50 dark:bg-brand-500/15' },
  primary: { icono: 'text-brand-800 dark:text-brand-200', fondo: 'bg-brand-100 dark:bg-brand-500/20' },
  light: { icono: 'text-gray-700 dark:text-gray-200', fondo: 'bg-gray-100 dark:bg-white/10' },
  dark: { icono: 'text-gray-800 dark:text-gray-100', fondo: 'bg-gray-200 dark:bg-white/15' },
};

const ESTILO_SEVERIDAD: Record<Severidad, string> = {
  Baja: 'border-gray-300 text-gray-700 dark:border-gray-600 dark:text-gray-300',
  Media: 'border-brand-300 text-brand-800 dark:border-brand-700 dark:text-brand-200',
  Alta: 'border-amber-400 text-amber-800 dark:border-amber-500/60 dark:text-amber-300',
  Crítica: 'border-red-400 text-red-800 dark:border-red-500/60 dark:text-red-300',
};

// Trazos SVG (24×24) por familia de acción.
const TRAZO = {
  alta: 'M12 5v14M5 12h14',
  baja: 'M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 002 2h6a2 2 0 002-2l1-12M9 7V4h6v3',
  edicion: 'M4 20h4L18.5 9.5a2.8 2.8 0 00-4-4L4 16v4zM13.5 6.5l4 4',
  sesion: 'M15 3h4a2 2 0 012 2v14a2 2 0 01-2 2h-4M10 17l5-5-5-5M15 12H3',
  seguridad: 'M12 3l8 3v6c0 4.5-3.4 8.4-8 9-4.6-.6-8-4.5-8-9V6l8-3zM12 8v4M12 16h.01',
  datos: 'M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3',
  consulta: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6z',
  proceso: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z',
  revision: 'M9 12l2 2 4-4M12 3l2.4 1.8 3-.1.9 2.9 2.4 1.8-1 2.8 1 2.8-2.4 1.8-.9 2.9-3-.1L12 21l-2.4-1.8-3 .1-.9-2.9-2.4-1.8 1-2.8-1-2.8 2.4-1.8.9-2.9 3 .1L12 3z',
} as const;

const FAMILIA: Record<AccionBitacora, keyof typeof TRAZO> = {
  ALTA: 'alta',
  BAJA: 'baja',
  MODIFICACION: 'edicion',
  CAMBIO_ROL: 'seguridad',
  CAMBIO_CONTRASENA: 'seguridad',
  LOGIN: 'sesion',
  LOGOUT: 'sesion',
  LOGIN_FALLIDO: 'seguridad',
  ACCESO_DENEGADO: 'seguridad',
  PROCESO: 'proceso',
  CONSULTA: 'consulta',
  EXPORTACION: 'datos',
  RESPALDO_GENERADO: 'datos',
  RESPALDO_DESCARGADO: 'datos',
  RESPALDO_RESTAURADO: 'datos',
  REVISION: 'revision',
};

function Icono({ trazo, clase = 'size-5' }: { trazo: string; clase?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className={clase} aria-hidden="true">
      <path d={trazo} />
    </svg>
  );
}

// ── Valores legibles (sin JSON crudo) ──────────────────────────────

const ETIQUETA_CLAVE: Record<string, string> = {
  formato: 'Formato',
  filtros: 'Filtros aplicados',
  total_registros: 'Registros exportados',
};

const legibleClave = (clave: string) =>
  ETIQUETA_CLAVE[clave] ?? clave.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());

function ValorLegible({ valor }: { valor: unknown }): ReactNode {
  if (valor === null || valor === undefined || valor === '') return <span className="italic text-gray-500 dark:text-gray-400">Sin valor</span>;
  if (typeof valor === 'boolean') return valor ? 'Sí' : 'No';
  if (typeof valor === 'number') return valor.toLocaleString('es-BO');
  if (Array.isArray(valor)) {
    if (valor.length === 0) return <span className="italic text-gray-500 dark:text-gray-400">Ninguno</span>;
    if (valor.every((v) => typeof v !== 'object' || v === null)) return valor.map(String).join(', ');
    return (
      <ul className="space-y-1">
        {valor.map((v, i) => <li key={i}><ValorLegible valor={v} /></li>)}
      </ul>
    );
  }
  if (typeof valor === 'object') {
    const entradas = Object.entries(valor as Record<string, unknown>);
    if (entradas.length === 0) return <span className="italic text-gray-500 dark:text-gray-400">Ninguno</span>;
    return (
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        {entradas.map(([clave, v]) => (
          <div key={clave} className="contents">
            <dt className="text-gray-600 dark:text-gray-400">{legibleClave(clave)}</dt>
            <dd className="min-w-0 break-words"><ValorLegible valor={v} /></dd>
          </div>
        ))}
      </dl>
    );
  }
  return <span className="whitespace-pre-wrap break-words">{String(valor)}</span>;
}

// ── Bloques ───────────────────────────────────────────────────────

function Bloque({ titulo, trazo, children }: { titulo: string; trazo: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-gray-200 p-4 dark:border-gray-800">
      <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-400">
        <Icono trazo={trazo} clase="size-4" />
        {titulo}
      </h3>
      <dl className="mt-3 space-y-2 text-sm">{children}</dl>
    </section>
  );
}

function Fila({ etiqueta, children }: { etiqueta: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap justify-between gap-x-3">
      <dt className="text-gray-600 dark:text-gray-400">{etiqueta}</dt>
      <dd className="min-w-0 break-words text-right font-medium text-gray-900 dark:text-white">{children}</dd>
    </div>
  );
}

function haceCuanto(fecha: string) {
  const minutos = Math.round((Date.now() - new Date(fecha).getTime()) / 60_000);
  if (minutos < 1) return 'hace un momento';
  if (minutos < 60) return `hace ${minutos} min`;
  const horas = Math.round(minutos / 60);
  if (horas < 24) return `hace ${horas} h`;
  const dias = Math.round(horas / 24);
  return `hace ${dias} día${dias !== 1 ? 's' : ''}`;
}

function Cambios({ detalle }: { detalle: Detalle }) {
  if (detalle.cambios.length === 0) {
    return <MensajeInfo>Este evento no registra valores de campos.</MensajeInfo>;
  }
  const soloNuevo = detalle.cambios.every((c) => c.anterior === null || c.anterior === undefined);
  return (
    <div className="overflow-hidden rounded-xl border border-gray-200 dark:border-gray-800">
      <div className="grid grid-cols-[minmax(8rem,12rem)_1fr_1fr] bg-gray-50 text-xs font-semibold uppercase tracking-wide text-gray-600 dark:bg-white/[0.03] dark:text-gray-400">
        <span className="px-3 py-2">Campo</span>
        <span className="px-3 py-2">{soloNuevo ? '—' : 'Valor anterior'}</span>
        <span className="px-3 py-2">Valor nuevo</span>
      </div>
      {detalle.cambios.map((cambio) => (
        <div key={cambio.campo} className="grid grid-cols-[minmax(8rem,12rem)_1fr_1fr] border-t border-gray-200 text-sm dark:border-gray-800">
          <span className="break-words px-3 py-2.5 font-medium text-gray-900 dark:text-white">{legibleClave(cambio.campo)}</span>
          <div className="min-w-0 bg-red-50/70 px-3 py-2.5 text-red-900 dark:bg-red-500/10 dark:text-red-200">
            <span className="sr-only">Antes: </span>
            <ValorLegible valor={cambio.anterior} />
          </div>
          <div className="min-w-0 bg-emerald-50/70 px-3 py-2.5 text-emerald-900 dark:bg-emerald-500/10 dark:text-emerald-200">
            <span className="sr-only">Después: </span>
            <ValorLegible valor={cambio.nuevo} />
          </div>
        </div>
      ))}
    </div>
  );
}

function exportarEvento(detalle: Detalle) {
  const blob = new Blob([JSON.stringify(detalle, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = `evento-auditoria-${detalle.id_bitacora}.json`;
  enlace.click();
  URL.revokeObjectURL(url);
}

const BOTON_SECUNDARIO =
  'rounded-lg border border-gray-200 px-3 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-white/[0.05]';

function Cabecera({ detalle, idTitulo }: { detalle: Detalle; idTitulo: string }) {
  const tono = TONO[COLOR_ACCION[detalle.accion] ?? 'light'];
  const severidad = SEVERIDAD_ACCION[detalle.accion] ?? 'Media';
  return (
    <div className="flex items-start gap-4">
      <span className={`flex size-12 shrink-0 items-center justify-center rounded-xl ${tono.fondo} ${tono.icono}`}>
        <Icono trazo={TRAZO[FAMILIA[detalle.accion] ?? 'consulta']} clase="size-6" />
      </span>
      <div className="min-w-0">
        <h1 id={idTitulo} className="text-lg font-bold text-gray-900 dark:text-white">{detalle.accion_display}</h1>
        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-gray-600 dark:text-gray-400">
          <span className={`rounded-full border px-2 py-0.5 font-semibold ${ESTILO_SEVERIDAD[severidad]}`}>
            Severidad {severidad.toLowerCase()}
          </span>
          <span>Evento #{detalle.id_bitacora}</span>
          <span aria-hidden="true">·</span>
          <span>{detalle.modulo_display}</span>
        </div>
      </div>
    </div>
  );
}

function Contenido({ detalle }: { detalle: Detalle }) {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Bloque titulo="Quién" trazo="M20 21a8 8 0 10-16 0M12 13a4 4 0 100-8 4 4 0 000 8z">
          <Fila etiqueta="Usuario">{nombreAutor(detalle.usuario_nombre, detalle.usuario)}</Fila>
          <Fila etiqueta="Rol">{detalle.rol || 'Sin rol'}</Fila>
        </Bloque>
        <Bloque titulo="Cuándo" trazo="M12 7v5l3 2M21 12a9 9 0 11-18 0 9 9 0 0118 0z">
          <Fila etiqueta="Fecha y hora">
            <time dateTime={detalle.fecha}>{formatoFechaHora(detalle.fecha, { conSegundos: true })}</time>
          </Fila>
          <Fila etiqueta="Antigüedad">{haceCuanto(detalle.fecha)}</Fila>
        </Bloque>
        <Bloque titulo="Dónde" trazo="M12 21s7-6.2 7-11.5A7 7 0 005 9.5C5 14.8 12 21 12 21zM12 12a2.5 2.5 0 100-5 2.5 2.5 0 000 5z">
          <Fila etiqueta="Dirección IP"><span className="font-mono">{detalle.ip || 'Sin datos'}</span></Fila>
          <Fila etiqueta="Navegador"><span title={detalle.user_agent || undefined}>{describirNavegador(detalle.user_agent)}</span></Fila>
          <Fila etiqueta="Origen">{detalle.origen_display}</Fila>
        </Bloque>
        <Bloque titulo="Qué" trazo="M9 12h6M9 16h6M17 21H7a2 2 0 01-2-2V5a2 2 0 012-2h6l6 6v10a2 2 0 01-2 2z">
          <Fila etiqueta="Módulo">{detalle.modulo_display}</Fila>
          <Fila etiqueta="Tabla"><span className="font-mono text-xs">{detalle.tabla}</span></Fila>
          <Fila etiqueta="Registro">{detalle.id_registro || 'Sin registro'}</Fila>
        </Bloque>
      </div>

      {detalle.descripcion && (
        <p className="rounded-xl bg-gray-50 p-3 text-sm text-gray-800 dark:bg-white/[0.03] dark:text-gray-200">{detalle.descripcion}</p>
      )}

      <div>
        <h2 className="mb-2 text-sm font-semibold text-gray-900 dark:text-white">Cambios</h2>
        <Cambios detalle={detalle} />
      </div>
    </div>
  );
}

/** Diálogo modal nativo con el detalle legible del evento. */
export default function DetalleBitacora({ idEntrada, onCerrar }: DetalleBitacoraProps) {
  const dialogo = useRef<HTMLDialogElement>(null);
  const idTitulo = useId();
  const [copiado, setCopiado] = useState(false);
  const { datos, cargando, error, recargar } = useConsulta<Detalle>(
    idEntrada === null ? null : () => getEntradaBitacora(idEntrada),
    [idEntrada],
  );

  useEffect(() => {
    const elemento = dialogo.current;
    if (!elemento) return;
    if (idEntrada !== null && !elemento.open) elemento.showModal();
    if (idEntrada === null && elemento.open) elemento.close();
    setCopiado(false);
  }, [idEntrada]);

  const copiarId = async () => {
    if (idEntrada === null) return;
    try {
      await navigator.clipboard.writeText(String(idEntrada));
      setCopiado(true);
      window.setTimeout(() => setCopiado(false), 2000);
    } catch {
      setCopiado(false);
    }
  };

  return (
    <dialog
      ref={dialogo}
      aria-labelledby={idTitulo}
      onClose={onCerrar}
      // Cierre al hacer clic fuera donde el navegador lo soporta; Esc funciona siempre.
      {...({ closedby: 'any' } as Record<string, string>)}
      className="m-auto w-[min(56rem,calc(100vw-2rem))] max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-2xl border border-gray-200 bg-white p-0 text-gray-800 shadow-xl dark:border-gray-800 dark:bg-gray-900 dark:text-white/90"
    >
      <div className="sticky top-0 z-10 flex flex-wrap items-start justify-between gap-4 border-b border-gray-200 bg-white px-5 py-4 dark:border-gray-800 dark:bg-gray-900">
        {datos ? (
          <Cabecera detalle={datos} idTitulo={idTitulo} />
        ) : (
          <h1 id={idTitulo} className="text-lg font-bold text-gray-900 dark:text-white">
            Evento de auditoría{idEntrada !== null ? ` #${idEntrada}` : ''}
          </h1>
        )}
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={copiarId} disabled={idEntrada === null} className={BOTON_SECUNDARIO}>
            <span aria-live="polite">{copiado ? 'ID copiado' : 'Copiar ID'}</span>
          </button>
          <button type="button" onClick={() => datos && exportarEvento(datos)} disabled={!datos} className={`${BOTON_SECUNDARIO} disabled:opacity-50`}>
            Exportar
          </button>
          <form method="dialog">
            <button type="submit" autoFocus className={BOTON_SECUNDARIO}>
              Cerrar
            </button>
          </form>
        </div>
      </div>
      <div className="p-5">
        {cargando && <Cargando texto="Cargando el evento…" alto="h-40" />}
        {error && (
          <MensajeInfo tono="error">
            {error}{' '}
            <button type="button" onClick={recargar} className="font-semibold underline">Reintentar</button>
          </MensajeInfo>
        )}
        {datos && <Contenido detalle={datos} />}
      </div>
    </dialog>
  );
}

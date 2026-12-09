import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useAuth } from '../../context/AuthContext';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import {
  aprobarPeriodo,
  avisarRevisionActualizada,
  decidirVerificacion,
  getDetalleRevision,
  rechazarRevision,
} from '../../services/apiServices';
import {
  CAMPOS_TOTALES,
  ETIQUETA_ESTADO_VERIFICACION,
  ETIQUETA_GRUPO,
  ETIQUETA_HALLAZGO,
  ETIQUETA_RESULTADO_REVISION,
  ETIQUETA_TOTAL,
} from '../../types/revision';
import type {
  CampoTotal,
  Confianza,
  CuentaRevision,
  DatosDecision,
  DetalleRevision,
  EstadoVerificacion,
  GrupoCuenta,
} from '../../types/revision';
import { formatoFechaHora, formatoNumero } from '../../utils/formatoBolivia';
import { mensajeErrorApi } from '../../utils/erroresApi';
import VisorPdf from './VisorPdf';

// ──────────────────────────────────────────────────────────────
// Utilidades
// ──────────────────────────────────────────────────────────────

const numero = (v: number | null | undefined) => (v === null || v === undefined ? '—' : formatoNumero(v, 2));

/** Acepta "1.234,56" (es-BO), "1234,56" o "1234.56". Devuelve null si no es un número. */
export function leerNumero(texto: string): number | null {
  const limpio = texto.trim().replace(/\s/g, '');
  if (!limpio) return null;
  const normalizado = limpio.includes(',') ? limpio.replace(/\./g, '').replace(',', '.') : limpio;
  if (!/^-?\d+(\.\d+)?$/.test(normalizado)) return null;
  const valor = Number(normalizado);
  return Number.isFinite(valor) ? valor : null;
}

const ORDEN_GRUPOS: GrupoCuenta[] = [
  'ACTIVO_CORRIENTE',
  'ACTIVO_NO_CORRIENTE',
  'PASIVO_CORRIENTE',
  'PASIVO_NO_CORRIENTE',
  'PATRIMONIO',
  'OTRAS',
];

const RUBRO_DE_GRUPO: Record<GrupoCuenta, 'activo' | 'pasivo' | 'patrimonio' | null> = {
  ACTIVO_CORRIENTE: 'activo',
  ACTIVO_NO_CORRIENTE: 'activo',
  PASIVO_CORRIENTE: 'pasivo',
  PASIVO_NO_CORRIENTE: 'pasivo',
  PATRIMONIO: 'patrimonio',
  OTRAS: null,
};

const ESTILO_CONFIANZA: Record<Confianza, { etiqueta: string; clase: string }> = {
  CONFIABLE: {
    etiqueta: 'Confiable',
    clase: 'bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:ring-emerald-500/30',
  },
  REVISAR: {
    etiqueta: 'Revisar',
    clase: 'bg-amber-50 text-amber-900 ring-amber-200 dark:bg-amber-500/15 dark:text-amber-200 dark:ring-amber-500/30',
  },
  INCONSISTENTE: {
    etiqueta: 'Inconsistente',
    clase: 'bg-red-50 text-red-800 ring-red-200 dark:bg-red-500/15 dark:text-red-200 dark:ring-red-500/30',
  },
};

const pendiente = (confianza: Confianza, estado: EstadoVerificacion) => confianza !== 'CONFIABLE' && estado === 'PENDIENTE';

const botonAccion =
  'rounded-md px-2 py-1 text-xs font-semibold text-gray-700 hover:bg-gray-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-500 disabled:opacity-50 dark:text-gray-200 dark:hover:bg-white/10';

// ──────────────────────────────────────────────────────────────
// Piezas
// ──────────────────────────────────────────────────────────────

function ChipConfianza({ confianza, motivos }: { confianza: Confianza; motivos: string[] }) {
  const estilo = ESTILO_CONFIANZA[confianza];
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${estilo.clase}`}
      title={motivos.length ? motivos.join('\n') : 'Sin hallazgos en las reglas de validación'}
    >
      {estilo.etiqueta}
    </span>
  );
}

function ChipEstado({ estado }: { estado: EstadoVerificacion }) {
  if (estado === 'PENDIENTE') return null;
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-semibold text-brand-800 dark:bg-brand-500/15 dark:text-brand-100">
      <svg className="h-3 w-3" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" className="animar-trazo" />
      </svg>
      {ETIQUETA_ESTADO_VERIFICACION[estado]}
    </span>
  );
}

/** Campo numérico inline con validación; Enter guarda y Escape cancela. */
function EdicionInline({
  inicial,
  etiqueta,
  alCambiar,
  alGuardar,
  alCancelar,
}: {
  inicial: number | null;
  etiqueta: string;
  alCambiar?: (valor: number | null) => void;
  alGuardar: (valor: number) => Promise<void>;
  alCancelar: () => void;
}) {
  const [texto, setTexto] = useState(inicial === null ? '' : String(inicial).replace('.', ','));
  const [guardando, setGuardando] = useState(false);
  const valor = leerNumero(texto);
  const invalido = texto.trim() !== '' && valor === null;

  const guardar = async () => {
    if (valor === null || guardando) return;
    setGuardando(true);
    try {
      await alGuardar(valor);
    } catch {
      // El error ya se notificó; la edición queda abierta para corregir.
    } finally {
      setGuardando(false);
    }
  };

  return (
    <span className="flex flex-wrap items-center justify-end gap-1.5">
      <input
        autoFocus
        inputMode="decimal"
        aria-label={`Nuevo valor de ${etiqueta}`}
        aria-invalid={invalido}
        value={texto}
        onChange={(e) => {
          setTexto(e.target.value);
          alCambiar?.(leerNumero(e.target.value));
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') guardar();
          if (e.key === 'Escape') alCancelar();
        }}
        className={`w-36 rounded-md border bg-white px-2 py-1 text-right font-mono text-sm text-gray-900 outline-none focus:ring-2 dark:bg-gray-900 dark:text-white ${
          invalido ? 'border-red-500 focus:ring-red-500/30' : 'border-gray-300 focus:ring-brand-500/30 dark:border-gray-600'
        }`}
      />
      <button type="button" onClick={guardar} disabled={valor === null || guardando} className="rounded-md bg-brand-600 px-2 py-1 text-xs font-bold text-white hover:bg-brand-700 disabled:opacity-50">
        {guardando ? '…' : 'Guardar'}
      </button>
      <button type="button" onClick={alCancelar} className={botonAccion}>
        Cancelar
      </button>
      {invalido && <span className="w-full text-right text-[11px] font-semibold text-red-700 dark:text-red-300">Ingresa un número (p. ej. 1.234,56).</span>}
    </span>
  );
}

function ValorConOriginal({ valor, original }: { valor: number | null; original: number | null }) {
  const cambiado = original !== null && original !== valor;
  return (
    <span className="flex flex-col items-end leading-tight">
      {cambiado && (
        <span className="font-mono text-[11px] text-gray-500 line-through dark:text-gray-400" title="Valor extraído del PDF">
          {numero(original)}
        </span>
      )}
      <span className={`font-mono text-sm ${valor !== null && valor < 0 ? 'text-red-700 dark:text-red-300' : 'text-gray-900 dark:text-white'}`}>
        {numero(valor)}
      </span>
    </span>
  );
}

interface FilaPartidaProps {
  codigo: string;
  nombre: string;
  valor: number | null;
  original: number | null;
  confianza: Confianza;
  motivos: string[];
  estado: EstadoVerificacion;
  puedeDecidir: boolean;
  signoSugerido: boolean;
  descartable: boolean;
  editando: boolean;
  ocupado: boolean;
  alEditar: () => void;
  alCancelarEdicion: () => void;
  alCambiarBorrador?: (valor: number | null) => void;
  alDecidir: (accion: 'CONFIRMAR' | 'APLICAR_SIGNO' | 'DESCARTAR') => void;
  alGuardar: (valor: number) => Promise<void>;
}

function FilaPartida(p: FilaPartidaProps) {
  const porResolver = pendiente(p.confianza, p.estado);
  return (
    <li className={`flex flex-col gap-2 px-4 py-2.5 sm:flex-row sm:items-center ${porResolver ? 'bg-amber-50/60 dark:bg-amber-500/[0.06]' : ''}`}>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          {p.codigo && <span className="font-mono text-xs text-gray-600 dark:text-gray-400">{p.codigo}</span>}
          <span className="text-sm text-gray-900 dark:text-gray-100">{p.nombre}</span>
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-1.5">
          <ChipConfianza confianza={p.confianza} motivos={p.motivos} />
          <ChipEstado estado={p.estado} />
          {p.motivos[0] && p.confianza !== 'CONFIABLE' && (
            <span className="truncate text-[11px] text-gray-600 dark:text-gray-400" title={p.motivos.join('\n')}>
              {p.motivos[0]}
            </span>
          )}
        </div>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">
        {p.editando ? (
          <EdicionInline inicial={p.valor} etiqueta={p.nombre} alCambiar={p.alCambiarBorrador} alGuardar={p.alGuardar} alCancelar={p.alCancelarEdicion} />
        ) : (
          <ValorConOriginal valor={p.valor} original={p.original} />
        )}
        {p.puedeDecidir && !p.editando && (
          <div className="flex flex-wrap justify-end gap-0.5">
            <button type="button" className={botonAccion} disabled={p.ocupado || p.estado !== 'PENDIENTE'} onClick={() => p.alDecidir('CONFIRMAR')}>
              Confirmar
            </button>
            <button type="button" className={botonAccion} disabled={p.ocupado} onClick={p.alEditar}>
              Editar
            </button>
            {p.signoSugerido && (
              <button type="button" className={botonAccion} disabled={p.ocupado || p.estado === 'SIGNO_APLICADO'} onClick={() => p.alDecidir('APLICAR_SIGNO')}>
                Aplicar signo sugerido
              </button>
            )}
            {p.descartable && (
              <button
                type="button"
                className={`${botonAccion} text-red-700 hover:bg-red-50 dark:text-red-300 dark:hover:bg-red-500/10`}
                disabled={p.ocupado}
                onClick={() => p.alDecidir('DESCARTAR')}
              >
                Descartar
              </button>
            )}
          </div>
        )}
      </div>
    </li>
  );
}

function Acordeon({
  id,
  titulo,
  resumen,
  abierto,
  alAlternar,
  children,
}: {
  id: string;
  titulo: string;
  resumen: ReactNode;
  abierto: boolean;
  alAlternar: () => void;
  children: ReactNode;
}) {
  const reducir = useReducedMotion();
  return (
    <section className="overflow-hidden rounded-2xl border border-gray-200 bg-white dark:border-gray-800 dark:bg-white/[0.03]">
      <h3>
        <button
          type="button"
          onClick={alAlternar}
          aria-expanded={abierto}
          aria-controls={`panel-${id}`}
          className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-gray-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-500 dark:hover:bg-white/5"
        >
          <svg className={`h-4 w-4 shrink-0 text-gray-500 transition-transform motion-reduce:transition-none ${abierto ? 'rotate-90' : ''}`} viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <path d="M7 4l6 6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span className="text-sm font-bold text-gray-900 dark:text-white">{titulo}</span>
          <span className="ml-auto flex flex-wrap items-center justify-end gap-2 text-xs text-gray-700 dark:text-gray-300">{resumen}</span>
        </button>
      </h3>
      <AnimatePresence initial={false}>
        {abierto && (
          <motion.div
            id={`panel-${id}`}
            initial={reducir ? false : { height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={reducir ? { opacity: 0 } : { height: 0, opacity: 0 }}
            transition={{ duration: reducir ? 0 : 0.2 }}
          >
            <div className="border-t border-gray-200 dark:border-gray-800">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}

function ModalMotivo({ alCerrar, alConfirmar }: { alCerrar: () => void; alConfirmar: (motivo: string) => Promise<void> }) {
  const [motivo, setMotivo] = useState('');
  const [enviando, setEnviando] = useState(false);
  return (
    <div className="fixed inset-0 z-[100000] flex items-center justify-center bg-gray-900/50 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="titulo-rechazo">
      <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl dark:bg-gray-800">
        <h2 id="titulo-rechazo" className="text-lg font-bold text-gray-900 dark:text-white">Rechazar periodo</h2>
        <p className="mt-2 text-sm text-gray-700 dark:text-gray-300">
          El reporte quedará en estado Error y no se usará en indicadores, gráficos ni en el entrenamiento.
        </p>
        <label className="mt-4 block text-sm font-medium text-gray-800 dark:text-gray-200">
          Motivo del rechazo
          <textarea
            autoFocus
            value={motivo}
            onChange={(e) => setMotivo(e.target.value)}
            rows={3}
            maxLength={1000}
            className="mt-1.5 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
          />
        </label>
        <p className="mt-2 text-xs text-gray-600 dark:text-gray-400">El rechazo queda en la bitácora con el motivo, el usuario y la fecha.</p>
        <div className="mt-5 flex justify-end gap-3">
          <button type="button" onClick={alCerrar} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-gray-700">
            Cancelar
          </button>
          <button
            type="button"
            disabled={!motivo.trim() || enviando}
            onClick={async () => {
              setEnviando(true);
              try {
                await alConfirmar(motivo.trim());
              } finally {
                setEnviando(false);
              }
            }}
            className="rounded-lg bg-red-700 px-4 py-2 text-sm font-bold text-white hover:bg-red-800 disabled:opacity-60"
          >
            {enviando ? 'Guardando…' : 'Rechazar periodo'}
          </button>
        </div>
      </div>
    </div>
  );
}

function FormularioAgregar({ alAgregar, alCancelar }: { alAgregar: (d: { codigo: string; nombre: string; valor: number }) => Promise<void>; alCancelar: () => void }) {
  const [codigo, setCodigo] = useState('');
  const [nombre, setNombre] = useState('');
  const [valor, setValor] = useState('');
  const [enviando, setEnviando] = useState(false);
  const numeroValido = leerNumero(valor);
  const codigoValido = /^[123]\d{0,6}$/.test(codigo);
  const entrada = 'mt-1 w-full rounded-md border border-gray-300 bg-white px-2 py-1.5 text-sm text-gray-900 dark:border-gray-600 dark:bg-gray-900 dark:text-white';
  return (
    <form
      className="grid grid-cols-1 gap-3 rounded-2xl border border-dashed border-brand-300 bg-brand-25 p-4 sm:grid-cols-[8rem_1fr_10rem_auto] dark:border-brand-500/40 dark:bg-brand-500/5"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!codigoValido || !nombre.trim() || numeroValido === null) return;
        setEnviando(true);
        try {
          await alAgregar({ codigo, nombre: nombre.trim(), valor: numeroValido });
        } finally {
          setEnviando(false);
        }
      }}
    >
      <label className="text-xs font-semibold text-gray-700 dark:text-gray-300">
        Código
        <input value={codigo} onChange={(e) => setCodigo(e.target.value.replace(/\D/g, '').slice(0, 7))} inputMode="numeric" className={`${entrada} font-mono`} aria-invalid={codigo !== '' && !codigoValido} />
      </label>
      <label className="text-xs font-semibold text-gray-700 dark:text-gray-300">
        Nombre de la cuenta
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} maxLength={255} className={entrada} />
      </label>
      <label className="text-xs font-semibold text-gray-700 dark:text-gray-300">
        Valor
        <input value={valor} onChange={(e) => setValor(e.target.value)} inputMode="decimal" className={`${entrada} text-right font-mono`} aria-invalid={valor !== '' && numeroValido === null} />
      </label>
      <div className="flex items-end gap-2">
        <button type="submit" disabled={enviando || !codigoValido || !nombre.trim() || numeroValido === null} className="rounded-md bg-brand-600 px-3 py-1.5 text-sm font-bold text-white hover:bg-brand-700 disabled:opacity-50">
          Agregar
        </button>
        <button type="button" onClick={alCancelar} className={botonAccion}>
          Cancelar
        </button>
      </div>
      {codigo !== '' && !codigoValido && (
        <p className="text-xs font-semibold text-red-700 sm:col-span-4 dark:text-red-300">El código empieza con 1 (activo), 2 (pasivo) o 3 (patrimonio) y tiene hasta 7 dígitos.</p>
      )}
    </form>
  );
}

// ──────────────────────────────────────────────────────────────
// Componente principal
// ──────────────────────────────────────────────────────────────

export interface VerificacionReporteProps {
  idReporte: number;
  /** "Ver extracción": sin acciones aunque el reporte admita decisiones. */
  soloLectura?: boolean;
  /** Contenido sobre el título (p. ej. la navegación "Periodo 2 de 5" del asistente). */
  encabezado?: ReactNode;
  /** Se aprobó o se rechazó el periodo. */
  alResolver?: (resultado: 'APROBADO' | 'RECHAZADO', detalle: DetalleRevision) => void;
  /** Cada vez que cambia el detalle (carga o decisión). */
  alCambiar?: (detalle: DetalleRevision) => void;
}

type Borrador = { clave: string; valor: number | null } | null;

/**
 * Verificación de un reporte: PDF original a la izquierda y las cuentas
 * extraídas a la derecha, agrupadas, con etiqueta de confianza y acciones.
 * Es el único componente de verificación: lo usan la pantalla
 * /reportes/:id/revision (cola de Revisión) y el paso 3 del asistente.
 */
export default function VerificacionReporte({ idReporte, soloLectura = false, encabezado, alResolver, alCambiar }: VerificacionReporteProps) {
  const { user } = useAuth();
  const { notify, confirm } = useUIFeedback();
  const reducir = useReducedMotion();
  const [detalle, setDetalle] = useState<DetalleRevision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [editando, setEditando] = useState<string | null>(null);
  const [borrador, setBorrador] = useState<Borrador>(null);
  const [filtro, setFiltro] = useState<'todas' | 'revisables'>('todas');
  const [busqueda, setBusqueda] = useState('');
  const [abiertos, setAbiertos] = useState<Set<string>>(new Set(['TOTALES', ...ORDEN_GRUPOS]));
  const [agregando, setAgregando] = useState(false);
  const [rechazando, setRechazando] = useState(false);

  const actualizar = useCallback(
    (nuevo: DetalleRevision) => {
      setDetalle(nuevo);
      alCambiar?.(nuevo);
    },
    [alCambiar],
  );

  useEffect(() => {
    let vigente = true;
    setDetalle(null);
    setError(null);
    setEditando(null);
    setBorrador(null);
    getDetalleRevision(idReporte)
      .then((d) => vigente && actualizar(d))
      .catch((e) => vigente && setError(mensajeErrorApi(e, 'No se pudo cargar el reporte.')));
    return () => {
      vigente = false;
    };
    // `actualizar` cambia si cambia el callback del padre; solo se recarga por reporte.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idReporte]);

  const tieneRol = user?.role === 'Administrador' || user?.role === 'Analista';
  const puedeDecidir = Boolean(detalle && tieneRol && !soloLectura && detalle.verificacion.editable);

  // Ecuación y sumas por rubro recalculadas en vivo con el valor que se está editando.
  const enVivo = useMemo(() => {
    if (!detalle) return null;
    const total = (campo: CampoTotal) =>
      borrador?.clave === `total:${campo}` && borrador.valor !== null ? borrador.valor : detalle.totales[campo];
    const activo = total('total_activo');
    const pasivo = total('total_pasivo');
    const patrimonio = total('total_patrimonio');
    const diferencia = activo === null || pasivo === null || patrimonio === null ? null : activo - (pasivo + patrimonio);
    const cuadra = diferencia !== null && Math.abs(diferencia) <= detalle.ecuacion.tolerancia;
    const valorCuenta = (c: CuentaRevision) =>
      borrador?.clave === `cuenta:${c.id_cuenta}` && borrador.valor !== null ? borrador.valor : c.valor;
    const rubros = (['activo', 'pasivo', 'patrimonio'] as const).map((rubro) => {
      const cuentas = detalle.cuentas.filter((c) => RUBRO_DE_GRUPO[c.grupo] === rubro);
      const suma = cuentas.reduce((s, c) => s + valorCuenta(c), 0);
      const totalRubro = total(`total_${rubro}` as CampoTotal);
      const dif = totalRubro === null || cuentas.length === 0 ? null : suma - totalRubro;
      const tolerancia = Math.max(detalle.ecuacion.tolerancia, 0.5 * cuentas.length);
      return { rubro, suma, total: totalRubro, diferencia: dif, cuadra: dif === null || Math.abs(dif) <= tolerancia };
    });
    return { activo, pasivo, patrimonio, diferencia, cuadra, rubros };
  }, [detalle, borrador]);

  const decidir = async (datos: DatosDecision, exito?: string) => {
    setOcupado(true);
    try {
      const nuevo = await decidirVerificacion(idReporte, datos);
      actualizar(nuevo);
      setEditando(null);
      setBorrador(null);
      avisarRevisionActualizada();
      if (exito) notify(exito, 'success');
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudo guardar la decisión.'), 'error');
      throw e;
    } finally {
      setOcupado(false);
    }
  };
  const decidirSinPropagar = (datos: DatosDecision, exito?: string) => decidir(datos, exito).catch(() => undefined);

  const decidirCuenta = async (cuenta: CuentaRevision, accion: 'CONFIRMAR' | 'APLICAR_SIGNO' | 'DESCARTAR') => {
    if (accion === 'DESCARTAR') {
      const ok = await confirm({
        title: 'Descartar cuenta',
        message: `¿Descartar la cuenta ${cuenta.codigo} «${cuenta.nombre}» (${numero(cuenta.valor)})? Se quita del reporte y queda registrada en la bitácora.`,
        confirmText: 'Descartar',
      });
      if (!ok) return;
    }
    await decidirSinPropagar({ accion, id_cuenta: cuenta.id_cuenta });
  };

  const aprobar = async () => {
    setOcupado(true);
    try {
      const nuevo = await aprobarPeriodo(idReporte);
      actualizar(nuevo);
      avisarRevisionActualizada();
      notify('Periodo aprobado: los indicadores se recalcularon.', 'success');
      alResolver?.('APROBADO', nuevo);
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudo aprobar el periodo.'), 'error');
    } finally {
      setOcupado(false);
    }
  };

  const rechazar = async (motivo: string) => {
    try {
      const nuevo = await rechazarRevision(idReporte, motivo);
      actualizar(nuevo);
      setRechazando(false);
      avisarRevisionActualizada();
      notify('Periodo rechazado: no se usará.', 'warning');
      alResolver?.('RECHAZADO', nuevo);
    } catch (e) {
      notify(mensajeErrorApi(e, 'No se pudo rechazar el periodo.'), 'error');
    }
  };

  if (error) {
    return <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-800 dark:bg-red-900/30 dark:text-red-300">{error}</div>;
  }
  if (!detalle || !enVivo) {
    return (
      <div className="space-y-4" aria-busy="true">
        {encabezado}
        <div className="h-[60vh] animate-pulse rounded-2xl bg-gray-100 motion-reduce:animate-none dark:bg-gray-800" />
      </div>
    );
  }

  const { verificacion, totales_verificacion: totalesVerif } = detalle;
  const consulta = busqueda.trim().toLowerCase();
  const coincide = (codigo: string, nombre: string, confianza: Confianza) =>
    (filtro === 'todas' || confianza !== 'CONFIABLE') &&
    (!consulta || codigo.toLowerCase().includes(consulta) || nombre.toLowerCase().includes(consulta));

  const sugerencia = detalle.sugerencias[0];
  const revisado = detalle.revision.resultado;
  const pendientes = verificacion.pendientes;
  const motivoBloqueo = !enVivo.cuadra
    ? 'La ecuación contable debe cuadrar'
    : pendientes > 0
      ? `Resuelve ${pendientes} cuenta${pendientes !== 1 ? 's' : ''}`
      : undefined;

  const alternar = (clave: string) =>
    setAbiertos((previo) => {
      const nuevo = new Set(previo);
      if (nuevo.has(clave)) nuevo.delete(clave);
      else nuevo.add(clave);
      return nuevo;
    });

  const filasTotales = CAMPOS_TOTALES.filter((campo) => coincide('', ETIQUETA_TOTAL[campo], totalesVerif[campo].confianza));
  const pendientesTotales = CAMPOS_TOTALES.filter((c) => pendiente(totalesVerif[c].confianza, totalesVerif[c].estado_verificacion)).length;

  return (
    <div className="space-y-4">
      {encabezado}

      <div className="flex flex-col gap-2 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900 dark:text-white">
            {detalle.empresa.nombre} · {detalle.gestion}-T{detalle.trimestre ?? '—'}
          </h2>
          <p className="mt-0.5 text-sm text-gray-600 dark:text-gray-400">
            {detalle.empresa.codigo_bbv} · Valores en {detalle.unidad === 'MILES_BS' ? 'miles de bolivianos' : 'la unidad del PDF'}
            {!puedeDecidir && ' · Solo lectura'}
          </p>
        </div>
      </div>

      {revisado && (
        <div className="rounded-xl border border-gray-200 bg-gray-50 px-4 py-3 text-sm text-gray-800 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200">
          <strong>{ETIQUETA_RESULTADO_REVISION[revisado]}</strong> por {detalle.revision.revisado_por ?? '—'}
          {detalle.revision.revisado_en && ` el ${formatoFechaHora(detalle.revision.revisado_en)}`}
          {detalle.revision.comentario && <> · «{detalle.revision.comentario}»</>}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {/* Izquierda: PDF original */}
        <section className="h-[50vh] overflow-hidden rounded-2xl border border-gray-200 bg-white xl:sticky xl:top-20 xl:h-[78vh] dark:border-gray-800 dark:bg-gray-900" aria-label="PDF original">
          <VisorPdf idReporte={idReporte} tienePdf={detalle.tiene_pdf} urlOrigen={detalle.url_pdf} />
        </section>

        {/* Derecha: cuentas extraídas */}
        <section className="space-y-3" aria-label="Cuentas extraídas">
          {puedeDecidir && (
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={pendientes > 0 ? 'pendiente' : 'listo'}
                initial={reducir ? false : { opacity: 0, y: -6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={reducir ? { opacity: 0 } : { opacity: 0, y: 6 }}
                transition={{ duration: reducir ? 0 : 0.18 }}
                role="status"
                className={`flex items-center gap-3 rounded-2xl border px-4 py-3 text-sm font-semibold ${
                  pendientes > 0
                    ? 'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-100'
                    : 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-100'
                }`}
              >
                {pendientes > 0 ? (
                  <>Verificación pendiente: resuelve {pendientes} cuenta{pendientes !== 1 ? 's' : ''}</>
                ) : (
                  <>
                    <svg className="h-5 w-5" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                      <path d="M4 10.5l4 4 8-9" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" className="animar-trazo" />
                    </svg>
                    Todo verificado
                  </>
                )}
              </motion.div>
            </AnimatePresence>
          )}

          {/* Ecuación contable recalculada en vivo */}
          <div
            className={`rounded-2xl border p-4 transition-colors motion-reduce:transition-none ${
              enVivo.cuadra ? 'border-emerald-300 bg-emerald-50 dark:border-emerald-700 dark:bg-emerald-500/10' : 'border-red-300 bg-red-50 dark:border-red-700 dark:bg-red-500/10'
            }`}
            aria-live="polite"
          >
            <p className={`text-sm font-bold ${enVivo.cuadra ? 'text-emerald-900 dark:text-emerald-200' : 'text-red-800 dark:text-red-200'}`}>
              Validación: Activo − (Pasivo + Patrimonio) = {numero(enVivo.diferencia)} · tolerancia ±{detalle.ecuacion.tolerancia} por redondeo
            </p>
            <p className="mt-1 font-mono text-xs text-gray-800 dark:text-gray-200">
              {numero(enVivo.activo)} − ({numero(enVivo.pasivo)} + {numero(enVivo.patrimonio)})
            </p>
            {!enVivo.cuadra && (
              <p className="mt-1 text-xs font-semibold text-red-800 dark:text-red-200">
                No cuadra: diferencia de {numero(enVivo.diferencia)}.
              </p>
            )}
            {borrador && <p className="mt-1 text-[11px] text-gray-700 dark:text-gray-300">Vista previa con el valor que estás editando.</p>}
          </div>

          {(detalle.hallazgos.length > 0 || detalle.observaciones.length > 0) && (
            <details className="rounded-2xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-700 dark:bg-amber-500/10">
              <summary className="cursor-pointer text-sm font-bold text-amber-900 dark:text-amber-100">
                Hallazgos de la validación ({detalle.hallazgos.length})
              </summary>
              <ul className="mt-2 space-y-1.5 text-sm text-gray-800 dark:text-gray-200">
                {detalle.hallazgos.map((h, i) => (
                  <li key={`h-${i}`}>
                    <span className="font-semibold">{ETIQUETA_HALLAZGO[h.tipo] ?? h.tipo}:</span> {h.detalle}
                  </li>
                ))}
                {detalle.observaciones.map((o, i) => (
                  <li key={`o-${i}`} className="text-gray-700 dark:text-gray-300">{o}</li>
                ))}
              </ul>
            </details>
          )}

          {sugerencia && (
            <div className="rounded-2xl border border-brand-300 bg-brand-50 p-4 dark:border-brand-700 dark:bg-brand-500/10">
              <h3 className="text-sm font-bold text-brand-900 dark:text-brand-100">Signo dudoso: sugerencia del sistema</h3>
              <p className="mt-1 text-sm text-gray-800 dark:text-gray-200">{sugerencia.descripcion}</p>
              {puedeDecidir && (
                <button
                  type="button"
                  disabled={ocupado}
                  onClick={() => decidirSinPropagar({ accion: 'APLICAR_SUGERENCIA', indice: 0 }, 'Signo sugerido aplicado a los totales y a las cuentas pendientes.')}
                  className="mt-3 rounded-lg bg-brand-600 px-3 py-1.5 text-sm font-bold text-white hover:bg-brand-700 disabled:opacity-60"
                >
                  Aplicar signo sugerido a todo el rubro
                </button>
              )}
            </div>
          )}

          {/* Filtros */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-gray-300 p-0.5 dark:border-gray-700" role="group" aria-label="Filtrar cuentas">
              {(
                [
                  ['todas', `Todas (${verificacion.total})`],
                  ['revisables', `Solo revisables (${verificacion.revisables})`],
                ] as const
              ).map(([valor, texto]) => (
                <button
                  key={valor}
                  type="button"
                  aria-pressed={filtro === valor}
                  onClick={() => setFiltro(valor)}
                  className={`rounded-md px-3 py-1 text-xs font-semibold ${
                    filtro === valor ? 'bg-brand-600 text-white' : 'text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-white/10'
                  }`}
                >
                  {texto}
                </button>
              ))}
            </div>
            <label className="min-w-[12rem] flex-1">
              <span className="sr-only">Buscar cuenta</span>
              <input
                type="search"
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
                placeholder="Buscar por código o nombre…"
                className="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm text-gray-900 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
              />
            </label>
            {puedeDecidir && (
              <button type="button" onClick={() => setAgregando(true)} className="rounded-lg border border-brand-300 px-3 py-1.5 text-xs font-bold text-brand-800 hover:bg-brand-50 dark:border-brand-500/50 dark:text-brand-100 dark:hover:bg-brand-500/10">
                + Agregar cuenta
              </button>
            )}
          </div>

          {agregando && (
            <FormularioAgregar
              alCancelar={() => setAgregando(false)}
              alAgregar={async (d) => {
                await decidirSinPropagar({ accion: 'AGREGAR', ...d }, `Cuenta ${d.codigo} agregada.`);
                setAgregando(false);
              }}
            />
          )}

          {/* Totales del balance */}
          {filasTotales.length > 0 && (
            <Acordeon
              id="TOTALES"
              titulo="Totales del balance"
              abierto={abiertos.has('TOTALES')}
              alAlternar={() => alternar('TOTALES')}
              resumen={
                <>
                  <span>{CAMPOS_TOTALES.length} totales</span>
                  {pendientesTotales > 0 && <span className="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-900 dark:bg-amber-500/20 dark:text-amber-100">{pendientesTotales} por resolver</span>}
                </>
              }
            >
              <ul className="divide-y divide-gray-200 dark:divide-gray-800">
                {filasTotales.map((campo) => {
                  const fila = totalesVerif[campo];
                  const clave = `total:${campo}`;
                  return (
                    <FilaPartida
                      key={campo}
                      codigo=""
                      nombre={ETIQUETA_TOTAL[campo]}
                      valor={detalle.totales[campo]}
                      original={fila.valor_original}
                      confianza={fila.confianza}
                      motivos={fila.motivos}
                      estado={fila.estado_verificacion}
                      puedeDecidir={puedeDecidir}
                      signoSugerido={fila.valor_sugerido !== null}
                      descartable={false}
                      editando={editando === clave}
                      ocupado={ocupado}
                      alEditar={() => setEditando(clave)}
                      alCancelarEdicion={() => {
                        setEditando(null);
                        setBorrador(null);
                      }}
                      alCambiarBorrador={(valor) => setBorrador({ clave, valor })}
                      alDecidir={(accion) => accion !== 'DESCARTAR' && decidirSinPropagar({ accion, campo })}
                      alGuardar={(valor) => decidir({ accion: 'EDITAR', campo, valor })}
                    />
                  );
                })}
              </ul>
            </Acordeon>
          )}

          {/* Cuentas agrupadas */}
          {ORDEN_GRUPOS.map((grupo) => {
            const delGrupo = detalle.cuentas.filter((c) => c.grupo === grupo);
            if (delGrupo.length === 0) return null;
            const visibles = delGrupo.filter((c) => coincide(c.codigo, c.nombre, c.confianza));
            if (visibles.length === 0) return null;
            const porResolver = delGrupo.filter((c) => pendiente(c.confianza, c.estado_verificacion)).length;
            const rubro = RUBRO_DE_GRUPO[grupo];
            const sumaRubro = rubro ? enVivo.rubros.find((r) => r.rubro === rubro) : undefined;
            return (
              <Acordeon
                key={grupo}
                id={grupo}
                titulo={ETIQUETA_GRUPO[grupo]}
                abierto={abiertos.has(grupo)}
                alAlternar={() => alternar(grupo)}
                resumen={
                  <>
                    <span>
                      {delGrupo.length} cuenta{delGrupo.length !== 1 ? 's' : ''}
                    </span>
                    {porResolver > 0 && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-900 dark:bg-amber-500/20 dark:text-amber-100">{porResolver} por resolver</span>
                    )}
                    {sumaRubro && !sumaRubro.cuadra && (grupo === 'ACTIVO_NO_CORRIENTE' || grupo === 'PASIVO_NO_CORRIENTE' || grupo === 'PATRIMONIO') && (
                      <span className="rounded-full bg-red-100 px-2 py-0.5 font-semibold text-red-800 dark:bg-red-500/20 dark:text-red-100" title={`Suma de cuentas ${numero(sumaRubro.suma)} · total ${numero(sumaRubro.total)}`}>
                        Suma del {rubro} ≠ total ({numero(sumaRubro.diferencia)})
                      </span>
                    )}
                  </>
                }
              >
                <ul className="divide-y divide-gray-200 dark:divide-gray-800">
                  {visibles.map((cuenta) => {
                    const clave = `cuenta:${cuenta.id_cuenta}`;
                    return (
                      <FilaPartida
                        key={cuenta.id_cuenta}
                        codigo={cuenta.codigo}
                        nombre={cuenta.nombre}
                        valor={cuenta.valor}
                        original={cuenta.valor_original}
                        confianza={cuenta.confianza}
                        motivos={cuenta.motivos}
                        estado={cuenta.estado_verificacion}
                        puedeDecidir={puedeDecidir}
                        signoSugerido={cuenta.signo_sugerido}
                        descartable
                        editando={editando === clave}
                        ocupado={ocupado}
                        alEditar={() => setEditando(clave)}
                        alCancelarEdicion={() => {
                          setEditando(null);
                          setBorrador(null);
                        }}
                        alCambiarBorrador={(valor) => setBorrador({ clave, valor })}
                        alDecidir={(accion) => decidirCuenta(cuenta, accion)}
                        alGuardar={(valor) => decidir({ accion: 'EDITAR', id_cuenta: cuenta.id_cuenta, valor })}
                      />
                    );
                  })}
                </ul>
              </Acordeon>
            );
          })}
          {detalle.cuentas.length === 0 && (
            <p className="rounded-2xl border border-gray-200 p-4 text-sm text-gray-700 dark:border-gray-800 dark:text-gray-300">
              La extracción no trajo cuentas de detalle; verifica los totales del balance.
            </p>
          )}
        </section>
      </div>

      {puedeDecidir && (
        <div className="sticky bottom-0 z-10 flex flex-wrap items-center justify-end gap-3 rounded-2xl border border-gray-200 bg-white/95 p-4 shadow-theme-lg backdrop-blur dark:border-gray-800 dark:bg-gray-900/95">
          {motivoBloqueo && <span className="mr-auto text-xs font-semibold text-gray-700 dark:text-gray-300">{motivoBloqueo} para aprobar.</span>}
          <button
            type="button"
            onClick={() => setRechazando(true)}
            disabled={ocupado}
            className="rounded-lg border border-red-300 px-4 py-2 text-sm font-bold text-red-700 hover:bg-red-50 disabled:opacity-60 dark:border-red-700 dark:text-red-300 dark:hover:bg-red-500/10"
          >
            Rechazar periodo
          </button>
          <button
            type="button"
            onClick={aprobar}
            disabled={ocupado || Boolean(motivoBloqueo) || editando !== null}
            title={motivoBloqueo}
            className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-bold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            Aprobar periodo
          </button>
        </div>
      )}

      {rechazando && <ModalMotivo alCerrar={() => setRechazando(false)} alConfirmar={rechazar} />}
    </div>
  );
}

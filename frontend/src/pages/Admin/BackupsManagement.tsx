import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import DetalleRespaldo, { autorRespaldo } from '../../components/respaldos/DetalleRespaldo';
import { useApi } from '../../hooks/useApi';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import {
  listBackups,
  createBackup,
  downloadBackup,
  restoreBackup,
  getApiErrorMessage,
} from '../../services/apiServices';
import type { BackupFile, ModuloRespaldo, TipoRespaldo } from '../../services/apiServices';
import { formatBytes } from '../../utils/fileDownload';

const MODULOS: { valor: ModuloRespaldo; etiqueta: string; detalle: string }[] = [
  { valor: 'usuarios_roles', etiqueta: 'Usuarios y roles', detalle: 'Usuarios, grupos, perfiles, direcciones y géneros' },
  { valor: 'empresas_sectores', etiqueta: 'Empresas y sectores', detalle: 'Sectores y empresas' },
  { valor: 'reportes', etiqueta: 'Reportes', detalle: 'Reportes financieros y sus cuentas' },
  { valor: 'indicadores', etiqueta: 'Indicadores', detalle: 'Catálogo, indicadores y valores' },
  { valor: 'bitacora', etiqueta: 'Bitácora', detalle: 'Solo como archivo: la bitácora no se restaura' },
];

const ETIQUETA_MODULO = Object.fromEntries(MODULOS.map((m) => [m.valor, m.etiqueta])) as Record<
  ModuloRespaldo,
  string
>;

const SkeletonRow: React.FC = () => (
  <tr>
    {[1, 2, 3, 4, 5, 6].map((i) => (
      <td key={i} className="px-6 py-4">
        <div className="h-4 rounded bg-gray-100 dark:bg-gray-700 animate-pulse" />
      </td>
    ))}
  </tr>
);

const Spinner: React.FC<{ className?: string }> = ({ className = 'h-4 w-4' }) => (
  <svg className={`${className} animate-spin`} fill="none" viewBox="0 0 24 24" aria-hidden="true">
    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
    <path
      className="opacity-75"
      fill="currentColor"
      d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
    />
  </svg>
);

const formatBackupDate = (iso: string): string => {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString('es-BO', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

const describirContenido = (backup: BackupFile): string => {
  if (backup.tipo === 'completo') return backup.motivo ? 'Completo (seguridad)' : 'Completo';
  return backup.modulos.map((m) => ETIQUETA_MODULO[m] ?? m).join(', ') || 'Parcial';
};

interface DialogoRestaurarProps {
  respaldo: BackupFile | null;
  restaurando: boolean;
  onConfirmar: (respaldo: BackupFile, confirmacion: string) => void;
  onCerrar: () => void;
}

/**
 * Doble confirmación de la restauración: el diálogo modal (nativo, con foco
 * inicial en Cancelar) y además escribir exactamente el nombre del archivo.
 */
const DialogoRestaurar: React.FC<DialogoRestaurarProps> = ({ respaldo, restaurando, onConfirmar, onCerrar }) => {
  const id = useId();
  const dialogo = useRef<HTMLDialogElement>(null);
  const [texto, setTexto] = useState('');

  useEffect(() => {
    const elemento = dialogo.current;
    if (!elemento) return;
    if (respaldo && !elemento.open) {
      setTexto('');
      elemento.showModal();
    } else if (!respaldo && elemento.open) {
      elemento.close();
    }
  }, [respaldo]);

  const coincide = respaldo !== null && texto === respaldo.nombre;

  return (
    <dialog
      ref={dialogo}
      aria-labelledby={`${id}-titulo`}
      aria-describedby={`${id}-descripcion`}
      onClose={onCerrar}
      onCancel={(e) => {
        if (restaurando) e.preventDefault();
      }}
      className="w-full max-w-lg rounded-2xl border border-gray-200 bg-white p-0 text-gray-800 shadow-xl [overscroll-behavior:contain] backdrop:bg-gray-900/50 backdrop:[overflow:hidden] backdrop:[overscroll-behavior:contain] dark:border-gray-700 dark:bg-gray-900 dark:text-white/90"
    >
      {respaldo && (
        <form
          className="space-y-4 p-6"
          onSubmit={(e) => {
            e.preventDefault();
            if (coincide && !restaurando) onConfirmar(respaldo, texto);
          }}
        >
          <h2 id={`${id}-titulo`} className="text-lg font-bold text-gray-900 dark:text-white">
            Restaurar respaldo
          </h2>
          <div id={`${id}-descripcion`} className="space-y-2 text-sm text-gray-600 dark:text-gray-300">
            <p>
              Se cargarán los datos de <span className="font-mono font-semibold">{respaldo.nombre}</span>{' '}
              ({describirContenido(respaldo)}). Los registros del archivo sobrescriben a los actuales con el
              mismo identificador.
            </p>
            <p>
              Antes de restaurar se generará automáticamente un respaldo completo de seguridad. La bitácora de
              auditoría no se restaura.
            </p>
          </div>
          <div>
            <label htmlFor={`${id}-confirmacion`} className="mb-1.5 block text-xs font-semibold text-gray-600 dark:text-gray-300">
              Para confirmar, escriba el nombre del archivo
            </label>
            <input
              id={`${id}-confirmacion`}
              type="text"
              autoComplete="off"
              spellCheck={false}
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
              placeholder={respaldo.nombre}
              className="w-full rounded-xl border border-gray-200 bg-gray-50 px-3 py-2 font-mono text-sm outline-none focus:border-brand-300 focus:ring-2 focus:ring-brand-500/20 dark:border-gray-700 dark:bg-gray-800"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              autoFocus
              disabled={restaurando}
              onClick={() => dialogo.current?.close()}
              className="rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-300"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={!coincide || restaurando}
              className="inline-flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-bold text-white hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {restaurando && <Spinner />}
              {restaurando ? 'Restaurando…' : 'Restaurar'}
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
};

const BackupsManagement: React.FC = () => {
  const id = useId();
  const { notify, confirm, alertModal } = useUIFeedback();
  const [generating, setGenerating] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [tipo, setTipo] = useState<TipoRespaldo>('completo');
  const [modulos, setModulos] = useState<ModuloRespaldo[]>([]);
  const [aRestaurar, setARestaurar] = useState<BackupFile | null>(null);
  const [restaurando, setRestaurando] = useState(false);
  const [enDetalle, setEnDetalle] = useState<string | null>(null);
  const [filtros, setFiltros] = useState({ desde: '', hasta: '', tipo: '', usuario: '', modulo: '' });

  const { data, isLoading, error, refetch } = useApi<BackupFile[]>(() => listBackups(), []);

  const todos = useMemo(() => data ?? [], [data]);
  const usuarios = useMemo(
    () => [...new Set(todos.map((b) => b.usuario).filter(Boolean))].sort(),
    [todos],
  );
  const backups = useMemo(
    () =>
      todos.filter((b) => {
        const dia = (b.fecha || b.created_at).slice(0, 10);
        if (filtros.desde && dia < filtros.desde) return false;
        if (filtros.hasta && dia > filtros.hasta) return false;
        if (filtros.tipo && b.tipo !== filtros.tipo) return false;
        if (filtros.usuario && b.usuario !== filtros.usuario) return false;
        // Un respaldo completo incluye todos los módulos.
        if (filtros.modulo && b.tipo === 'parcial' && !b.modulos.includes(filtros.modulo as ModuloRespaldo)) return false;
        return true;
      }),
    [todos, filtros],
  );
  const hayFiltros = Object.values(filtros).some(Boolean);
  const espacioTotal = todos.reduce((suma, b) => suma + b.tamano_bytes, 0);
  const ultimo = todos[0];
  const cambiarFiltro = (campo: keyof typeof filtros) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setFiltros((actual) => ({ ...actual, [campo]: e.target.value }));
  const parcialSinModulos = tipo === 'parcial' && modulos.length === 0;

  const alternarModulo = (modulo: ModuloRespaldo) =>
    setModulos((actuales) =>
      actuales.includes(modulo) ? actuales.filter((m) => m !== modulo) : [...actuales, modulo],
    );

  const handleCreateBackup = async () => {
    const descripcion =
      tipo === 'completo'
        ? 'Se generará un respaldo completo de la base de datos. El proceso puede tardar unos segundos y el archivo puede superar los 10 MB.'
        : `Se generará un respaldo parcial de: ${modulos.map((m) => ETIQUETA_MODULO[m]).join(', ')}.`;
    const ok = await confirm({
      title: 'Generar respaldo',
      message: `${descripcion} ¿Desea continuar?`,
      confirmText: 'Generar respaldo',
    });
    if (!ok) return;

    setGenerating(true);
    try {
      const resultado = await createBackup(tipo, modulos);
      notify(
        `Respaldo "${resultado.nombre}" generado correctamente (${formatBytes(resultado.tamano_bytes)}).`,
        'success',
      );
      refetch();
    } catch (err) {
      notify(await getApiErrorMessage(err, 'No se pudo generar el respaldo.'), 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (backup: BackupFile) => {
    setDownloading(backup.nombre);
    try {
      const filename = await downloadBackup(backup.nombre);
      notify(`Descarga iniciada: ${filename}`, 'success');
    } catch (err) {
      notify(await getApiErrorMessage(err, 'No se pudo descargar el respaldo.'), 'error');
    } finally {
      setDownloading(null);
    }
  };

  const handleRestore = async (backup: BackupFile, confirmacion: string) => {
    setRestaurando(true);
    try {
      const resultado = await restoreBackup(backup.nombre, confirmacion);
      setARestaurar(null);
      refetch();
      await alertModal({
        variant: 'success',
        title: 'Respaldo restaurado',
        message:
          `Se restauraron ${resultado.restaurados} registros desde ${resultado.nombre}. ` +
          `Respaldo de seguridad previo: ${resultado.respaldo_seguridad}.` +
          (resultado.excluidos_bitacora
            ? ` Se omitieron ${resultado.excluidos_bitacora} filas de la bitácora (no se restaura).`
            : ''),
      });
    } catch (err) {
      notify(await getApiErrorMessage(err, 'No se pudo restaurar el respaldo.'), 'error');
    } finally {
      setRestaurando(false);
    }
  };

  const claseOpcionTipo = (activo: boolean) =>
    `flex cursor-pointer items-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-semibold transition-colors ${
      activo
        ? 'border-brand-500 bg-brand-50 text-brand-700 dark:bg-brand-500/10 dark:text-brand-300'
        : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-300'
    }`;

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-6">
      <div>
        <p className="text-xs font-bold uppercase tracking-wide text-brand-500">Administración</p>
        <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">Respaldos de base de datos</h1>
      </div>

      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-3" aria-busy={isLoading}>
        {[
          ['Respaldos disponibles', isLoading ? '…' : todos.length.toLocaleString('es-BO'), ''],
          [
            'Último respaldo',
            isLoading ? '…' : ultimo ? formatBackupDate(ultimo.fecha || ultimo.created_at) : 'Ninguno',
            ultimo ? `${describirContenido(ultimo)} · ${autorRespaldo(ultimo.usuario)}` : '',
          ],
          ['Espacio usado', isLoading ? '…' : formatBytes(espacioTotal), 'Suma de todos los archivos'],
        ].map(([etiqueta, valor, detalle]) => (
          <div key={etiqueta} className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm dark:border-gray-700 dark:bg-gray-800">
            <dt className="text-sm text-gray-600 dark:text-gray-400">{etiqueta}</dt>
            <dd className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">{valor}</dd>
            {detalle && <dd className="mt-1 truncate text-xs text-gray-600 dark:text-gray-400">{detalle}</dd>}
          </div>
        ))}
      </dl>

      <section
        aria-labelledby={`${id}-nuevo`}
        className="space-y-4 rounded-2xl border border-gray-100 bg-white p-5 shadow-sm dark:border-gray-700 dark:bg-gray-800"
      >
        <h2 id={`${id}-nuevo`} className="text-sm font-bold uppercase tracking-wider text-gray-900 dark:text-white">
          Nuevo respaldo
        </h2>
        <fieldset>
          <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
            Tipo
          </legend>
          <div className="flex flex-wrap gap-2">
            {(['completo', 'parcial'] as TipoRespaldo[]).map((opcion) => (
              <label key={opcion} className={claseOpcionTipo(tipo === opcion)}>
                <input
                  type="radio"
                  name={`${id}-tipo`}
                  value={opcion}
                  checked={tipo === opcion}
                  onChange={() => setTipo(opcion)}
                  className="accent-brand-500"
                />
                {opcion === 'completo' ? 'Completo' : 'Parcial (por módulos)'}
              </label>
            ))}
          </div>
        </fieldset>

        {tipo === 'parcial' && (
          <fieldset aria-describedby={`${id}-ayuda-modulos`}>
            <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
              Módulos
            </legend>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {MODULOS.map((modulo) => (
                <label
                  key={modulo.valor}
                  className="flex cursor-pointer items-start gap-2 rounded-xl border border-gray-200 p-3 text-sm hover:bg-gray-50 dark:border-gray-700 dark:hover:bg-white/[0.03]"
                >
                  <input
                    type="checkbox"
                    checked={modulos.includes(modulo.valor)}
                    onChange={() => alternarModulo(modulo.valor)}
                    className="mt-0.5 accent-brand-500"
                  />
                  <span>
                    <span className="block font-semibold text-gray-800 dark:text-white/90">{modulo.etiqueta}</span>
                    <span className="block text-xs text-gray-500 dark:text-gray-400">{modulo.detalle}</span>
                  </span>
                </label>
              ))}
            </div>
            <p id={`${id}-ayuda-modulos`} className="mt-2 text-xs text-gray-500 dark:text-gray-400" role="status">
              {parcialSinModulos ? 'Elija al menos un módulo.' : `${modulos.length} módulo(s) seleccionado(s).`}
            </p>
          </fieldset>
        )}

        <button
          type="button"
          onClick={handleCreateBackup}
          disabled={generating || parcialSinModulos}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-bold text-white transition-all hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {generating && <Spinner />}
          {generating ? 'Generando respaldo…' : 'Generar respaldo'}
        </button>

        {generating && (
          <p className="text-sm text-brand-700 dark:text-brand-300" role="status">
            Generando el respaldo. No cierre esta página; el proceso puede tardar unos segundos.
          </p>
        )}
      </section>

      {error && (
        <div className="flex flex-col gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-700 dark:bg-red-900/30 dark:text-red-400 sm:flex-row sm:items-center sm:justify-between">
          <span>No se pudo cargar la lista de respaldos. {error}</span>
          <button
            onClick={refetch}
            className="shrink-0 rounded-xl border border-red-300 bg-white px-4 py-2 text-xs font-bold text-red-700 transition-all hover:bg-red-50 dark:border-red-700 dark:bg-transparent dark:text-red-300"
          >
            Reintentar
          </button>
        </div>
      )}

      <section
        aria-labelledby={`${id}-filtros`}
        className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm dark:border-gray-700 dark:bg-gray-800"
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 id={`${id}-filtros`} className="text-sm font-bold uppercase tracking-wider text-gray-900 dark:text-white">
            Historial
          </h2>
          <p className="text-sm text-gray-600 dark:text-gray-400" role="status">
            {isLoading ? 'Cargando respaldos…' : `${backups.length} de ${todos.length} respaldo${todos.length !== 1 ? 's' : ''}`}
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          {([
            ['desde', 'Desde', 'date'],
            ['hasta', 'Hasta', 'date'],
          ] as const).map(([campo, etiqueta, tipoCampo]) => (
            <label key={campo} className="text-xs font-semibold text-gray-600 dark:text-gray-400">
              {etiqueta}
              <input
                type={tipoCampo}
                value={filtros[campo]}
                onChange={cambiarFiltro(campo)}
                className="mt-1 h-10 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm font-normal text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-white/90"
              />
            </label>
          ))}
          <label className="text-xs font-semibold text-gray-600 dark:text-gray-400">
            Tipo
            <select value={filtros.tipo} onChange={cambiarFiltro('tipo')} className="mt-1 h-10 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm font-normal text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-white/90">
              <option value="">Todos</option>
              <option value="completo">Completo</option>
              <option value="parcial">Parcial</option>
            </select>
          </label>
          <label className="text-xs font-semibold text-gray-600 dark:text-gray-400">
            Usuario
            <select value={filtros.usuario} onChange={cambiarFiltro('usuario')} className="mt-1 h-10 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm font-normal text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-white/90">
              <option value="">Todos</option>
              {usuarios.map((u) => <option key={u} value={u}>{autorRespaldo(u)}</option>)}
            </select>
          </label>
          <label className="text-xs font-semibold text-gray-600 dark:text-gray-400">
            Módulo
            <select value={filtros.modulo} onChange={cambiarFiltro('modulo')} className="mt-1 h-10 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm font-normal text-gray-800 dark:border-gray-700 dark:bg-gray-900 dark:text-white/90">
              <option value="">Todos</option>
              {MODULOS.map((m) => <option key={m.valor} value={m.valor}>{m.etiqueta}</option>)}
            </select>
          </label>
          <div className="flex items-end">
            <button
              type="button"
              onClick={() => setFiltros({ desde: '', hasta: '', tipo: '', usuario: '', modulo: '' })}
              disabled={!hayFiltros}
              className="h-10 w-full rounded-lg border border-gray-200 px-3 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-700 dark:text-gray-300 dark:hover:bg-white/[0.05]"
            >
              Limpiar filtros
            </button>
          </div>
        </div>
      </section>

      <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm dark:border-gray-700 dark:bg-gray-800">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-100 dark:divide-gray-700">
            <caption className="sr-only">Historial de respaldos, del más reciente al más antiguo</caption>
            <thead className="bg-gray-50 dark:bg-gray-900/50">
              <tr>
                {['Fecha', 'Archivo', 'Tipo y módulos', 'Usuario', 'Tamaño'].map((titulo) => (
                  <th
                    key={titulo}
                    scope="col"
                    className="px-6 py-4 text-left text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400"
                  >
                    {titulo}
                  </th>
                ))}
                <th scope="col" className="px-6 py-4 text-right text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                  Acciones
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => <SkeletonRow key={i} />)
              ) : backups.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center">
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      {error
                        ? 'No se pudo obtener la lista de respaldos.'
                        : hayFiltros
                          ? 'Ningún respaldo coincide con los filtros.'
                          : 'Aún no se ha generado ningún respaldo.'}
                    </p>
                  </td>
                </tr>
              ) : (
                backups.map((backup) => (
                  <tr key={backup.nombre} className="transition-colors hover:bg-gray-50 dark:hover:bg-gray-700/50">
                    <td className="whitespace-nowrap px-6 py-4 text-sm text-gray-500 dark:text-gray-400">
                      {formatBackupDate(backup.fecha || backup.created_at)}
                    </td>
                    <td className="px-6 py-4">
                      <span className="font-mono text-xs font-bold text-gray-900 dark:text-white">{backup.nombre}</span>
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-600 dark:text-gray-300">
                      <span title={backup.tablas.join(', ') || undefined}>{describirContenido(backup)}</span>
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-600 dark:text-gray-300">{autorRespaldo(backup.usuario)}</td>
                    <td className="whitespace-nowrap px-6 py-4 text-sm text-gray-600 dark:text-gray-300">
                      {formatBytes(backup.tamano_bytes)}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setEnDetalle(backup.nombre)}
                          className="rounded-xl border border-gray-200 px-3 py-1.5 text-xs font-bold text-gray-700 transition-all hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/[0.05]"
                        >
                          Detalle<span className="sr-only"> {backup.nombre}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDownload(backup)}
                          disabled={downloading === backup.nombre}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-3 py-1.5 text-xs font-bold text-white transition-all hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {downloading === backup.nombre && <Spinner className="h-3.5 w-3.5" />}
                          {downloading === backup.nombre ? 'Descargando…' : 'Descargar'}
                          <span className="sr-only"> {backup.nombre}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setARestaurar(backup)}
                          disabled={restaurando}
                          className="rounded-xl border border-red-200 bg-white px-3 py-1.5 text-xs font-bold text-red-600 transition-all hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-60 dark:border-red-500/40 dark:bg-transparent dark:text-red-400"
                        >
                          Restaurar<span className="sr-only"> {backup.nombre}</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <DialogoRestaurar
        respaldo={aRestaurar}
        restaurando={restaurando}
        onConfirmar={handleRestore}
        onCerrar={() => setARestaurar(null)}
      />
      <DetalleRespaldo nombre={enDetalle} onCerrar={() => setEnDetalle(null)} />
    </div>
  );
};

export default BackupsManagement;

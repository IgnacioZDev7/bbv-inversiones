import React, { useState } from 'react';
import { useApi } from '../../hooks/useApi';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import {
  listBackups,
  createBackup,
  downloadBackup,
  getApiErrorMessage,
} from '../../services/apiServices';
import type { BackupFile } from '../../services/apiServices';
import { formatBytes } from '../../utils/fileDownload';

const SkeletonRow: React.FC = () => (
  <tr>
    {[1, 2, 3, 4].map((i) => (
      <td key={i} className="px-6 py-4">
        <div className="h-4 rounded bg-gray-100 dark:bg-gray-700 animate-pulse" />
      </td>
    ))}
  </tr>
);

const Spinner: React.FC<{ className?: string }> = ({ className = 'h-4 w-4' }) => (
  <svg className={`${className} animate-spin`} fill="none" viewBox="0 0 24 24">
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

const BackupsManagement: React.FC = () => {
  const { notify, confirm } = useUIFeedback();
  const [generating, setGenerating] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);

  const { data, isLoading, error, refetch } = useApi<BackupFile[]>(() => listBackups(), []);

  const backups = data ?? [];

  const handleCreateBackup = async () => {
    const ok = await confirm({
      title: 'Generar respaldo',
      message:
        'Se generará un respaldo completo de la base de datos. El proceso puede tardar unos segundos y el archivo puede superar los 10 MB. ¿Desea continuar?',
      confirmText: 'Generar respaldo',
    });
    if (!ok) return;

    setGenerating(true);
    try {
      const resultado = await createBackup();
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

  return (
    <div className="p-4 sm:p-6 lg:p-8 space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-bold uppercase tracking-wide text-brand-500">Administración</p>
          <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">
            Respaldos de Base de Datos
          </h1>
          <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
            {isLoading
              ? 'Cargando respaldos…'
              : `${backups.length} respaldo${backups.length !== 1 ? 's' : ''} disponible${backups.length !== 1 ? 's' : ''}`}
          </p>
        </div>

        <button
          onClick={handleCreateBackup}
          disabled={generating}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-bold text-white transition-all hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {generating ? (
            <>
              <Spinner />
              Generando respaldo…
            </>
          ) : (
            <>
              <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4"
                />
              </svg>
              Generar respaldo
            </>
          )}
        </button>
      </div>

      {generating && (
        <div className="flex items-center gap-3 rounded-2xl border border-brand-200 bg-brand-50 p-4 text-sm text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300">
          <Spinner className="h-4 w-4 shrink-0" />
          <span>
            Generando el respaldo de la base de datos. No cierre esta página; el proceso puede
            tardar unos segundos.
          </span>
        </div>
      )}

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

      <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm dark:border-gray-700 dark:bg-gray-800">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-100 dark:divide-gray-700">
            <thead className="bg-gray-50 dark:bg-gray-900/50">
              <tr>
                <th className="px-6 py-4 text-left text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                  Archivo
                </th>
                <th className="px-6 py-4 text-left text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                  Tamaño
                </th>
                <th className="px-6 py-4 text-left text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                  Fecha
                </th>
                <th className="px-6 py-4 text-right text-xs font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">
                  Acciones
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => <SkeletonRow key={i} />)
              ) : backups.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-6 py-12 text-center">
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      {error
                        ? 'No se pudo obtener la lista de respaldos.'
                        : 'Aún no se ha generado ningún respaldo.'}
                    </p>
                    {!error && (
                      <p className="mt-1 text-xs italic text-gray-400">
                        Use el botón «Generar respaldo» para crear el primero.
                      </p>
                    )}
                  </td>
                </tr>
              ) : (
                backups.map((backup) => (
                  <tr
                    key={backup.nombre}
                    className="transition-colors hover:bg-gray-50 dark:hover:bg-gray-700/50"
                  >
                    <td className="px-6 py-4">
                      <span className="font-mono text-xs font-bold text-gray-900 dark:text-white">
                        {backup.nombre}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-600 dark:text-gray-300">
                      {formatBytes(backup.tamano_bytes)}
                    </td>
                    <td className="px-6 py-4 text-sm text-gray-500 dark:text-gray-400">
                      {formatBackupDate(backup.created_at)}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => handleDownload(backup)}
                        disabled={downloading === backup.nombre}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-3 py-1.5 text-xs font-bold text-white transition-all hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {downloading === backup.nombre ? (
                          <>
                            <Spinner className="h-3.5 w-3.5" />
                            Descargando…
                          </>
                        ) : (
                          <>
                            <svg
                              className="h-3.5 w-3.5"
                              fill="none"
                              stroke="currentColor"
                              viewBox="0 0 24 24"
                            >
                              <path
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                strokeWidth={2}
                                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
                              />
                            </svg>
                            Descargar
                          </>
                        )}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default BackupsManagement;

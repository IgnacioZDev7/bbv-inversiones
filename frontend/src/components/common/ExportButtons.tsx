import React, { useState } from 'react';
import { useUIFeedback } from '../../context/UIFeedbackContext';
import { getApiErrorMessage } from '../../services/apiServices';
import type { ExportFormat } from '../../services/apiServices';

interface ExportButtonsProps {
  /** Runs the export and resolves with the saved filename. */
  onExport: (formato: ExportFormat) => Promise<string>;
  /** Disables every button (e.g. while the table is still loading). */
  disabled?: boolean;
  /** Formatos a ofrecer, en orden. Por defecto CSV y Excel. */
  formatos?: ExportFormat[];
  /** Qué contiene el archivo; se muestra junto a los botones y en su título. */
  descripcion?: string;
  className?: string;
}

const FORMAT_LABELS: Record<ExportFormat, string> = {
  csv: 'CSV',
  excel: 'Excel',
  pdf: 'PDF',
};

const FORMATOS_POR_DEFECTO: ExportFormat[] = ['csv', 'excel'];

const Spinner: React.FC = () => (
  <svg className="h-3.5 w-3.5 animate-spin" fill="none" viewBox="0 0 24 24">
    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
    <path
      className="opacity-75"
      fill="currentColor"
      d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
    />
  </svg>
);

const DownloadGlyph: React.FC = () => (
  <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
    <path
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth={2}
      d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
    />
  </svg>
);

/**
 * Export buttons (CSV y Excel por defecto; PDF opcional). The caller owns the filters; this component only
 * owns the per-format loading state and the success/error feedback.
 */
const ExportButtons: React.FC<ExportButtonsProps> = ({
  onExport,
  disabled = false,
  formatos = FORMATOS_POR_DEFECTO,
  descripcion,
  className = '',
}) => {
  const { notify } = useUIFeedback();
  const [running, setRunning] = useState<ExportFormat | null>(null);

  const handleClick = async (formato: ExportFormat) => {
    setRunning(formato);
    try {
      const filename = await onExport(formato);
      notify(`Exportación completada: ${filename}`, 'success');
    } catch (err) {
      notify(
        await getApiErrorMessage(err, 'No se pudo generar la exportación.'),
        'error',
      );
    } finally {
      setRunning(null);
    }
  };

  return (
    <div className={`flex flex-wrap items-center gap-2 ${className}`}>
      {descripcion && <span className="text-xs text-gray-600 dark:text-gray-400">{descripcion}:</span>}
      {formatos.map((formato) => (
        <button
          key={formato}
          type="button"
          onClick={() => handleClick(formato)}
          disabled={disabled || running !== null}
          title={descripcion ? `${descripcion} (${FORMAT_LABELS[formato]})` : undefined}
          className="inline-flex items-center gap-1.5 rounded-xl border border-gray-200 bg-white px-4 py-2.5 text-xs font-bold text-gray-700 transition-all hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-200 dark:hover:bg-gray-700"
        >
          {running === formato ? <Spinner /> : <DownloadGlyph />}
          {running === formato ? 'Exportando…' : `Exportar ${FORMAT_LABELS[formato]}`}
        </button>
      ))}
    </div>
  );
};

export default ExportButtons;

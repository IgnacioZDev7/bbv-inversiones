import { useEffect, useRef } from 'react';
import { Link } from 'react-router';
import type { HallazgoEmpresa } from '../../services/apiServices';
import { formatoNumero } from '../../utils/formatoBolivia';
import { ETIQUETA_HALLAZGO } from '../../types/revision';

const etiquetaTipo = (tipo: string) =>
  ETIQUETA_HALLAZGO[tipo] ?? tipo.toLowerCase().replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

const valorTexto = (v: HallazgoEmpresa['valor']) =>
  v === null || v === '' ? '—' : typeof v === 'number' ? formatoNumero(v, 2) : String(v);

interface ModalHallazgosProps {
  abierto: boolean;
  onCerrar: () => void;
  empresa?: string;
  hallazgos: HallazgoEmpresa[];
  puedeRevisar?: boolean;
}

/** Todos los hallazgos contables de la serie de una empresa, revisados o no. */
export default function ModalHallazgos({ abierto, onCerrar, empresa, hallazgos, puedeRevisar }: ModalHallazgosProps) {
  const dialogo = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = dialogo.current;
    if (!d) return;
    if (abierto && !d.open) d.showModal();
    if (!abierto && d.open) d.close();
  }, [abierto]);

  const ordenados = [...hallazgos].sort(
    (a, b) => b.gestion - a.gestion || (b.trimestre ?? 0) - (a.trimestre ?? 0),
  );

  return (
    <dialog
      ref={dialogo}
      onClose={onCerrar}
      onClick={(e) => e.target === dialogo.current && onCerrar()}
      aria-labelledby="titulo-hallazgos"
      className="m-auto w-[min(56rem,calc(100vw-2rem))] rounded-2xl border border-gray-200 bg-white p-0 text-gray-900 shadow-xl backdrop:bg-gray-900/50 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
    >
      <div className="flex items-start justify-between gap-4 border-b border-gray-200 px-6 py-4 dark:border-gray-700">
        <div>
          <h2 id="titulo-hallazgos" className="text-lg font-semibold">Hallazgos de la serie</h2>
          <p className="text-sm text-gray-600 dark:text-gray-400">
            {empresa ? `${empresa} · ` : ''}
            {hallazgos.length} hallazgo{hallazgos.length !== 1 ? 's' : ''} de la validación contable, revisados o no.
          </p>
        </div>
        <button
          type="button"
          onClick={onCerrar}
          className="rounded-lg px-2 py-1 text-xl leading-none text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-white/10"
          aria-label="Cerrar"
        >
          ×
        </button>
      </div>
      <div className="max-h-[65vh] overflow-auto px-6 py-4">
        {ordenados.length === 0 ? (
          <p className="text-sm text-gray-600 dark:text-gray-400">Esta empresa no tiene hallazgos.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-gray-600 dark:text-gray-400">
              <tr>
                <th className="whitespace-nowrap py-2 pr-4 font-semibold">Periodo</th>
                <th className="whitespace-nowrap py-2 pr-4 font-semibold">Tipo</th>
                <th className="whitespace-nowrap py-2 pr-4 font-semibold">Severidad</th>
                <th className="py-2 pr-4 font-semibold">Detalle</th>
                <th className="whitespace-nowrap py-2 pr-4 text-right font-semibold">Valor</th>
                {puedeRevisar && <th className="py-2 font-semibold"><span className="sr-only">Acción</span></th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
              {ordenados.map((h, i) => (
                <tr key={`${h.gestion}-${h.trimestre}-${h.tipo}-${i}`}>
                  <td className="whitespace-nowrap py-2 pr-4 tabular-nums">
                    {h.gestion}{h.trimestre ? ` T${h.trimestre}` : ''}
                  </td>
                  <td className="whitespace-nowrap py-2 pr-4">{etiquetaTipo(h.tipo)}</td>
                  <td className="whitespace-nowrap py-2 pr-4">
                    <span
                      className={`rounded-md px-2 py-0.5 text-xs font-semibold ${
                        h.severidad === 'ERROR'
                          ? 'bg-red-50 text-red-800 dark:bg-red-500/15 dark:text-red-200'
                          : 'bg-amber-50 text-amber-900 dark:bg-amber-500/15 dark:text-amber-200'
                      }`}
                    >
                      {h.severidad === 'ERROR' ? 'Error' : 'Revisión'}
                    </span>
                  </td>
                  <td className="py-2 pr-4 text-gray-700 dark:text-gray-300">{h.detalle}</td>
                  <td className="whitespace-nowrap py-2 pr-4 text-right tabular-nums">{valorTexto(h.valor)}</td>
                  {puedeRevisar && (
                    <td className="whitespace-nowrap py-2">
                      {h.id_reporte && (
                        <Link
                          to={`/reportes/${h.id_reporte}/revision`}
                          className="text-xs font-semibold text-brand-700 hover:underline dark:text-brand-300"
                        >
                          Ver reporte
                        </Link>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </dialog>
  );
}

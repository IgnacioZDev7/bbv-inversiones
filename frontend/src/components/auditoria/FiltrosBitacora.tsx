import { useEffect, useId, useState, type FormEvent } from 'react';
import type { FiltrosBitacora as Filtros, OpcionesBitacora } from '../../types/auditoria';

interface FiltrosBitacoraProps {
  filtros: Filtros;
  opciones: OpcionesBitacora | null;
  onAplicar: (filtros: Filtros) => void;
}

const VACIOS: Filtros = {
  usuario: '',
  rol: '',
  tabla: '',
  accion: '',
  modulo: '',
  desde: '',
  hasta: '',
  texto: '',
};

const claseCampo =
  'w-full rounded-xl border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-800 outline-none transition-all focus:border-brand-300 focus:ring-2 focus:ring-brand-500/20 dark:border-gray-700 dark:bg-gray-900 dark:text-white/90';
const claseEtiqueta = 'mb-1.5 block text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400';

/** Barra de filtros: se editan en borrador y se aplican al enviar el formulario. */
export default function FiltrosBitacora({ filtros, opciones, onAplicar }: FiltrosBitacoraProps) {
  const id = useId();
  const [borrador, setBorrador] = useState<Filtros>({ ...VACIOS, ...filtros });

  useEffect(() => setBorrador({ ...VACIOS, ...filtros }), [filtros]);

  const cambiar = (campo: keyof Filtros) => (valor: string) => setBorrador((b) => ({ ...b, [campo]: valor }));

  const enviar = (evento: FormEvent) => {
    evento.preventDefault();
    onAplicar(borrador);
  };

  const fechasInvalidas = Boolean(borrador.desde && borrador.hasta && borrador.desde > borrador.hasta);

  return (
    <form
      onSubmit={enviar}
      aria-label="Filtros de la bitácora"
      className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm sm:p-5 dark:border-gray-800 dark:bg-white/[0.03]"
    >
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label htmlFor={`${id}-usuario`} className={claseEtiqueta}>Usuario</label>
          <input
            id={`${id}-usuario`}
            type="search"
            value={borrador.usuario ?? ''}
            onChange={(e) => cambiar('usuario')(e.target.value)}
            placeholder="Id o nombre"
            className={claseCampo}
          />
        </div>
        <div>
          <label htmlFor={`${id}-rol`} className={claseEtiqueta}>Rol</label>
          <select
            id={`${id}-rol`}
            value={borrador.rol ?? ''}
            onChange={(e) => cambiar('rol')(e.target.value)}
            className={claseCampo}
          >
            <option value="">Todos</option>
            {opciones?.roles.map((rol) => (
              <option key={rol.valor} value={rol.valor}>{rol.etiqueta}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${id}-modulo`} className={claseEtiqueta}>Módulo</label>
          <select
            id={`${id}-modulo`}
            value={borrador.modulo ?? ''}
            onChange={(e) => cambiar('modulo')(e.target.value)}
            className={claseCampo}
          >
            <option value="">Todos</option>
            {opciones?.modulos.map((modulo) => (
              <option key={modulo.valor} value={modulo.valor}>{modulo.etiqueta}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${id}-tabla`} className={claseEtiqueta}>Tabla</label>
          <select
            id={`${id}-tabla`}
            value={borrador.tabla ?? ''}
            onChange={(e) => cambiar('tabla')(e.target.value)}
            className={claseCampo}
          >
            <option value="">Todas</option>
            {opciones?.tablas.map((tabla) => (
              <option key={tabla} value={tabla}>{tabla}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${id}-accion`} className={claseEtiqueta}>Acción</label>
          <select
            id={`${id}-accion`}
            value={borrador.accion ?? ''}
            onChange={(e) => cambiar('accion')(e.target.value)}
            className={claseCampo}
          >
            <option value="">Todas</option>
            {opciones?.acciones.map((accion) => (
              <option key={accion.valor} value={accion.valor}>{accion.etiqueta}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={`${id}-desde`} className={claseEtiqueta}>Desde</label>
          <input
            id={`${id}-desde`}
            type="date"
            value={borrador.desde ?? ''}
            max={borrador.hasta || undefined}
            onChange={(e) => cambiar('desde')(e.target.value)}
            className={claseCampo}
          />
        </div>
        <div>
          <label htmlFor={`${id}-hasta`} className={claseEtiqueta}>Hasta</label>
          <input
            id={`${id}-hasta`}
            type="date"
            value={borrador.hasta ?? ''}
            min={borrador.desde || undefined}
            onChange={(e) => cambiar('hasta')(e.target.value)}
            aria-describedby={fechasInvalidas ? `${id}-error-fechas` : undefined}
            aria-invalid={fechasInvalidas || undefined}
            className={claseCampo}
          />
        </div>
        <div>
          <label htmlFor={`${id}-texto`} className={claseEtiqueta}>Texto</label>
          <input
            id={`${id}-texto`}
            type="search"
            value={borrador.texto ?? ''}
            onChange={(e) => cambiar('texto')(e.target.value)}
            placeholder="Tabla, registro, descripción"
            className={claseCampo}
          />
        </div>
      </div>

      <div className="mt-4 flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p id={`${id}-error-fechas`} className="text-xs text-red-600 dark:text-red-400" role="status">
          {fechasInvalidas ? 'La fecha "desde" no puede ser posterior a "hasta".' : ''}
        </p>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => onAplicar(VACIOS)}
            className="rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50 dark:border-gray-700 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-white/[0.05]"
          >
            Limpiar
          </button>
          <button
            type="submit"
            disabled={fechasInvalidas}
            className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Filtrar
          </button>
        </div>
      </div>
    </form>
  );
}

import type { Empresa, SectorEmpresa } from '../../types/api';
import type { VariableProyeccion } from '../../types/proyeccion';
import { VARIABLES } from './etiquetas';

interface SelectorProyeccionProps {
  sectores: SectorEmpresa[];
  empresas: Empresa[];
  idSector: number | null;
  codigoEmpresa: string | null;
  variable: VariableProyeccion;
  cargando: boolean;
  onCambiarSector: (idSector: number | null) => void;
  onCambiarEmpresa: (codigo: string | null) => void;
  onCambiarVariable: (variable: VariableProyeccion) => void;
}

const claseSelect =
  'h-11 w-full rounded-lg border border-gray-300 bg-transparent px-3 text-sm text-gray-800 shadow-theme-xs focus:border-brand-300 focus:outline-hidden focus:ring-3 focus:ring-brand-500/10 disabled:opacity-60 dark:border-gray-700 dark:bg-gray-900 dark:text-white/90 dark:focus:border-brand-800';

export default function SelectorProyeccion({
  sectores,
  empresas,
  idSector,
  codigoEmpresa,
  variable,
  cargando,
  onCambiarSector,
  onCambiarEmpresa,
  onCambiarVariable,
}: SelectorProyeccionProps) {
  const sector = sectores.find((s) => s.id_sector === idSector);
  const visibles = sector ? empresas.filter((e) => e.sector_nombre === sector.nombre) : empresas;

  return (
    <div className="grid grid-cols-1 gap-4 rounded-2xl border border-gray-200 bg-white p-4 shadow-sm sm:p-5 md:grid-cols-3 dark:border-gray-800 dark:bg-white/[0.03]">
      <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400">
        Sector (opcional)
        <select
          className={`${claseSelect} mt-1.5`}
          value={idSector ?? ''}
          disabled={cargando}
          onChange={(e) => onCambiarSector(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">Todos los sectores</option>
          {sectores.map((s) => (
            <option key={s.id_sector} value={s.id_sector}>
              {s.nombre}
            </option>
          ))}
        </select>
      </label>

      <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400">
        Empresa
        <select
          className={`${claseSelect} mt-1.5`}
          value={codigoEmpresa ?? ''}
          disabled={cargando}
          onChange={(e) => onCambiarEmpresa(e.target.value || null)}
        >
          <option value="">{sector ? 'Ver todo el sector' : 'Seleccionar empresa'}</option>
          {visibles.map((e) => (
            <option key={e.id_empresa} value={e.codigo_bbv}>
              {e.codigo_bbv} · {e.nombre}
            </option>
          ))}
        </select>
      </label>

      <fieldset>
        <legend className="text-xs font-semibold text-gray-600 dark:text-gray-400">Variable</legend>
        <div className="mt-1.5 inline-flex h-11 w-full rounded-lg bg-gray-100 p-1 dark:bg-gray-900">
          {VARIABLES.map((v) => {
            const activa = v.valor === variable;
            return (
              <button
                key={v.valor}
                type="button"
                aria-pressed={activa}
                onClick={() => onCambiarVariable(v.valor)}
                className={`flex-1 rounded-md text-sm font-semibold transition-colors ${
                  activa
                    ? 'bg-white text-gray-900 shadow-theme-xs dark:bg-gray-800 dark:text-white'
                    : 'text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-white'
                }`}
              >
                {v.etiqueta}
              </button>
            );
          })}
        </div>
      </fieldset>
    </div>
  );
}

import { forwardRef, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { getAllEmpresas } from '../../services/apiServices';
import type { Empresa } from '../../types/api';

const normalizar = (texto: string) =>
  texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

/**
 * Buscador de la cabecera: filtra empresas por nombre, código o sector y abre
 * su ficha. Atajo Ctrl/⌘ + K (lo maneja AppHeader).
 */
const BuscadorEmpresas = forwardRef<HTMLInputElement>(function BuscadorEmpresas(_, ref) {
  const navigate = useNavigate();
  const [empresas, setEmpresas] = useState<Empresa[]>([]);
  const [texto, setTexto] = useState('');
  const [abierto, setAbierto] = useState(false);
  const [indice, setIndice] = useState(0);
  const cargado = useRef(false);

  const cargar = () => {
    if (cargado.current) return;
    cargado.current = true;
    getAllEmpresas()
      .then(setEmpresas)
      .catch(() => {
        cargado.current = false;
      });
  };

  const resultados = useMemo(() => {
    const consulta = normalizar(texto.trim());
    if (!consulta) return [];
    return empresas
      .filter((e) =>
        [e.nombre, e.codigo_bbv, e.sigla ?? '', e.sector_nombre].some((campo) => normalizar(campo).includes(consulta)),
      )
      .slice(0, 8);
  }, [empresas, texto]);

  useEffect(() => setIndice(0), [texto]);

  const abrir = (empresa: Empresa) => {
    setTexto('');
    setAbierto(false);
    navigate(`/company/${empresa.id_empresa}`);
  };

  const alTeclear = (evento: React.KeyboardEvent<HTMLInputElement>) => {
    if (evento.key === 'ArrowDown') {
      evento.preventDefault();
      setIndice((i) => Math.min(i + 1, resultados.length - 1));
    } else if (evento.key === 'ArrowUp') {
      evento.preventDefault();
      setIndice((i) => Math.max(i - 1, 0));
    } else if (evento.key === 'Enter' && resultados[indice]) {
      evento.preventDefault();
      abrir(resultados[indice]);
    } else if (evento.key === 'Escape') {
      setAbierto(false);
    }
  };

  return (
    <div className="relative" role="search">
      <span className="absolute -translate-y-1/2 pointer-events-none left-4 top-1/2 text-gray-500 dark:text-gray-400">
        <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
          <circle cx="9" cy="9" r="6.5" stroke="currentColor" strokeWidth="1.6" />
          <path d="M14 14l4 4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      </span>
      <input
        ref={ref}
        type="search"
        value={texto}
        onFocus={() => {
          cargar();
          setAbierto(true);
        }}
        onBlur={() => setTimeout(() => setAbierto(false), 150)}
        onChange={(e) => {
          setTexto(e.target.value);
          setAbierto(true);
        }}
        onKeyDown={alTeclear}
        placeholder="Buscar empresa..."
        aria-label="Buscar empresa por nombre, código o sector"
        aria-expanded={abierto && resultados.length > 0}
        aria-controls="resultados-busqueda"
        role="combobox"
        className="h-11 w-full rounded-lg border border-gray-200 bg-transparent py-2.5 pl-12 pr-14 text-sm text-gray-800 shadow-theme-xs focus:border-brand-300 focus:outline-hidden focus:ring-3 focus:ring-brand-500/10 dark:border-gray-800 dark:bg-white/[0.03] dark:text-white/90 dark:focus:border-brand-700 xl:w-[430px]"
      />
      <kbd className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-lg border border-gray-200 bg-gray-50 px-[7px] py-[4.5px] text-xs text-gray-600 dark:border-gray-800 dark:bg-white/[0.03] dark:text-gray-400">
        Ctrl K
      </kbd>

      {abierto && texto.trim() && (
        <ul
          id="resultados-busqueda"
          role="listbox"
          className="absolute left-0 right-0 z-50 mt-2 max-h-80 overflow-y-auto rounded-xl border border-gray-200 bg-white p-1 shadow-theme-lg dark:border-gray-800 dark:bg-gray-dark"
        >
          {resultados.length === 0 ? (
            <li className="px-3 py-2 text-sm text-gray-600 dark:text-gray-400">Sin coincidencias.</li>
          ) : (
            resultados.map((empresa, i) => (
              <li key={empresa.id_empresa} role="option" aria-selected={i === indice}>
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => abrir(empresa)}
                  className={`flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm ${
                    i === indice ? 'bg-brand-50 dark:bg-white/5' : 'hover:bg-gray-50 dark:hover:bg-white/5'
                  }`}
                >
                  <span className="truncate font-medium text-gray-900 dark:text-white">{empresa.nombre}</span>
                  <span className="shrink-0 text-xs text-gray-600 dark:text-gray-400">
                    {empresa.codigo_bbv} · {empresa.sector_nombre}
                  </span>
                </button>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
});

export default BuscadorEmpresas;

import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { useApi } from '../../hooks/useApi';
import { getPerfilesInversion, type PerfilInversion, type RespuestaPerfiles } from '../../services/apiServices';
import { formatoFraccion, formatoNumero } from '../../utils/formatoBolivia';

const POR_PAGINA = 12;

const ESTILO_CATEGORIA: Record<string, string> = {
  'Perfil sólido': 'bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:ring-emerald-500/30',
  Favorable: 'bg-sky-50 text-sky-800 ring-sky-200 dark:bg-sky-500/15 dark:text-sky-200 dark:ring-sky-500/30',
  Neutral: 'bg-gray-100 text-gray-800 ring-gray-200 dark:bg-gray-700/40 dark:text-gray-200 dark:ring-gray-600',
  Precaución: 'bg-amber-50 text-amber-900 ring-amber-200 dark:bg-amber-500/15 dark:text-amber-200 dark:ring-amber-500/30',
  'Riesgo alto': 'bg-red-50 text-red-800 ring-red-200 dark:bg-red-500/15 dark:text-red-200 dark:ring-red-500/30',
};

const campo =
  'w-full rounded-xl border border-gray-200 bg-white px-4 py-2.5 text-sm text-gray-900 outline-none focus:ring-2 focus:ring-brand-500/20 dark:border-gray-700 dark:bg-gray-900 dark:text-white';

function Dato({ etiqueta, valor }: { etiqueta: string; valor: string }) {
  return (
    <div>
      <dt className="text-[11px] text-gray-600 dark:text-gray-400">{etiqueta}</dt>
      <dd className="text-sm font-semibold tabular-nums text-gray-900 dark:text-white">{valor}</dd>
    </div>
  );
}

function TarjetaPerfil({ perfil }: { perfil: PerfilInversion }) {
  const { indicadores: ind } = perfil;
  return (
    <Link
      to={`/company/${perfil.id_empresa}`}
      className="flex flex-col rounded-2xl border border-gray-200 bg-white p-5 transition hover:border-brand-300 hover:shadow-sm dark:border-gray-800 dark:bg-white/[0.03] dark:hover:border-brand-700"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-gray-900 dark:text-white" title={perfil.nombre}>{perfil.nombre}</p>
          <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">
            {perfil.codigo_bbv} · {perfil.sector_nombre} · {perfil.periodo}
          </p>
        </div>
        <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${ESTILO_CATEGORIA[perfil.categoria] ?? ESTILO_CATEGORIA.Neutral}`}>
          {perfil.categoria}
        </span>
      </div>

      <div className="mt-4 flex items-end gap-3">
        <p className="text-3xl font-bold tabular-nums text-gray-900 dark:text-white">{perfil.puntaje}</p>
        <div className="mb-1 flex-1">
          <div className="h-1.5 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
            <div className="h-full rounded-full bg-brand-600 dark:bg-brand-400" style={{ width: `${perfil.puntaje}%` }} />
          </div>
          <p className="mt-1 text-[11px] text-gray-600 dark:text-gray-400">
            Salud {perfil.puntaje_base}/100
            {perfil.percentil_sector !== null && ` · percentil ${perfil.percentil_sector} en su sector`}
          </p>
        </div>
      </div>

      <dl className="mt-4 grid grid-cols-3 gap-3 border-t border-gray-100 pt-3 dark:border-gray-800">
        <Dato etiqueta="Liquidez" valor={ind.liquidez === null ? '—' : `${formatoNumero(ind.liquidez, 2)} x`} />
        <Dato etiqueta="Endeudamiento" valor={formatoFraccion(ind.endeudamiento, 1)} />
        <Dato etiqueta="Var. patrimonio" valor={ind.crecimiento === null ? '—' : formatoFraccion(ind.crecimiento, 1)} />
      </dl>

      <p className="mt-3 text-xs leading-5 text-gray-700 dark:text-gray-300">{perfil.justificacion}</p>
      <p className="mt-1 text-[11px] text-gray-600 dark:text-gray-400">{perfil.comparacion}</p>
    </Link>
  );
}

export default function Recommendations() {
  const [busqueda, setBusqueda] = useState('');
  const [sector, setSector] = useState('');
  const [categoria, setCategoria] = useState('');
  const [pagina, setPagina] = useState(1);

  const { data, isLoading, error } = useApi<RespuestaPerfiles>(getPerfilesInversion, []);
  const perfiles = useMemo(() => data?.perfiles ?? [], [data]);

  const sectores = useMemo(
    () => [...new Map(perfiles.map((p) => [p.sector, p.sector_nombre])).entries()].sort((a, b) => a[1].localeCompare(b[1])),
    [perfiles],
  );

  const filtrados = useMemo(() => {
    const q = busqueda.trim().toLowerCase();
    return perfiles.filter(
      (p) =>
        (!q || p.nombre.toLowerCase().includes(q) || p.codigo_bbv.toLowerCase().includes(q)) &&
        (!sector || String(p.sector) === sector) &&
        (!categoria || p.categoria === categoria),
    );
  }, [perfiles, busqueda, sector, categoria]);

  useEffect(() => setPagina(1), [busqueda, sector, categoria]);

  const paginas = Math.max(1, Math.ceil(filtrados.length / POR_PAGINA));
  const visibles = filtrados.slice((pagina - 1) * POR_PAGINA, pagina * POR_PAGINA);

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Perfiles de inversión</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-gray-600 dark:text-gray-400">
          Puntaje de salud financiera combinado con la posición de cada empresa frente a su sector.
        </p>
      </div>

      <p
        role="note"
        className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-100"
      >
        {data?.aviso ?? 'Análisis informativo basado en estados financieros publicados. No constituye recomendación de inversión.'}
      </p>

      <div className="flex flex-col gap-3 lg:flex-row">
        <input
          type="search"
          placeholder="Buscar por nombre o código BBV…"
          aria-label="Buscar empresa"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
          className={`${campo} lg:min-w-0 lg:flex-1`}
        />
        <select aria-label="Sector" value={sector} onChange={(e) => setSector(e.target.value)} className={`${campo} lg:w-60 lg:shrink-0`}>
          <option value="">Todos los sectores</option>
          {sectores.map(([id, nombre]) => (
            <option key={String(id)} value={String(id)}>{nombre}</option>
          ))}
        </select>
        <select aria-label="Perfil" value={categoria} onChange={(e) => setCategoria(e.target.value)} className={`${campo} lg:w-52 lg:shrink-0`}>
          <option value="">Todos los perfiles</option>
          {(data?.categorias ?? []).map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </div>

      {error ? (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200">
          No se pudieron cargar los perfiles.
        </p>
      ) : isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-56 animate-pulse rounded-2xl bg-gray-100 dark:bg-gray-800" />
          ))}
        </div>
      ) : filtrados.length === 0 ? (
        <p className="rounded-2xl border border-gray-200 bg-white p-10 text-center text-sm text-gray-600 dark:border-gray-800 dark:bg-white/[0.03] dark:text-gray-400">
          {perfiles.length === 0 ? 'Todavía no hay empresas con balances procesados.' : 'Ninguna empresa coincide con los filtros.'}
        </p>
      ) : (
        <>
          <p className="text-xs text-gray-600 dark:text-gray-400">
            {filtrados.length} {filtrados.length === 1 ? 'empresa' : 'empresas'}
          </p>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {visibles.map((p) => (
              <TarjetaPerfil key={p.id_empresa} perfil={p} />
            ))}
          </div>
          {paginas > 1 && (
            <nav className="flex items-center justify-center gap-3" aria-label="Paginación">
              <button
                type="button"
                onClick={() => setPagina((n) => n - 1)}
                disabled={pagina === 1}
                className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-semibold text-gray-800 disabled:opacity-50 dark:border-gray-600 dark:text-gray-200"
              >
                Anterior
              </button>
              <span className="text-sm text-gray-700 dark:text-gray-300">
                Página {pagina} de {paginas}
              </span>
              <button
                type="button"
                onClick={() => setPagina((n) => n + 1)}
                disabled={pagina === paginas}
                className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-semibold text-gray-800 disabled:opacity-50 dark:border-gray-600 dark:text-gray-200"
              >
                Siguiente
              </button>
            </nav>
          )}
        </>
      )}
    </div>
  );
}

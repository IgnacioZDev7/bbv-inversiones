import { useEffect, useId, useMemo, useState } from 'react';
import { getPeriodosPipeline, getReportes, type PeriodoGrilla } from '../../../services/apiServices';
import type { Empresa } from '../../../types/api';
import GrillaPeriodos, { clavePeriodo, esSeleccionable } from '../GrillaPeriodos';
import { mensajeErrorApi } from '../../../utils/erroresApi';

const ANIO_ACTUAL = new Date().getFullYear();
const MAXIMO_SUGERENCIAS = 8;

type Modo = 'periodo' | 'rango';

/** Buscador de empresa con autocompletado por nombre o código BBV (combobox accesible). */
function BuscadorEmpresa({ empresas, cargando, alElegir }: { empresas: Empresa[]; cargando: boolean; alElegir: (e: Empresa) => void }) {
  const [texto, setTexto] = useState('');
  const [abierto, setAbierto] = useState(false);
  const [activo, setActivo] = useState(0);
  const idLista = useId();

  const sugerencias = useMemo(() => {
    const consulta = texto.trim().toLowerCase();
    if (!consulta) return empresas.slice(0, MAXIMO_SUGERENCIAS);
    return empresas
      .filter((e) => e.nombre.toLowerCase().includes(consulta) || e.codigo_bbv.toLowerCase().includes(consulta))
      .sort((a, b) => Number(!a.codigo_bbv.toLowerCase().startsWith(consulta)) - Number(!b.codigo_bbv.toLowerCase().startsWith(consulta)))
      .slice(0, MAXIMO_SUGERENCIAS);
  }, [empresas, texto]);

  const elegir = (empresa: Empresa) => {
    alElegir(empresa);
    setTexto('');
    setAbierto(false);
  };

  return (
    <div className="relative">
      <label htmlFor={`${idLista}-entrada`} className="mb-1.5 block text-xs font-semibold text-gray-700 dark:text-gray-300">
        Empresa
      </label>
      <input
        id={`${idLista}-entrada`}
        role="combobox"
        aria-expanded={abierto}
        aria-controls={idLista}
        aria-autocomplete="list"
        aria-activedescendant={abierto && sugerencias[activo] ? `${idLista}-${sugerencias[activo].id_empresa}` : undefined}
        value={texto}
        placeholder={cargando ? 'Cargando empresas…' : 'Busca por nombre o código BBV (p. ej. FAN)'}
        onChange={(e) => {
          setTexto(e.target.value);
          setAbierto(true);
          setActivo(0);
        }}
        onFocus={() => setAbierto(true)}
        onBlur={() => window.setTimeout(() => setAbierto(false), 120)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') {
            e.preventDefault();
            setAbierto(true);
            setActivo((i) => Math.min(i + 1, sugerencias.length - 1));
          } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            setActivo((i) => Math.max(i - 1, 0));
          } else if (e.key === 'Enter' && abierto && sugerencias[activo]) {
            e.preventDefault();
            elegir(sugerencias[activo]);
          } else if (e.key === 'Escape') {
            setAbierto(false);
          }
        }}
        className="w-full rounded-xl border border-gray-300 bg-white px-4 py-2.5 text-sm text-gray-900 outline-none focus:ring-2 focus:ring-brand-500/30 dark:border-gray-700 dark:bg-gray-900 dark:text-white"
      />
      {abierto && sugerencias.length > 0 && (
        <ul
          id={idLista}
          role="listbox"
          className="absolute z-20 mt-1 max-h-72 w-full overflow-y-auto rounded-xl border border-gray-200 bg-white py-1 shadow-theme-lg dark:border-gray-700 dark:bg-gray-900"
        >
          {sugerencias.map((empresa, indice) => (
            <li
              key={empresa.id_empresa}
              id={`${idLista}-${empresa.id_empresa}`}
              role="option"
              aria-selected={indice === activo}
              onMouseDown={(e) => {
                e.preventDefault();
                elegir(empresa);
              }}
              onMouseEnter={() => setActivo(indice)}
              className={`flex cursor-pointer items-center justify-between gap-3 px-4 py-2 text-sm ${
                indice === activo ? 'bg-brand-50 text-brand-900 dark:bg-brand-500/15 dark:text-brand-100' : 'text-gray-800 dark:text-gray-200'
              }`}
            >
              <span className="truncate">{empresa.nombre}</span>
              <span className="shrink-0 font-mono text-xs text-gray-600 dark:text-gray-400">{empresa.codigo_bbv}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function TarjetaEmpresa({ empresa, alCambiar }: { empresa: Empresa; alCambiar: () => void }) {
  const [ultimo, setUltimo] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    let vigente = true;
    setUltimo(undefined);
    getReportes({ empresa: empresa.id_empresa, estado_procesamiento: 'PROCESADO', ordering: '-gestion,-trimestre', page_size: 1 })
      .then((r) => {
        const reporte = r.results[0];
        if (vigente) setUltimo(reporte ? `${reporte.gestion}-T${reporte.trimestre ?? '—'}` : null);
      })
      .catch(() => vigente && setUltimo(null));
    return () => {
      vigente = false;
    };
  }, [empresa.id_empresa]);

  return (
    <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-brand-200 bg-brand-25 p-4 dark:border-brand-500/30 dark:bg-brand-500/5">
      <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-600 font-mono text-sm font-bold text-white">
        {empresa.codigo_bbv.slice(0, 3)}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-base font-bold text-gray-900 dark:text-white">{empresa.nombre}</p>
        <p className="text-sm text-gray-700 dark:text-gray-300">
          {empresa.codigo_bbv} · {empresa.sector_nombre}
        </p>
        <p className="text-xs text-gray-600 dark:text-gray-400">
          Último periodo cargado: {ultimo === undefined ? 'consultando…' : ultimo ?? 'ninguno todavía'}
        </p>
      </div>
      <button type="button" onClick={alCambiar} className="rounded-lg border border-gray-300 px-3 py-1.5 text-xs font-semibold text-gray-800 hover:bg-white dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5">
        Cambiar empresa
      </button>
    </div>
  );
}

export interface PasoSeleccionProps {
  empresas: Empresa[];
  cargandoEmpresas: boolean;
  empresa: Empresa | null;
  alElegirEmpresa: (empresa: Empresa | null) => void;
  aprobarAutomatico: boolean;
  alCambiarAprobacion: (valor: boolean) => void;
  iniciando: boolean;
  error: string | null;
  alIniciar: (periodos: { gestion: number; trimestre: number }[]) => void;
}

/** Paso 1: empresa, modo (un periodo o un rango de años) y trimestres a procesar. */
export default function PasoSeleccion(p: PasoSeleccionProps) {
  const [modo, setModo] = useState<Modo>('rango');
  const [anio, setAnio] = useState(ANIO_ACTUAL);
  const [desde, setDesde] = useState(ANIO_ACTUAL - 1);
  const [hasta, setHasta] = useState(ANIO_ACTUAL);
  const [periodos, setPeriodos] = useState<PeriodoGrilla[]>([]);
  const [seleccion, setSeleccion] = useState<Set<string>>(new Set());
  const [cargando, setCargando] = useState(false);
  const [errorGrilla, setErrorGrilla] = useState<string | null>(null);

  const [inicio, fin] = modo === 'periodo' ? [anio, anio] : [desde, hasta];
  const rangoValido = inicio >= 1990 && fin <= ANIO_ACTUAL && inicio <= fin && fin - inicio <= 30;
  const idEmpresa = p.empresa?.id_empresa;

  useEffect(() => {
    if (!idEmpresa || !rangoValido) return;
    let vigente = true;
    setCargando(true);
    setErrorGrilla(null);
    getPeriodosPipeline(idEmpresa, inicio, fin)
      .then((r) => {
        if (!vigente) return;
        setPeriodos(r.periodos);
        const disponibles = r.periodos.filter((x) => x.estado === 'disponible');
        // En modo periodo se propone el último disponible; en rango, todos.
        setSeleccion(new Set((modo === 'periodo' ? disponibles.slice(-1) : disponibles).map(clavePeriodo)));
      })
      .catch((err) => vigente && setErrorGrilla(mensajeErrorApi(err, 'No se pudieron cargar los periodos.')))
      .finally(() => vigente && setCargando(false));
    return () => {
      vigente = false;
    };
  }, [idEmpresa, inicio, fin, rangoValido, modo]);

  const alternar = (periodo: PeriodoGrilla) =>
    setSeleccion((previa) => {
      const clave = clavePeriodo(periodo);
      if (modo === 'periodo') return new Set(previa.has(clave) ? [] : [clave]);
      const nueva = new Set(previa);
      if (nueva.has(clave)) nueva.delete(clave);
      else nueva.add(clave);
      return nueva;
    });

  const elegidos = periodos.filter((x) => esSeleccionable(x) && seleccion.has(clavePeriodo(x)));
  const conteo = (estado: PeriodoGrilla['estado']) => periodos.filter((x) => x.estado === estado).length;
  const entrada =
    'mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm text-gray-900 outline-none focus:ring-2 focus:ring-brand-500/30 dark:border-gray-600 dark:bg-gray-900 dark:text-white';

  return (
    <div className="space-y-5">
      {p.empresa ? (
        <TarjetaEmpresa empresa={p.empresa} alCambiar={() => p.alElegirEmpresa(null)} />
      ) : (
        <BuscadorEmpresa empresas={p.empresas} cargando={p.cargandoEmpresas} alElegir={p.alElegirEmpresa} />
      )}

      {p.empresa && (
        <>
          <div className="flex flex-wrap items-end gap-4">
            <div className="inline-flex rounded-lg border border-gray-300 p-0.5 dark:border-gray-700" role="group" aria-label="Modo de selección">
              {(
                [
                  ['periodo', 'Periodo'],
                  ['rango', 'Rango de años'],
                ] as const
              ).map(([valor, texto]) => (
                <button
                  key={valor}
                  type="button"
                  aria-pressed={modo === valor}
                  onClick={() => setModo(valor)}
                  className={`rounded-md px-4 py-1.5 text-sm font-semibold ${
                    modo === valor ? 'bg-brand-600 text-white' : 'text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-white/10'
                  }`}
                >
                  {texto}
                </button>
              ))}
            </div>
            {modo === 'periodo' ? (
              <label className="w-36 text-xs font-semibold text-gray-700 dark:text-gray-300">
                Gestión
                <input type="number" min={1990} max={ANIO_ACTUAL} value={anio} onChange={(e) => setAnio(Number(e.target.value))} className={entrada} />
              </label>
            ) : (
              <>
                <label className="w-36 text-xs font-semibold text-gray-700 dark:text-gray-300">
                  Desde el año
                  <input type="number" min={1990} max={ANIO_ACTUAL} value={desde} onChange={(e) => setDesde(Number(e.target.value))} className={entrada} />
                </label>
                <label className="w-36 text-xs font-semibold text-gray-700 dark:text-gray-300">
                  Hasta el año
                  <input type="number" min={1990} max={ANIO_ACTUAL} value={hasta} onChange={(e) => setHasta(Number(e.target.value))} className={entrada} />
                </label>
              </>
            )}
          </div>
          {!rangoValido && (
            <p className="text-xs font-semibold text-red-700 dark:text-red-300">
              Rango inválido: de 1990 a {ANIO_ACTUAL}, como máximo 30 años y con "desde" menor o igual a "hasta".
            </p>
          )}

          {errorGrilla && <p className="text-xs font-semibold text-red-700 dark:text-red-300">{errorGrilla}</p>}
          {cargando ? (
            <div className="h-24 animate-pulse rounded-xl bg-gray-100 motion-reduce:animate-none dark:bg-gray-800" />
          ) : (
            rangoValido && (
              <div className="space-y-3">
                <GrillaPeriodos periodos={periodos} seleccion={seleccion} onAlternar={alternar} />
                <p className="text-xs text-gray-600 dark:text-gray-400">
                  {conteo('procesado')} ya procesados (se omiten) · {conteo('revision')} en revisión · {conteo('no_publicado')} aún no publicados
                  (la BBV publica unos 45 días después del cierre del trimestre).
                </p>
              </div>
            )
          )}

          <label className="flex items-start gap-3 rounded-xl border border-gray-200 p-3 text-sm text-gray-800 dark:border-gray-700 dark:text-gray-200">
            <input
              type="checkbox"
              checked={p.aprobarAutomatico}
              onChange={(e) => p.alCambiarAprobacion(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-brand-600"
            />
            <span>
              <span className="font-semibold">Aprobar automáticamente los periodos que cuadran sin hallazgos</span>
              <span className="block text-xs text-gray-600 dark:text-gray-400">
                Activo − (Pasivo + Patrimonio) dentro de ±1 y sin hallazgos de la validación. Queda en la bitácora como «aprobado por regla».
              </span>
            </span>
          </label>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-gray-200 pt-4 dark:border-gray-800">
            <p className="text-sm font-semibold text-gray-900 dark:text-white" aria-live="polite">
              Se procesarán {elegidos.length} periodo{elegidos.length !== 1 ? 's' : ''}
            </p>
            {p.error && <p className="text-xs font-semibold text-red-700 dark:text-red-300">{p.error}</p>}
            <button
              type="button"
              onClick={() => p.alIniciar(elegidos.map(({ gestion, trimestre }) => ({ gestion, trimestre })))}
              disabled={elegidos.length === 0 || p.iniciando || !rangoValido}
              className="rounded-lg bg-brand-600 px-6 py-2.5 text-sm font-bold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {p.iniciando ? 'Iniciando…' : 'Iniciar'}
            </button>
          </div>
        </>
      )}
    </div>
  );
}

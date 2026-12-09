// ============================================================
// src/utils/formatoBolivia.ts
// Formato numérico boliviano (es-BO): miles con '.', decimales con ','.
// ============================================================

// `useGrouping: 'always'` agrupa también los números de 4 cifras (en
// español, Intl por defecto no separa 1234). El lib ES2020 no lo tipa.
const conAgrupacion = (opciones: Intl.NumberFormatOptions) =>
  new Intl.NumberFormat('es-BO', { ...opciones, useGrouping: 'always' } as unknown as Intl.NumberFormatOptions);

const ENTERO = conAgrupacion({ maximumFractionDigits: 0 });
const COMPACTO = new Intl.NumberFormat('es-BO', { notation: 'compact', maximumFractionDigits: 1 });

const SIN_DATO = '—';

const esNumero = (valor: number | null | undefined): valor is number =>
  typeof valor === 'number' && Number.isFinite(valor);

/** 1715265933.86 -> "Bs 1.715.265.934" */
export const formatoBs = (valor: number | null | undefined): string =>
  esNumero(valor) ? `Bs ${ENTERO.format(valor)}` : SIN_DATO;

/** Para ejes de gráficos: "Bs 1,7 mil M". */
export const formatoBsCompacto = (valor: number | null | undefined): string =>
  esNumero(valor) ? `Bs ${COMPACTO.format(valor)}` : SIN_DATO;

/** Número con decimales fijos: formatoNumero(0.07702, 4) -> "0,0770". */
export const formatoNumero = (valor: number | null | undefined, decimales = 2): string =>
  esNumero(valor)
    ? conAgrupacion({ minimumFractionDigits: decimales, maximumFractionDigits: decimales }).format(valor)
    : SIN_DATO;

/** Valor ya expresado en %: 4.6502 -> "4,65 %"; con signo: "+4,65 %". */
export const formatoPorcentaje = (
  valor: number | null | undefined,
  { decimales = 2, conSigno = false }: { decimales?: number; conSigno?: boolean } = {},
): string => {
  if (!esNumero(valor)) return SIN_DATO;
  const texto = `${formatoNumero(valor, decimales)} %`;
  return conSigno && valor > 0 ? `+${texto}` : texto;
};

/** Fracción a %: 0.645 -> "64,5 %". */
export const formatoFraccion = (valor: number | null | undefined, decimales = 1): string =>
  esNumero(valor) ? formatoPorcentaje(valor * 100, { decimales }) : SIN_DATO;

/** Fecha y hora local (es-BO); con `conSegundos` agrega los segundos. */
export const formatoFechaHora = (
  iso: string | null | undefined,
  { conSegundos = false }: { conSegundos?: boolean } = {},
): string => {
  if (!iso) return SIN_DATO;
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return SIN_DATO;
  return fecha.toLocaleString('es-BO', {
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
    ...(conSegundos ? { second: '2-digit' } : {}),
  });
};

/**
 * Fecha dd/mm/aaaa. Las fechas sin hora ("2026-11-14") se arman a mano: el
 * constructor Date las toma como UTC y en Bolivia (UTC-4) mostraría el día anterior.
 */
export const formatoFecha = (valor: string | null | undefined): string => {
  if (!valor) return SIN_DATO;
  const soloFecha = /^(\d{4})-(\d{2})-(\d{2})$/.exec(valor);
  if (soloFecha) return `${soloFecha[3]}/${soloFecha[2]}/${soloFecha[1]}`;
  const fecha = new Date(valor);
  if (Number.isNaN(fecha.getTime())) return SIN_DATO;
  return fecha.toLocaleDateString('es-BO', { day: '2-digit', month: '2-digit', year: 'numeric' });
};

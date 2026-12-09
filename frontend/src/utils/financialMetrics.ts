import type { ReporteFinanciero } from '../types/api';
import { formatoFraccion, formatoNumero } from './formatoBolivia';

const PERIODO_MES_FIN: Record<number, string> = { 1: '03', 2: '06', 3: '09', 4: '12' };
const PERIODO_DIA_FIN: Record<number, string> = { 1: '31', 2: '30', 3: '30', 4: '31' };

/**
 * Formatea una fecha "YYYY-MM-DD" como "DD/MM/YYYY" sin pasar por el
 * constructor `Date` (que interpreta strings ISO como UTC y puede mostrar
 * un día anterior al real en timezones negativos, ej. Bolivia UTC-4).
 */
function formatYMD(year: number | string, month: string, day: string): string {
  return `${day}/${month}/${year}`;
}

/**
 * Fecha real del cierre del periodo contable de un reporte (la que figura en el PDF),
 * NO la fecha en que nuestro sistema procesó/actualizó el registro.
 */
export function formatFechaInforme(report: ReporteFinanciero): string {
  if (report.fecha_publicacion) {
    const [year, month, day] = report.fecha_publicacion.split('-');
    return formatYMD(year, month, day);
  }
  if (report.trimestre) {
    const mes = PERIODO_MES_FIN[report.trimestre];
    const dia = PERIODO_DIA_FIN[report.trimestre];
    return formatYMD(report.gestion, mes, dia);
  }
  return formatYMD(report.gestion, '12', '31');
}

export type FinancialStatus = 'excelente' | 'saludable' | 'observacion' | 'riesgo';

export interface FinancialPoint {
  label: string;
  date: string;
  gestion: number;
  trimestre: number | null;
  activo: number;
  pasivo: number;
  patrimonio: number;
  activoCorriente: number;
  pasivoCorriente: number;
  liquidez: number;
  endeudamiento: number;
  capitalTrabajo: number;
}

export interface FinancialSnapshot {
  latest: ReporteFinanciero | null;
  previous: ReporteFinanciero | null;
  points: FinancialPoint[];
  activo: number;
  pasivo: number;
  patrimonio: number;
  activoCorriente: number;
  pasivoCorriente: number;
  liquidez: number;
  endeudamiento: number;
  capitalTrabajo: number;
  solvencia: number;
  variacionPatrimonio: number;
  score: number;
  status: FinancialStatus;
  statusLabel: string;
  riskLabel: string;
}

export const formatMoneyCompact = (value: number) =>
  new Intl.NumberFormat('es-BO', {
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value);

/** Ratio en veces con 2 decimales: 1.4321 -> "1,43". Delegado en formatoBolivia. */
export const formatRatio = (value: number) => formatoNumero(value, 2);

/** Fracción como porcentaje con 1 decimal: 0.582 -> "58,2 %". Delegado en formatoBolivia. */
export const formatPercent = (value: number) => formatoFraccion(value, 1);

/** Variación con signo: 0.176 -> "+17,6 %". */
export const formatVariacion = (value: number) => `${value > 0 ? '+' : ''}${formatPercent(value)}`;

const getFinancialValue = (report: ReporteFinanciero | null, key: string): number => {
  if (!report?.datos_extraidos_json) return 0;
  const value = report.datos_extraidos_json[key];
  if (typeof value === 'number') return value;
  if (typeof value === 'string') return Number.parseFloat(value) || 0;
  return 0;
};

export const sortReportsChronologically = (reports: ReporteFinanciero[]) =>
  [...reports].sort((a, b) => a.gestion - b.gestion || (a.trimestre ?? 0) - (b.trimestre ?? 0));

export const sortReportsLatestFirst = (reports: ReporteFinanciero[]) =>
  [...reports].sort((a, b) => b.gestion - a.gestion || (b.trimestre ?? 0) - (a.trimestre ?? 0));

export const getProcessedReports = (reports: ReporteFinanciero[] = []) =>
  reports.filter((report) => report.estado_procesamiento === 'PROCESADO' && report.datos_extraidos_json);

export const toFinancialPoint = (report: ReporteFinanciero): FinancialPoint => {
  const activo = getFinancialValue(report, 'total_activo');
  const pasivo = getFinancialValue(report, 'total_pasivo');
  const patrimonio = getFinancialValue(report, 'total_patrimonio');
  const activoCorriente = getFinancialValue(report, 'total_activo_corriente');
  const pasivoCorriente = getFinancialValue(report, 'total_pasivo_corriente');

  const month = report.trimestre ? ((report.trimestre - 1) * 3 + 1).toString().padStart(2, '0') : '01';
  return {
    label: report.trimestre ? `${report.gestion} T${report.trimestre}` : `${report.gestion}`,
    date: `${report.gestion}-${month}-01`,
    gestion: report.gestion,
    trimestre: report.trimestre,
    activo,
    pasivo,
    patrimonio,
    activoCorriente,
    pasivoCorriente,
    liquidez: pasivoCorriente > 0 ? activoCorriente / pasivoCorriente : 0,
    endeudamiento: activo > 0 ? pasivo / activo : 0,
    capitalTrabajo: activoCorriente - pasivoCorriente,
  };
};

export interface HealthScoreBreakdown {
  liquidez: { score: number; max: number };
  endeudamiento: { score: number; max: number };
  crecimiento: { score: number; max: number };
  solvencia: { score: number; max: number };
}

export function getHealthScoreBreakdown(params: {
  liquidez: number;
  endeudamiento: number;
  crecimientoPatrimonial: number;
  solvencia?: number;
}): HealthScoreBreakdown {
  return {
    liquidez: { score: Math.min(35, Math.max(0, (params.liquidez - 0.8) / 0.7 * 35)), max: 35 },
    endeudamiento: { score: Math.min(35, Math.max(0, (0.9 - params.endeudamiento) / 0.5 * 35)), max: 35 },
    crecimiento: { score: Math.min(20, Math.max(0, (params.crecimientoPatrimonial + 0.15) / 0.25 * 20)), max: 20 },
    solvencia: {
      score: params.solvencia != null ? Math.min(10, Math.max(0, (params.solvencia - 1.0) / 1.0 * 10)) : 0,
      max: 10,
    },
  };
}

/**
 * Texto de la salud financiera armado por reglas a partir de cada componente:
 * fortaleza si alcanza `umbralFortaleza` de su peso, a vigilar si queda por
 * debajo de `umbralVigilar`. Los umbrales vienen del backend.
 */
export function resumenSalud(
  componentes: { nombre: string; score: number; max: number }[],
  umbralFortaleza: number,
  umbralVigilar: number,
): string {
  const lista = (nombres: string[]) =>
    nombres.length > 1 ? `${nombres.slice(0, -1).join(', ')} y ${nombres[nombres.length - 1]}` : nombres[0];
  const fortalezas = componentes.filter((c) => c.score / c.max >= umbralFortaleza).map((c) => c.nombre.toLowerCase());
  const vigilar = componentes.filter((c) => c.score / c.max < umbralVigilar).map((c) => c.nombre.toLowerCase());
  const partes: string[] = [];
  if (fortalezas.length) partes.push(`Fortalezas: ${lista(fortalezas)}.`);
  if (vigilar.length) partes.push(`A vigilar: ${lista(vigilar)}.`);
  if (!partes.length) partes.push('Ningún componente destaca ni queda rezagado: todos están en un nivel intermedio.');
  return partes.join(' ');
}

export type NivelComponente = 'favorable' | 'intermedio' | 'vigilar';

/** Semáforo de un componente del puntaje, con los mismos umbrales que el texto de salud. */
export function nivelComponente(
  componente: { score: number; max: number },
  umbralFortaleza: number,
  umbralVigilar: number,
): NivelComponente {
  const fraccion = componente.max > 0 ? componente.score / componente.max : 0;
  if (fraccion >= umbralFortaleza) return 'favorable';
  if (fraccion < umbralVigilar) return 'vigilar';
  return 'intermedio';
}

export function calculateFinancialHealthScore(params: {
  liquidez: number;
  endeudamiento: number;
  crecimientoPatrimonial: number;
  solvencia?: number;
}): number {
  const b = getHealthScoreBreakdown(params);
  const total = b.liquidez.score + b.endeudamiento.score + b.crecimiento.score + b.solvencia.score;
  return Math.round(Math.min(100, Math.max(0, total)));
}

export function classifyHealthScore(score: number): FinancialStatus {
  if (score >= 80) return 'excelente';
  if (score >= 60) return 'saludable';
  if (score >= 40) return 'observacion';
  return 'riesgo';
}

export const healthLabelMap: Record<FinancialStatus, { status: string; risk: string }> = {
  excelente: { status: 'Excelente', risk: 'Riesgo muy bajo' },
  saludable: { status: 'Saludable', risk: 'Riesgo bajo' },
  observacion: { status: 'En observación', risk: 'Riesgo medio' },
  riesgo: { status: 'En riesgo', risk: 'Riesgo alto' },
};

export const buildFinancialSnapshot = (reports: ReporteFinanciero[] = []): FinancialSnapshot => {
  const processed = getProcessedReports(reports);
  const latestFirst = sortReportsLatestFirst(processed);
  const latest = latestFirst[0] ?? null;
  const previous = latestFirst[1] ?? null;
  const points = sortReportsChronologically(processed).map(toFinancialPoint);
  const latestPoint = latest ? toFinancialPoint(latest) : null;
  const previousPatrimonio = previous ? getFinancialValue(previous, 'total_patrimonio') : 0;
  const variacionPatrimonio =
    latestPoint && previousPatrimonio !== 0
      ? (latestPoint.patrimonio - previousPatrimonio) / previousPatrimonio
      : 0;

  const solvencia = latestPoint && latestPoint.pasivo > 0 ? latestPoint.activo / latestPoint.pasivo : 0;

  const score = calculateFinancialHealthScore({
    liquidez: latestPoint?.liquidez ?? 0,
    endeudamiento: latestPoint?.endeudamiento ?? 0,
    crecimientoPatrimonial: variacionPatrimonio,
    solvencia,
  });
  const status = classifyHealthScore(score);
  const labels = healthLabelMap[status];

  return {
    latest,
    previous,
    points,
    activo: latestPoint?.activo ?? 0,
    pasivo: latestPoint?.pasivo ?? 0,
    patrimonio: latestPoint?.patrimonio ?? 0,
    activoCorriente: latestPoint?.activoCorriente ?? 0,
    pasivoCorriente: latestPoint?.pasivoCorriente ?? 0,
    liquidez: latestPoint?.liquidez ?? 0,
    endeudamiento: latestPoint?.endeudamiento ?? 0,
    capitalTrabajo: latestPoint?.capitalTrabajo ?? 0,
    solvencia,
    variacionPatrimonio,
    score,
    status,
    statusLabel: labels.status,
    riskLabel: labels.risk,
  };
};

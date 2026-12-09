// Revisión humana de reportes (backend: services/ingestion/revision_humana.py).

export const CAMPOS_TOTALES = [
  'total_activo_corriente',
  'total_activo_no_corriente',
  'total_activo',
  'total_pasivo_corriente',
  'total_pasivo_no_corriente',
  'total_pasivo',
  'total_patrimonio',
] as const;

export type CampoTotal = (typeof CAMPOS_TOTALES)[number];

export const ETIQUETA_TOTAL: Record<CampoTotal, string> = {
  total_activo_corriente: 'Activo corriente',
  total_activo_no_corriente: 'Activo no corriente',
  total_activo: 'Total activo',
  total_pasivo_corriente: 'Pasivo corriente',
  total_pasivo_no_corriente: 'Pasivo no corriente',
  total_pasivo: 'Total pasivo',
  total_patrimonio: 'Total patrimonio',
};

export interface HallazgoRevision {
  tipo: string;
  severidad: 'ERROR' | 'REVISION' | string;
  valor: number | string | null;
  detalle: string;
}

export interface SugerenciaSigno {
  descripcion: string;
  valores_sugeridos: Partial<Record<CampoTotal, number>>;
}

export interface CuentaRevision {
  id_cuenta: number;
  codigo: string;
  nombre: string;
  valor: number;
}

export interface DetalleRevision {
  id_reporte: number;
  empresa: { id_empresa: number; nombre: string; codigo_bbv: string };
  gestion: number;
  trimestre: number | null;
  estado_procesamiento: string;
  mensaje_error: string | null;
  unidad: string | null;
  url_pdf: string;
  tiene_pdf: boolean;
  totales: Record<CampoTotal, number | null>;
  ecuacion: {
    activo: number | null;
    pasivo: number | null;
    patrimonio: number | null;
    diferencia: number | null;
    cuadra: boolean;
    tolerancia: number;
  };
  cuentas: CuentaRevision[];
  observaciones: string[];
  sugerencias: SugerenciaSigno[];
  hallazgos: HallazgoRevision[];
  revision: {
    resultado: 'ACEPTADO' | 'CORREGIDO' | 'SUGERENCIA' | 'RECHAZADO' | null;
    revisado_por: string | null;
    revisado_en: string | null;
    comentario: string | null;
  };
}

export interface ReportePendiente {
  id_reporte: number;
  empresa_nombre: string;
  codigo_bbv: string;
  gestion: number;
  trimestre: number | null;
  estado_procesamiento: string;
  cantidad_hallazgos: number;
  tipos_hallazgo: string[];
  motivo: string;
}

export const ETIQUETA_HALLAZGO: Record<string, string> = {
  ECUACION_CONTABLE: 'Ecuación contable descuadrada',
  SUBTOTALES_ACTIVO: 'Subtotales de activo no suman',
  SUBTOTALES_PASIVO: 'Subtotales de pasivo no suman',
  VARIACION_ATIPICA: 'Variación mayor a ±50 %',
  VARIACION_NO_CALCULABLE: 'Variación no calculable',
  HUECO_SERIE: 'Hueco en la serie',
  ACTIVO_NEGATIVO: 'Activo negativo',
  TOTAL_FALTANTE: 'Total faltante',
  PATRIMONIO_NEGATIVO: 'Patrimonio negativo',
};

export const ETIQUETA_RESULTADO_REVISION: Record<string, string> = {
  ACEPTADO: 'Aceptado tal como estaba',
  CORREGIDO: 'Corregido y aceptado',
  SUGERENCIA: 'Sugerencia de signo aplicada',
  RECHAZADO: 'Rechazado',
};

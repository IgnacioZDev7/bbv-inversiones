/** Respuesta de GET /api/dashboard/paneles/ (secciones según el rol). */
export interface SectorMercado {
  sector: string;
  empresas: number;
  con_datos: number;
  endeudamiento_mediana: number | null;
  liquidez_mediana: number | null;
}

export interface PanelAuditoria {
  hallazgos_por_trimestre: { periodo: string; hallazgos: number; errores: number }[];
  hallazgos_por_tipo: { tipo: string; cantidad: number }[];
  actividad_por_dia: { fecha: string; eventos: number }[];
  actividad_por_usuario: { usuario: string; eventos: number }[];
}

export interface PanelAnalisis {
  cobertura_por_sector: { sector: string; empresas: number; con_datos: number }[];
  procesados_por_trimestre: { periodo: string; cantidad: number }[];
  mas_consultadas: { id_empresa: number; codigo_bbv: string; nombre: string; consultas: number }[];
}

export interface PanelesDashboard {
  mercado: { por_sector: SectorMercado[] };
  auditoria?: PanelAuditoria;
  analisis?: PanelAnalisis;
}

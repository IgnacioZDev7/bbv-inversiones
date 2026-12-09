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

export type Confianza = 'CONFIABLE' | 'REVISAR' | 'INCONSISTENTE';

export type EstadoVerificacion = 'PENDIENTE' | 'CONFIRMADA' | 'EDITADA' | 'SIGNO_APLICADO' | 'AGREGADA';

export type GrupoCuenta =
  | 'ACTIVO_CORRIENTE'
  | 'ACTIVO_NO_CORRIENTE'
  | 'PASIVO_CORRIENTE'
  | 'PASIVO_NO_CORRIENTE'
  | 'PATRIMONIO'
  | 'OTRAS';

export interface CuentaRevision {
  id_cuenta: number;
  codigo: string;
  nombre: string;
  valor: number;
  grupo: GrupoCuenta;
  confianza: Confianza;
  motivos: string[];
  estado_verificacion: EstadoVerificacion;
  valor_original: number | null;
  signo_sugerido: boolean;
}

export interface TotalVerificacion {
  confianza: Confianza;
  motivos: string[];
  estado_verificacion: EstadoVerificacion;
  valor_original: number | null;
  valor_sugerido: number | null;
}

export interface RubroVerificacion {
  suma_cuentas: number;
  total: number | null;
  diferencia: number | null;
  cuadra: boolean;
  cantidad: number;
}

export interface ResumenVerificacion {
  total: number;
  revisables: number;
  pendientes: number;
  editable: boolean;
  con_cambios: boolean;
  rubros: Record<'activo' | 'pasivo' | 'patrimonio', RubroVerificacion>;
}

export type DecisionVerificacion = 'CONFIRMAR' | 'EDITAR' | 'APLICAR_SIGNO' | 'DESCARTAR' | 'AGREGAR' | 'APLICAR_SUGERENCIA';

export interface DatosDecision {
  accion: DecisionVerificacion;
  id_cuenta?: number;
  ids_cuenta?: number[];
  campo?: CampoTotal;
  valor?: number | string;
  codigo?: string;
  nombre?: string;
  indice?: number;
}

export const ETIQUETA_GRUPO: Record<GrupoCuenta, string> = {
  ACTIVO_CORRIENTE: 'Activo corriente',
  ACTIVO_NO_CORRIENTE: 'Activo no corriente',
  PASIVO_CORRIENTE: 'Pasivo corriente',
  PASIVO_NO_CORRIENTE: 'Pasivo no corriente',
  PATRIMONIO: 'Patrimonio',
  OTRAS: 'Otras cuentas',
};

export const ETIQUETA_ESTADO_VERIFICACION: Record<EstadoVerificacion, string> = {
  PENDIENTE: 'Pendiente',
  CONFIRMADA: 'Confirmada',
  EDITADA: 'Editada',
  SIGNO_APLICADO: 'Signo aplicado',
  AGREGADA: 'Agregada',
};

export interface EventoLineaTiempo {
  id: number;
  fecha: string;
  usuario: string | null;
  accion: string;
  decision: string | null;
  cuenta: string | null;
  valor_anterior: number | string | null;
  valor_nuevo: number | string | null;
  motivo: string | null;
  descripcion: string;
}

export interface LineaTiempoReporte {
  id_reporte: number;
  empresa: string;
  gestion: number;
  trimestre: number | null;
  estado_procesamiento: string;
  mensaje_error: string | null;
  ejecucion: {
    id_ejecucion: number;
    fecha_inicio: string;
    fecha_fin: string | null;
    usuario: string | null;
    estado: string;
    mensaje: string;
    aprobado_por_regla: boolean;
    etapas: { clave: string; nombre: string; estado: string; duracion_ms: number | null; error: string }[];
  } | null;
  hallazgos: HallazgoRevision[];
  eventos: EventoLineaTiempo[];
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
  totales_verificacion: Record<CampoTotal, TotalVerificacion>;
  verificacion: ResumenVerificacion;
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

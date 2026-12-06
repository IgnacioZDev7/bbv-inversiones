// ============================================================
// src/types/proyeccion.ts
// Tipos de las respuestas de /api/proyeccion/ (red de proyección
// financiera). Reflejan apps/analytics/proyeccion.py del backend.
// ============================================================

export type VariableProyeccion = 'activo' | 'pasivo' | 'patrimonio';

export interface ResumenVersion {
  id_version: number;
  etiqueta: string;
  receta: string;
  datos_hasta: string;
  fecha_entrenamiento: string;
  fecha_activacion: string | null;
}

export interface EmpresaProyeccion {
  codigo: string;
  nombre: string;
  sector: string;
}

// --- Proyección de una empresa ---

export interface PuntoHistoria {
  trimestre: string;
  activo: number | null;
  pasivo: number | null;
  patrimonio: number | null;
}

export interface CeldaProyeccion {
  nivel_bs: number;
  variacion_log: number;
  variacion_pct: number;
  variacion_acumulada_pct: number;
  banda_inferior_bs: number | null;
  banda_superior_bs: number | null;
}

export interface PasoProyeccion {
  h: number;
  trimestre: string;
  activo: CeldaProyeccion;
  pasivo: CeldaProyeccion;
  patrimonio: CeldaProyeccion;
}

export interface RespuestaProyeccionEmpresa {
  empresa: EmpresaProyeccion;
  version: ResumenVersion;
  aviso: string;
  unidad: string;
  ultimo_trimestre: string | null;
  historia: PuntoHistoria[];
  proyeccion: PasoProyeccion[] | null;
  motivo_sin_proyeccion: string | null;
}

// --- Proyección por sector ---

export interface VariacionSector {
  h: number;
  trimestre: string;
  variacion_pct: number;
  variacion_acumulada_pct: number;
}

export interface EmpresaSectorProyeccion {
  codigo: string;
  nombre: string;
  ultimo_trimestre: string;
  variaciones: Record<VariableProyeccion, VariacionSector[]>;
}

export interface RespuestaProyeccionSector {
  sector: { id_sector: number; nombre: string };
  version: ResumenVersion;
  aviso: string;
  empresas: EmpresaSectorProyeccion[];
  sin_proyeccion: { codigo: string; nombre: string; motivo: string }[];
}

// --- Panel de validación ---

export type ModeloValidacion = 'red' | 'naive' | 'naive_estacional';

/** Valores por horizonte ("1".."4") y variable; null si no hubo pares. */
export type PorHorizonte<T> = Record<string, Record<VariableProyeccion, T>>;

export interface CoberturaBanda {
  cobertura: number | null;
  n: number;
}

/** Las claves pueden faltar en versiones con métricas incompletas. */
export interface MetricasValidacion {
  mae_variacion?: Partial<Record<ModeloValidacion, PorHorizonte<number | null>>>;
  mae_variacion_promedio?: Partial<Record<ModeloValidacion, number | null>>;
  n_pares?: PorHorizonte<number>;
  cobertura_banda?: {
    objetivo: number;
    global: CoberturaBanda;
    por_horizonte: Record<string, CoberturaBanda>;
  };
}

export interface RespuestaValidacion {
  version: ResumenVersion;
  aviso: string;
  origen: string | null;
  fuente: string | null;
  trimestres: string[] | null;
  trimestres_sin_real: string[] | null;
  nota: string | null;
  metricas: MetricasValidacion | null;
  empresas: EmpresaProyeccion[];
}

export interface FilaValidacion {
  h: number;
  trimestre: string;
  predicho_bs: number;
  real_bs: number | null;
  error_abs_bs: number | null;
  error_pct: number | null;
  banda_inferior_bs: number | null;
  banda_superior_bs: number | null;
  dentro_banda: boolean | null;
  variacion_predicha: number;
  variacion_real: number | null;
  naive_bs: number | null;
  naive_estacional_bs: number | null;
}

export interface RespuestaValidacionEmpresa {
  version: ResumenVersion;
  aviso: string;
  origen: string | null;
  trimestres: string[] | null;
  empresa: EmpresaProyeccion;
  series: Record<VariableProyeccion, FilaValidacion[]>;
}

// --- Versiones y reentrenamiento ---

export type EstadoVersion = 'CANDIDATA' | 'ACTIVA' | 'RECHAZADA' | 'RETIRADA';

/** Solo las claves de `metricas` que muestra el frontend; todas opcionales. */
export interface MetricasVersion {
  evaluacion_ventana_reciente?: {
    origen?: string;
    ventana?: string[];
    puntajes?: Record<string, number | null>;
  };
  cobertura_ventana_reciente?: { objetivo?: number; global?: CoberturaBanda };
  campeon_retador?: {
    puntaje_retadora?: number | null;
    puntaje_campeona?: number | null;
    puntaje_naive?: number | null;
    version_campeona?: string | null;
    decision?: 'ACTIVADA' | 'RECHAZADA';
  };
  validacion_2026?: {
    origen?: string;
    mae_variacion_promedio?: Record<ModeloValidacion, number | null>;
  };
  [clave: string]: unknown;
}

export interface VersionModeloProyeccion {
  id_version: number;
  etiqueta: string;
  receta: string;
  estado: EstadoVersion;
  fecha_entrenamiento: string;
  datos_hasta: string;
  snapshot_sha256: string;
  metricas: MetricasVersion;
  entrenada_por: string | null;
  activada_por: string | null;
  fecha_activacion: string | null;
  motivo_decision: string;
}

export type EstadoEjecucion = 'EN_PROCESO' | 'EXITOSO' | 'ERROR';

export interface RespuestaReentrenar {
  id_ejecucion: number;
  estado: EstadoEjecucion;
  mensaje: string;
}

export interface ResultadoReentrenamiento {
  mensaje?: string;
  error?: string;
  etiqueta?: string;
  decision?: 'ACTIVADA' | 'RECHAZADA';
  motivo?: string;
  version_campeona?: string | null;
  puntaje_retadora?: number | null;
  puntaje_campeona?: number | null;
}

export interface EstadoReentrenamiento {
  id_ejecucion: number;
  estado: EstadoEjecucion;
  fecha_inicio: string;
  fecha_fin: string | null;
  resultado: ResultadoReentrenamiento | null;
}

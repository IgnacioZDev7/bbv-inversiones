// ============================================================
// src/services/apiServices.ts
// Capa de acceso a la API. Todos los componentes deben pasar
// por aquí — nunca importar apiClient directamente en UI.
// ============================================================

import apiClient from '../api/client';
import { saveBlobResponse, downloadTimestamp } from '../utils/fileDownload';
import type {
  PaginatedResponse,
  Empresa,
  SectorEmpresa,
  ReporteFinanciero,
  Usuario,
  EmpresaParams,
  ReporteParams,
  DashboardKPIs,
  ChatRequest,
  ChatResponse,
} from '../types/api';
import type {
  RespuestaProyeccionEmpresa,
  RespuestaProyeccionSector,
  RespuestaValidacion,
  RespuestaValidacionEmpresa,
  VersionModeloProyeccion,
  RespuestaReentrenar,
  EstadoReentrenamiento,
} from '../types/proyeccion';
import type { CampoTotal, DatosDecision, DetalleRevision, LineaTiempoReporte, ReportePendiente } from '../types/revision';
import type { PanelesDashboard } from '../types/paneles';
import type {
  DetalleBitacora,
  EntradaBitacora,
  FiltrosBitacora,
  OpcionesBitacora,
} from '../types/auditoria';

// Las funciones getAll* piden páginas del tamaño máximo que admite el backend
// (core.pagination.StandardPagination.max_page_size) para no multiplicar las
// peticiones y no agotar el límite por usuario (throttling).
const TAMANO_PAGINA_MAXIMO = 500;

// ──────────────────────────────────────────────────────────────
// EMPRESAS
// ──────────────────────────────────────────────────────────────

export const getEmpresas = (params?: EmpresaParams) =>
  apiClient
    .get<PaginatedResponse<Empresa>>('/empresas/', { params })
    .then((r) => r.data);

export const getAllEmpresas = async (params?: Omit<EmpresaParams, 'page'>): Promise<Empresa[]> => {
  const results: Empresa[] = [];
  let page = 1;
  let hasMore = true;
  while (hasMore) {
    const res = await getEmpresas({ page_size: TAMANO_PAGINA_MAXIMO, ...params, page });
    results.push(...res.results);
    hasMore = res.next !== null;
    page++;
  }
  return results;
};

export const getEmpresaById = (id: number) =>
  apiClient
    .get<Empresa>(`/empresas/${id}/`)
    .then((r) => r.data);

// ──────────────────────────────────────────────────────────────
// SECTORES
// ──────────────────────────────────────────────────────────────

export const getSectores = (params?: { page?: number; page_size?: number }) =>
  apiClient
    .get<PaginatedResponse<SectorEmpresa>>('/sectores/', { params })
    .then((r) => r.data);

export const getAllSectores = async (): Promise<SectorEmpresa[]> => {
  const results: SectorEmpresa[] = [];
  let page = 1;
  let hasMore = true;
  while (hasMore) {
    const res = await getSectores({ page, page_size: TAMANO_PAGINA_MAXIMO });
    results.push(...res.results);
    hasMore = res.next !== null;
    page++;
  }
  return results;
};

// ──────────────────────────────────────────────────────────────
// REPORTES FINANCIEROS
// Regla de arquitectura: siempre filtrar por empresa en dashboards financieros.
// Para el Dashboard Administrativo, se permite obtener los últimos registros
// con un límite estricto (page_size).
// ──────────────────────────────────────────────────────────────

export const getReportes = (params?: ReporteParams) =>
  apiClient
    .get<PaginatedResponse<ReporteFinanciero>>('/reportes/', { params })
    .then((r) => r.data);

export const getReportesByEmpresa = (empresaId: number, params?: Omit<ReporteParams, 'empresa'>) =>
  getReportes({ empresa: empresaId, ...params });

export const getLatestReportes = (limit: number = 5) =>
  getReportes({ page_size: limit });

export const getAllReportes = async (params?: Omit<ReporteParams, 'page'>): Promise<ReporteFinanciero[]> => {
  const results: ReporteFinanciero[] = [];
  let page = 1;
  let hasMore = true;
  while (hasMore) {
    const res = await getReportes({ page_size: TAMANO_PAGINA_MAXIMO, ...params, page });
    results.push(...res.results);
    hasMore = res.next !== null;
    page++;
  }
  return results;
};

// ──────────────────────────────────────────────────────────────
// USUARIOS
// ──────────────────────────────────────────────────────────────

export const getUsuarios = (params?: { page?: number; page_size?: number }) =>
  apiClient
    .get<PaginatedResponse<Usuario>>('/usuarios/', { params })
    .then((r) => r.data);

// Listado: solo Administrador (nunca incluye CI, celular ni fecha de
// nacimiento). Detalle: solo el Administrador o el propio usuario.
export const getUsuario = (id: number) =>
  apiClient
    .get<Usuario>(`/usuarios/${id}/`)
    .then((r) => r.data);

export const getCurrentUser = () =>
  apiClient
    .get<Usuario>('/accounts/me/')
    .then((r) => r.data);

export const getAllUsuarios = async (): Promise<Usuario[]> => {
  const results: Usuario[] = [];
  let page = 1;
  let hasMore = true;
  while (hasMore) {
    const res = await getUsuarios({ page, page_size: TAMANO_PAGINA_MAXIMO });
    results.push(...res.results);
    hasMore = res.next !== null;
    page++;
  }
  return results;
};

// ──────────────────────────────────────────────────────────────
// ADMIN CRUD — Usuarios, Empresas, Sectores, Reportes
// ──────────────────────────────────────────────────────────────

export const createUsuario = (data: Partial<Usuario>) =>
  apiClient.post<Usuario>('/usuarios/', data).then((r) => r.data);

export const updateUsuario = (id: number, data: Partial<Usuario>) =>
  apiClient.patch<Usuario>(`/usuarios/${id}/`, data).then((r) => r.data);

export const deleteUsuario = (id: number) =>
  apiClient.delete(`/usuarios/${id}/`).then((r) => r.data);

export const cambiarGrupoUsuario = (id: number, nombreGrupo: string) =>
  apiClient.post(`/usuarios/${id}/cambiar-grupo/`, { nombre_grupo: nombreGrupo }).then((r) => r.data);

export const createEmpresa = (data: Partial<Empresa>) =>
  apiClient.post<Empresa>('/empresas/', data).then((r) => r.data);

export const updateEmpresa = (id: number, data: Partial<Empresa>) =>
  apiClient.patch<Empresa>(`/empresas/${id}/`, data).then((r) => r.data);

export const deleteEmpresa = (id: number) =>
  apiClient.delete(`/empresas/${id}/`).then((r) => r.data);

export const createSector = (data: Partial<SectorEmpresa>) =>
  apiClient.post<SectorEmpresa>('/sectores/', data).then((r) => r.data);

export const updateSector = (id: number, data: Partial<SectorEmpresa>) =>
  apiClient.patch<SectorEmpresa>(`/sectores/${id}/`, data).then((r) => r.data);

export const deleteSector = (id: number) =>
  apiClient.delete(`/sectores/${id}/`).then((r) => r.data);

export const updateReporte = (id: number, data: Partial<ReporteFinanciero>) =>
  apiClient.patch<ReporteFinanciero>(`/reportes/${id}/`, data).then((r) => r.data);


// ──────────────────────────────────────────────────────────────
// CHAT
// ──────────────────────────────────────────────────────────────

export const sendChatMessage = (data: ChatRequest) =>
  apiClient
    .post<ChatResponse>('/chat/', data)
    .then((r) => r.data);

// ──────────────────────────────────────────────────────────────
// PIPELINE
// ──────────────────────────────────────────────────────────────

export const ejecutarPipeline = (empresaId: number, gestion: number, trimestre: number) =>
  apiClient
    .post(`/empresas/${empresaId}/actualizar-reportes/`, { gestion, trimestre })
    .then((r) => r.data);

// ── Ejecuciones del pipeline en segundo plano (/api/pipeline/...) ──
export type EstadoGrilla = 'procesado' | 'revision' | 'error' | 'disponible' | 'no_publicado';

/** Diagnóstico por HEAD de un reporte en ERROR (`manage.py diagnosticar_errores`). */
export type DiagnosticoError = 'NO_PUBLICADO_BBV' | 'REINTENTABLE';

export interface PeriodoGrilla {
  gestion: number;
  trimestre: number;
  estado: EstadoGrilla;
  id_reporte: number | null;
  /** Solo en los periodos con estado 'error'; nulo si aún no se diagnosticó. */
  diagnostico_error: DiagnosticoError | null;
  publicacion_estimada: string;
}

export type EstadoPeriodoEjecucion =
  | 'pendiente' | 'en_curso' | 'procesado' | 'verificar' | 'revision' | 'error' | 'cancelado';

export interface EtapaEjecucion {
  clave: 'descarga' | 'extraccion' | 'limpieza' | 'validacion';
  nombre: string;
  estado: EstadoPeriodoEjecucion;
  duracion_ms: number | null;
  error: string;
}

export interface PeriodoEjecucion {
  gestion: number;
  trimestre: number;
  estado: EstadoPeriodoEjecucion;
  etapas: EtapaEjecucion[];
  id_reporte: number | null;
  mensaje: string;
  hallazgos: number;
  aprobado_por_regla: boolean;
}

export interface EjecucionEnSegundoPlano {
  id_ejecucion: number;
  empresa: number;
  empresa_codigo: string;
  empresa_nombre: string;
  usuario: string | null;
  estado: 'EN_CURSO' | 'COMPLETADO' | 'CANCELADO' | 'ERROR';
  aprobar_automatico: boolean;
  periodos: PeriodoEjecucion[];
  total: number;
  terminados: number;
  mensaje_error: string;
  fecha_inicio: string;
  fecha_fin: string | null;
  omitidos?: { gestion: number; trimestre: number; motivo: string }[];
}

export const getPeriodosPipeline = (empresa: number, desde: number, hasta: number) =>
  apiClient
    .get<{ plazo_publicacion_dias: number; periodos: PeriodoGrilla[] }>('/pipeline/periodos/', {
      params: { empresa, desde, hasta },
    })
    .then((r) => r.data);

export const iniciarEjecucionPipeline = (
  empresa: number,
  periodos: { gestion: number; trimestre: number }[],
  aprobarAutomatico = true,
) =>
  apiClient
    .post<EjecucionEnSegundoPlano>('/pipeline/ejecuciones/', { empresa, periodos, aprobar_automatico: aprobarAutomatico })
    .then((r) => r.data);

export const getEjecucionPipeline = (id: number) =>
  apiClient.get<EjecucionEnSegundoPlano>(`/pipeline/ejecuciones/${id}/`).then((r) => r.data);

export const cancelarEjecucionPipeline = (id: number) =>
  apiClient.post<EjecucionEnSegundoPlano>(`/pipeline/ejecuciones/${id}/cancelar/`).then((r) => r.data);

// ──────────────────────────────────────────────────────────────
// PERFIL — Completar/actualizar perfil del usuario autenticado
// ──────────────────────────────────────────────────────────────

export interface CompleteProfilePayload {
  nombre?: string;
  apellido_paterno?: string;
  apellido_materno?: string;
  email?: string;
  ci?: string;
  celular?: string;
  fecha_nacimiento?: string;
}

export const completarPerfil = (data: CompleteProfilePayload) =>
  apiClient
    .patch<Usuario>('/usuarios/me/completar_perfil/', data)
    .then((r) => r.data);

// Login con correo y contraseña (LoginConContrasenaView). Responde 400 ante
// credenciales inválidas o cuenta desactivada y 429 al superar el límite.
export interface RespuestaLogin {
  access: string;
  refresh: string;
  user: unknown;
}

export const loginConCorreo = (email: string, password: string) =>
  apiClient
    .post<RespuestaLogin>('/auth/login/', { email, password })
    .then((r) => r.data);

// Exige la contraseña actual; el backend aplica los validadores de contraseña.
// Edición de los datos personales del propio usuario (PerfilPropioSerializer).
export interface DatosPerfilPropio {
  nombre: string;
  apellido_paterno: string;
  apellido_materno: string;
  ci: string | null;
  celular: string | null;
  fecha_nacimiento: string | null;
}

export const actualizarPerfilPropio = (datos: DatosPerfilPropio) =>
  apiClient.patch<Usuario>('/usuarios/me/', datos).then((r) => r.data);

// Primera contraseña de una cuenta creada solo con Google.
export const establecerPassword = (passwordNueva: string) =>
  apiClient
    .post<{ detail: string }>('/usuarios/me/establecer_password/', {
      password1: passwordNueva,
      password2: passwordNueva,
    })
    .then((r) => r.data);

// Foto de perfil: se descarga como blob porque la ruta exige el token JWT.
export const obtenerFotoPerfil = () =>
  apiClient.get<Blob>('/usuarios/me/foto/', { responseType: 'blob' }).then((r) => r.data);

export const subirFotoPerfil = (archivo: File) => {
  const datos = new FormData();
  datos.append('foto', archivo);
  return apiClient
    .post<Usuario>('/usuarios/me/foto/', datos, { headers: { 'Content-Type': 'multipart/form-data' } })
    .then((r) => r.data);
};

export const borrarFotoPerfil = () => apiClient.delete('/usuarios/me/foto/');

export const cambiarPassword = (passwordActual: string, passwordNueva: string) =>
  apiClient
    .post<{ detail: string }>('/auth/password/change/', {
      old_password: passwordActual,
      new_password1: passwordNueva,
      new_password2: passwordNueva,
    })
    .then((r) => r.data);

// ──────────────────────────────────────────────────────────────
// KPIs del Dashboard General
// Usa Promise.all para paralelizar — cada endpoint retorna `count`
// porque la paginación global está activa (PAGE_SIZE=10).
// ──────────────────────────────────────────────────────────────

export const getDashboardKPIs = async (): Promise<DashboardKPIs> => {
  const [empresas, sectores, reportes, usuarios] = await Promise.all([
    apiClient.get<PaginatedResponse<Empresa>>('/empresas/', { params: { page_size: 1 } }),
    apiClient.get<PaginatedResponse<SectorEmpresa>>('/sectores/', { params: { page_size: 1 } }),
    // ⚠ ÚNICA excepción permitida de /reportes/ sin filtro de empresa:
    // es un conteo agregado para el KPI, no para graficar.
    apiClient.get<PaginatedResponse<ReporteFinanciero>>('/reportes/', { params: { page_size: 1 } }),
    apiClient.get<PaginatedResponse<Usuario>>('/usuarios/', { params: { page_size: 1 } }),
  ]);

  return {
    total_empresas: empresas.data.count,
    total_sectores: sectores.data.count,
    total_reportes: reportes.data.count,
    total_usuarios: usuarios.data.count,
  };
};

// ──────────────────────────────────────────────────────────────
// DASHBOARD — Datos agregados para dashboards del frontend
// ──────────────────────────────────────────────────────────────

export interface DashboardData {
  /** Empresas registradas (activas e inactivas). */
  total_empresas: number;
  empresas_activas: number;
  total_sectores: number;
  total_reportes: number;
  total_usuarios: number;
  empresas_procesadas: number;
  reportes_procesados: number;
  /** En ERROR, sin contar los que la BBV nunca publicó. */
  reportes_con_error: number;
  /** En ERROR porque la BBV no publicó el PDF: no son fallas del pipeline. */
  reportes_no_publicados_bbv: number;
  reportes_pendientes: number;
  reportes_en_revision: number;
  ultimos_reportes: Array<{
    empresa_nombre: string;
    gestion: number;
    trimestre: number | null;
    estado_procesamiento: string;
    updated_at: string;
  }>;
  empresas_por_sector: Array<{ sector_nombre: string; count: number }>;
  reportes_por_estado: Array<{ estado: string; count: number }>;
  ultimos_usuarios: Array<{
    nombre: string;
    email: string;
    group_names: string[];
    activo: boolean;
    created_at: string;
  }>;
  actividad_7_dias: Array<{
    fecha: string;
    dia_semana: string;
    procesados: number;
    errores: number;
  }>;
}

export const getDashboardData = () =>
  apiClient.get<DashboardData>('/dashboard/').then((r) => r.data);

// ──────────────────────────────────────────────────────────────
// PROYECCIÓN FINANCIERA (red neuronal, versión ACTIVA del modelo)
// Lectura: cualquier usuario autenticado. Versiones/reentrenamiento:
// el reentrenamiento y su estado son solo para Administrador.
// ──────────────────────────────────────────────────────────────

export const getProyeccionEmpresa = (codigo: string) =>
  apiClient
    .get<RespuestaProyeccionEmpresa>(`/proyeccion/empresas/${encodeURIComponent(codigo)}/`)
    .then((r) => r.data);

export const getProyeccionSector = (idSector: number) =>
  apiClient
    .get<RespuestaProyeccionSector>(`/proyeccion/sectores/${idSector}/`)
    .then((r) => r.data);

export const getValidacionProyeccion = () =>
  apiClient
    .get<RespuestaValidacion>('/proyeccion/validacion/')
    .then((r) => r.data);

export const getValidacionProyeccionEmpresa = (codigo: string) =>
  apiClient
    .get<RespuestaValidacionEmpresa>(`/proyeccion/validacion/${encodeURIComponent(codigo)}/`)
    .then((r) => r.data);

export const getVersionesProyeccion = () =>
  apiClient
    .get<VersionModeloProyeccion[]>('/proyeccion/versiones/')
    .then((r) => r.data);

export const reentrenarProyeccion = () =>
  apiClient
    .post<RespuestaReentrenar>('/proyeccion/reentrenar/')
    .then((r) => r.data);

export const getEstadoReentrenamiento = (idEjecucion: number) =>
  apiClient
    .get<EstadoReentrenamiento>(`/proyeccion/reentrenamientos/${idEjecucion}/`)
    .then((r) => r.data);

// ──────────────────────────────────────────────────────────────
// EXPORTACIONES CSV / EXCEL / PDF
// Los archivos se guardan con `saveBlobResponse` (utils/fileDownload).
// ──────────────────────────────────────────────────────────────

export type ExportFormat = 'csv' | 'excel' | 'pdf';

/**
 * Turn an axios failure into a message for the user.
 *
 * Blob requests need special care: DRF still answers JSON on error, but axios
 * hands it back as a Blob because of `responseType: 'blob'`.
 */
export async function getApiErrorMessage(error: unknown, fallback: string): Promise<string> {
  const response = (error as { response?: { data?: unknown; status?: number } })?.response;
  const data = response?.data;

  if (data instanceof Blob) {
    try {
      const parsed = JSON.parse(await data.text());
      if (typeof parsed?.error === 'string') return parsed.error;
      if (typeof parsed?.detail === 'string') return parsed.detail;
    } catch {
      // Not JSON — fall through to the generic message.
    }
  } else if (data && typeof data === 'object') {
    const record = data as Record<string, unknown>;
    if (typeof record.error === 'string') return record.error;
    if (typeof record.detail === 'string') return record.detail;
  }

  if (response?.status === 403) {
    return 'No cuenta con permisos para realizar esta acción.';
  }

  return fallback;
}

/** Filters accepted by GET /api/reports/export/ (mirrors ReporteFinancieroViewSet). */
export interface ReporteExportFilters {
  empresa?: number | string;
  sector?: number | string;
  gestion?: number | string;
  trimestre?: number | string;
  estado_procesamiento?: string;
}

const EXPORT_EXTENSION: Record<ExportFormat, string> = {
  csv: 'csv',
  excel: 'xlsx',
  pdf: 'pdf',
};

/** Drop empty values so the backend never receives `empresa=`. */
function cleanExportFilters(filters: ReporteExportFilters): Record<string, string> {
  const params: Record<string, string> = {};
  (Object.keys(filters) as Array<keyof ReporteExportFilters>).forEach((key) => {
    const value = filters[key];
    if (value === undefined || value === null || value === '') return;
    params[key] = String(value);
  });
  return params;
}

/**
 * Download the financial reports export honouring the on-screen filters.
 * Resolves with the filename that was saved.
 */
export const exportReportes = (
  filters: ReporteExportFilters,
  formato: ExportFormat,
): Promise<string> =>
  apiClient
    .get<Blob>('/reports/export/', {
      params: { ...cleanExportFilters(filters), formato },
      responseType: 'blob',
    })
    .then((r) =>
      saveBlobResponse(
        r,
        `reportes_financieros_${downloadTimestamp()}.${EXPORT_EXTENSION[formato]}`,
      ),
    );

/** Download the aggregated dashboard summary. Resolves with the saved filename. */
export const exportDashboard = (formato: ExportFormat): Promise<string> =>
  apiClient
    .get<Blob>('/reports/export/dashboard/', {
      params: { formato },
      responseType: 'blob',
    })
    .then((r) =>
      saveBlobResponse(
        r,
        `resumen_dashboard_${downloadTimestamp()}.${EXPORT_EXTENSION[formato]}`,
      ),
    );

// ──────────────────────────────────────────────────────────────
// RESPALDOS DE BASE DE DATOS (solo rol Administrador)
// ──────────────────────────────────────────────────────────────

export type TipoRespaldo = 'completo' | 'parcial';

export type ModuloRespaldo =
  | 'usuarios_roles'
  | 'empresas_sectores'
  | 'reportes'
  | 'indicadores'
  | 'bitacora';

export interface BackupFile {
  nombre: string;
  tamano_bytes: number;
  created_at: string;
  /** Fecha de generación (de los metadatos; si faltan, la del archivo). */
  fecha: string;
  /** Usuario que lo generó; vacío en respaldos anteriores a los metadatos. */
  usuario: string;
  tipo: TipoRespaldo;
  modulos: ModuloRespaldo[];
  /** Modelos incluidos (app_label.modelo). */
  tablas: string[];
  /** Por ejemplo, el respaldo de seguridad previo a una restauración. */
  motivo: string;
  /** Total de registros; null en respaldos anteriores al conteo. */
  registros?: number | null;
}

export interface DetalleRespaldo {
  nombre: string;
  fecha: string | null;
  usuario: string;
  tipo: TipoRespaldo;
  modulos: ModuloRespaldo[];
  motivo: string;
  tamano_bytes: number;
  registros: number;
  por_modulo: {
    modulo: ModuloRespaldo | 'otros';
    registros: number;
    tablas: { tabla: string; registros: number }[];
  }[];
}

export const getDetalleRespaldo = (nombre: string) =>
  apiClient.get<DetalleRespaldo>(`/backups/${encodeURIComponent(nombre)}/`).then((r) => r.data);

export interface ComponenteSalud {
  clave: 'liquidez' | 'endeudamiento' | 'crecimiento' | 'solvencia';
  nombre: string;
  peso: number;
  cero: number;
  pleno: number;
  unidad: 'veces' | 'porcentaje';
  formula: string;
}

export interface MetodologiaSalud {
  componentes: ComponenteSalud[];
  clasificacion: { minimo: number; etiqueta: string }[];
  umbral_fortaleza: number;
  umbral_vigilar: number;
}

export interface HallazgoEmpresa {
  id_reporte: number | null;
  gestion: number;
  trimestre: number | null;
  tipo: string;
  severidad: 'ERROR' | 'REVISION';
  valor: number | string | null;
  detalle: string;
}

/** Hallazgos de la validación contable de toda la serie de una empresa. */
export const getHallazgosEmpresa = (id: number) =>
  apiClient.get<HallazgoEmpresa[]>(`/empresas/${id}/hallazgos/`).then((r) => r.data);

/** Pesos y umbrales del puntaje de salud financiera, definidos en el backend. */
export const getMetodologiaSalud = () =>
  apiClient.get<MetodologiaSalud>('/salud-financiera/metodologia/').then((r) => r.data);

export interface BackupCreateResponse {
  mensaje: string;
  nombre: string;
  tamano_bytes: number;
  id_ejecucion: number;
  tipo: TipoRespaldo;
  modulos: ModuloRespaldo[];
  tablas: string[];
}

export interface BackupRestoreResponse {
  mensaje: string;
  nombre: string;
  respaldo_seguridad: string;
  restaurados: number;
  /** Filas de la bitácora omitidas: la bitácora nunca se restaura. */
  excluidos_bitacora: number;
}

export const listBackups = () =>
  apiClient.get<BackupFile[]>('/backups/').then((r) => r.data);

export const createBackup = (tipo: TipoRespaldo = 'completo', modulos: ModuloRespaldo[] = []) =>
  apiClient
    .post<BackupCreateResponse>('/backups/', { tipo, modulos: tipo === 'parcial' ? modulos : [] })
    .then((r) => r.data);

/** Restaura un respaldo. `confirmacion` debe ser exactamente el nombre del archivo. */
export const restoreBackup = (nombre: string, confirmacion: string) =>
  apiClient
    .post<BackupRestoreResponse>(`/backups/${encodeURIComponent(nombre)}/restaurar/`, { confirmacion })
    .then((r) => r.data);

/** Download one backup file. Resolves with the filename that was saved. */
export const downloadBackup = (nombre: string): Promise<string> =>
  apiClient
    .get<Blob>(`/backups/${encodeURIComponent(nombre)}/download/`, {
      responseType: 'blob',
    })
    .then((r) => saveBlobResponse(r, nombre));

// ──────────────────────────────────────────────────────────────
// BITÁCORA DE AUDITORÍA (solo lectura; Administrador y Auditor)
// ──────────────────────────────────────────────────────────────

/** Quita los filtros vacíos para no enviar `?tabla=&accion=`. */
const sinVacios = (params: Record<string, string | number | undefined>) =>
  Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== ''));

export const getBitacora = (
  filtros: FiltrosBitacora & { ordering?: string; page?: number; page_size?: number },
) =>
  apiClient
    .get<PaginatedResponse<EntradaBitacora>>('/auditoria/', { params: sinVacios({ ...filtros }) })
    .then((r) => r.data);

export const getEntradaBitacora = (id: number) =>
  apiClient.get<DetalleBitacora>(`/auditoria/${id}/`).then((r) => r.data);

export const getOpcionesBitacora = () =>
  apiClient.get<OpcionesBitacora>('/auditoria/opciones/').then((r) => r.data);

/** Descarga la bitácora filtrada (PDF, Excel o CSV). Resuelve con el nombre guardado. */
export const exportBitacora = (
  filtros: FiltrosBitacora & { ordering?: string },
  formato: ExportFormat,
): Promise<string> =>
  apiClient
    .get<Blob>('/auditoria/exportar/', {
      params: { ...sinVacios({ ...filtros }), formato },
      responseType: 'blob',
    })
    .then((r) => saveBlobResponse(r, `bitacora_auditoria_${downloadTimestamp()}.${EXPORT_EXTENSION[formato]}`));

// ============================================================
// REVISIÓN HUMANA DE REPORTES
// ============================================================

export const getColaRevision = () =>
  apiClient.get<ReportePendiente[]>('/reportes/pendientes_revision/').then((r) => r.data);

export const getDetalleRevision = (idReporte: number) =>
  apiClient.get<DetalleRevision>(`/reportes/${idReporte}/revision/`).then((r) => r.data);

/** PDF original del reporte como blob (la ruta exige el token JWT). */
export const getPdfReporte = (idReporte: number) =>
  apiClient.get<Blob>(`/reportes/${idReporte}/pdf/`, { responseType: 'blob' }).then((r) => r.data);

export const aceptarRevision = (idReporte: number, comentario: string) =>
  apiClient.post<DetalleRevision>(`/reportes/${idReporte}/revision/aceptar/`, { comentario }).then((r) => r.data);

export const corregirRevision = (
  idReporte: number,
  datos: {
    totales: Partial<Record<CampoTotal, number>>;
    cuentas: Array<{ id_cuenta: number; valor: number }>;
    comentario: string;
  },
) => apiClient.post<DetalleRevision>(`/reportes/${idReporte}/revision/corregir/`, datos).then((r) => r.data);

export const aplicarSugerenciaRevision = (idReporte: number, indice: number, comentario: string) =>
  apiClient
    .post<DetalleRevision>(`/reportes/${idReporte}/revision/aplicar_sugerencia/`, { indice, comentario })
    .then((r) => r.data);

export const rechazarRevision = (idReporte: number, motivo: string) =>
  apiClient.post<DetalleRevision>(`/reportes/${idReporte}/revision/rechazar/`, { motivo }).then((r) => r.data);

/** Decisión de la verificación por cuenta o total; no aprueba el periodo. */
export const decidirVerificacion = (idReporte: number, datos: DatosDecision) =>
  apiClient.post<DetalleRevision>(`/reportes/${idReporte}/revision/decision/`, datos).then((r) => r.data);

/** "Aprobar periodo": 400 si la ecuación no cuadra o quedan cuentas sin resolver. */
export const aprobarPeriodo = (idReporte: number, comentario = '') =>
  apiClient.post<DetalleRevision>(`/reportes/${idReporte}/revision/aprobar/`, { comentario }).then((r) => r.data);

export const getConteoRevision = () =>
  apiClient.get<{ en_revision: number }>('/reportes/conteo_revision/').then((r) => r.data);

export const getLineaTiempoReporte = (idReporte: number) =>
  apiClient.get<LineaTiempoReporte>(`/reportes/${idReporte}/linea_tiempo/`).then((r) => r.data);

/** Aviso para que la barra lateral recalcule el badge de Revisión. */
export const EVENTO_REVISION_ACTUALIZADA = 'revision:actualizada';
export const avisarRevisionActualizada = () => window.dispatchEvent(new Event(EVENTO_REVISION_ACTUALIZADA));

// ──────────────────────────────────────────────────────────────
// NOTIFICACIONES — Campana de la cabecera (eventos según el rol)
// ──────────────────────────────────────────────────────────────

export interface Notificacion {
  id: string;
  tipo: 'pipeline' | 'revision' | 'respaldo' | 'acceso_denegado';
  nivel: 'success' | 'error' | 'warning' | 'info';
  titulo: string;
  mensaje: string;
  fecha: string;
  enlace: string | null;
}

export const getNotificaciones = () =>
  apiClient
    .get<{ notificaciones: Notificacion[] }>('/notificaciones/')
    .then((r) => r.data.notificaciones);

// ──────────────────────────────────────────────────────────────
// PIPELINE — KPIs, series, errores por etapa e historial
// ──────────────────────────────────────────────────────────────

export interface EjecucionPipeline {
  id: number;
  fecha: string;
  fecha_fin: string | null;
  duracion_segundos: number | null;
  usuario: string;
  empresa: string | null;
  empresa_nombre: string | null;
  id_empresa: number | null;
  periodo: string | null;
  id_reporte: number | null;
  resultado: 'pendiente' | 'en_proceso' | 'exitoso' | 'fallido';
  estado_reporte: string | null;
  diagnostico_error: DiagnosticoError | null;
  mensaje_error: string | null;
}

export interface ResumenPipeline {
  kpis: {
    procesados: number;
    en_error: number;
    no_publicado_bbv: number;
    en_revision: number;
    tasa_exito: number | null;
    ejecuciones_totales: number;
    ultima_ejecucion: EjecucionPipeline | null;
  };
  por_gestion: { gestion: number; exitosas: number; en_revision: number; fallidas: number; no_publicado: number }[];
  errores_por_etapa: { etapa: string; cantidad: number }[];
  historial: EjecucionPipeline[];
}

export const getResumenPipeline = () =>
  apiClient.get<ResumenPipeline>('/pipeline/resumen/').then((r) => r.data);

// ──────────────────────────────────────────────────────────────
// PANELES — Gráficas del panel principal según el rol
// ──────────────────────────────────────────────────────────────

export const getPanelesDashboard = () =>
  apiClient.get<PanelesDashboard>('/dashboard/paneles/').then((r) => r.data);

// ── Perfiles de inversión (/api/perfiles-inversion/) ──
export interface PerfilInversion {
  id_empresa: number;
  nombre: string;
  codigo_bbv: string;
  sector: number | null;
  sector_nombre: string;
  financiera: boolean;
  periodo: string;
  indicadores: {
    liquidez: number | null;
    endeudamiento: number | null;
    solvencia: number | null;
    crecimiento: number | null;
    patrimonio: number | null;
    activo: number | null;
  };
  puntaje_base: number;
  percentil_sector: number | null;
  pares_sector: number;
  puntaje: number;
  categoria: string;
  comparacion: string;
  justificacion: string;
}

export interface RespuestaPerfiles {
  aviso: string;
  categorias: string[];
  perfiles: PerfilInversion[];
}

export const getPerfilesInversion = () =>
  apiClient.get<RespuestaPerfiles>('/perfiles-inversion/').then((r) => r.data);

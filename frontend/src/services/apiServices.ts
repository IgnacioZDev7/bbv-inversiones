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
  BiometricVerifyResponse,
  DocumentValidationResponse,
  LivenessCheckResponse,
  PoseVerificationResponse,
  SimulationParams,
  SimulationResult,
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

// Detalle de un usuario: CI, celular y fecha de nacimiento solo llegan al
// Administrador o al propio usuario (el listado nunca los incluye).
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

export const deleteReporte = (id: number) =>
  apiClient.delete(`/reportes/${id}/`).then((r) => r.data);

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

// Exige la contraseña actual; el backend aplica los validadores de contraseña.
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
// BIOMETRICS — Verificación facial y liveness
// ──────────────────────────────────────────────────────────────

export const verifyBiometricIdentity = (carnetImage: File, selfieImage: File) => {
  const formData = new FormData();
  formData.append('carnet_image', carnetImage);
  formData.append('selfie_image', selfieImage);
  return apiClient
    .post<BiometricVerifyResponse>('/biometrics/verify/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then((r) => r.data);
};

export const validateDocument = (carnetImage: File) => {
  const formData = new FormData();
  formData.append('carnet_image', carnetImage);
  return apiClient
    .post<DocumentValidationResponse>('/biometrics/validate-document/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then((r) => r.data);
};

export const verifyPoses = (frontImage: File, leftImage: File, rightImage: File) => {
  const formData = new FormData();
  formData.append('image_front', frontImage);
  formData.append('image_left', leftImage);
  formData.append('image_right', rightImage);
  return apiClient
    .post<PoseVerificationResponse>('/biometrics/verify-poses/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then((r) => r.data);
};

export const checkLiveness = (selfieImage: File) => {
  const formData = new FormData();
  formData.append('selfie_image', selfieImage);
  return apiClient
    .post<LivenessCheckResponse>('/biometrics/liveness/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    .then((r) => r.data);
};

// ──────────────────────────────────────────────────────────────
// DASHBOARD — Datos agregados para dashboards del frontend
// ──────────────────────────────────────────────────────────────

export interface DashboardData {
  total_empresas: number;
  total_sectores: number;
  total_reportes: number;
  total_usuarios: number;
  empresas_procesadas: number;
  reportes_procesados: number;
  reportes_con_error: number;
  reportes_pendientes: number;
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
// SIMULADOR FINANCIERO
// ──────────────────────────────────────────────────────────────

export const simulateInvestment = (params: SimulationParams) =>
  apiClient
    .post<SimulationResult>('/simulator/execute/', params)
    .then((r) => r.data);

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
// EXPORTACIONES CSV / EXCEL
// Los archivos se guardan con `saveBlobResponse` (utils/fileDownload).
// ──────────────────────────────────────────────────────────────

export type ExportFormat = 'csv' | 'excel';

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
  gestion?: number | string;
  trimestre?: number | string;
  estado_procesamiento?: string;
}

const EXPORT_EXTENSION: Record<ExportFormat, string> = {
  csv: 'csv',
  excel: 'xlsx',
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

export interface BackupFile {
  nombre: string;
  tamano_bytes: number;
  created_at: string;
}

export interface BackupCreateResponse {
  mensaje: string;
  nombre: string;
  tamano_bytes: number;
  id_ejecucion: number;
}

export const listBackups = () =>
  apiClient.get<BackupFile[]>('/backups/').then((r) => r.data);

export const createBackup = () =>
  apiClient.post<BackupCreateResponse>('/backups/', {}).then((r) => r.data);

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

export const getBitacora = (filtros: FiltrosBitacora & { page?: number; page_size?: number }) =>
  apiClient
    .get<PaginatedResponse<EntradaBitacora>>('/auditoria/', { params: sinVacios({ ...filtros }) })
    .then((r) => r.data);

export const getEntradaBitacora = (id: number) =>
  apiClient.get<DetalleBitacora>(`/auditoria/${id}/`).then((r) => r.data);

export const getOpcionesBitacora = () =>
  apiClient.get<OpcionesBitacora>('/auditoria/opciones/').then((r) => r.data);

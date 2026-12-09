/**
 * Rutas de inicio por rol y títulos de pestaña del sistema.
 *
 * Todas las pestañas usan el formato "<página> | GEDECON S.R.L.".
 */
export const MARCA = 'GEDECON S.R.L.';

export const RUTA_INICIO_POR_ROL: Record<string, string> = {
  Administrador: '/admin',
  Analista: '/analyst',
  Auditor: '/auditor',
  Inversionista: '/investor',
};

export const rutaInicio = (rol: string | undefined) =>
  (rol && RUTA_INICIO_POR_ROL[rol]) || '/investor';

// Del más específico al más general: gana el primer prefijo que coincide.
const TITULOS: Array<[RegExp, string]> = [
  [/^\/inicio/, 'Inicio'],
  [/^\/signin/, 'Iniciar sesión'],
  [/^\/unauthorized/, 'Acceso no autorizado'],
  [/^\/perfil|^\/complete-profile/, 'Mi perfil'],
  [/^\/chat/, 'Asistente GEDECON'],
  [/^\/company\/\d+\/proyeccion/, 'Proyección de la empresa'],
  [/^\/company\//, 'Ficha de empresa'],
  [/^\/proyeccion/, 'Proyección financiera'],
  [/^\/reportes\/revision/, 'Revisión de reportes'],
  [/^\/reportes/, 'Reportes financieros'],
  [/^\/pipeline/, 'Pipeline de datos'],
  [/^\/admin\/users/, 'Usuarios'],
  [/^\/admin\/companies/, 'Empresas'],
  [/^\/admin\/sectors/, 'Sectores'],
  [/^\/admin\/audit/, 'Auditoría de procesos'],
  [/^\/admin\/backups/, 'Respaldos'],
  [/^\/admin/, 'Panel del administrador'],
  [/^\/analyst\/companies/, 'Empresas'],
  [/^\/analyst\/indicators/, 'Indicadores'],
  [/^\/analyst/, 'Panel del analista'],
  [/^\/auditor\/history/, 'Historial de procesos'],
  [/^\/auditor\/reports/, 'Reportes generados'],
  [/^\/auditor\/logs/, 'Bitácora de auditoría'],
  [/^\/auditor/, 'Panel del auditor'],
  [/^\/investor\/companies/, 'Empresas'],
  [/^\/investor\/indicators/, 'Indicadores'],
  [/^\/investor\/recommendations/, 'Recomendaciones'],
  [/^\/investor/, 'Panel del inversionista'],
];

export function tituloDeRuta(ruta: string): string {
  const coincidencia = TITULOS.find(([patron]) => patron.test(ruta));
  return coincidencia ? `${coincidencia[1]} | ${MARCA}` : MARCA;
}

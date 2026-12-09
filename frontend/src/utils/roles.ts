/**
 * Rol principal de un usuario a partir de sus grupos de Django.
 *
 * Un usuario puede tener varios grupos (por ejemplo, la señal del backend le
 * asigna Inversionista al crearlo). El orden de group_names no está
 * garantizado, así que no se toma el primero: se elige por prioridad.
 */
export const ROLES_POR_PRIORIDAD = [
  'Administrador',
  'Analista',
  'Auditor',
  'Inversionista',
] as const;

export type RolSistema = (typeof ROLES_POR_PRIORIDAD)[number];

export function rolPrincipal(grupos: string[] | undefined | null): RolSistema | undefined {
  return ROLES_POR_PRIORIDAD.find((rol) => grupos?.includes(rol));
}

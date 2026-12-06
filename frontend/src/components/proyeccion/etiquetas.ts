import type { ModeloValidacion, VariableProyeccion } from '../../types/proyeccion';

/**
 * Nombres de las tres series de la proyección, iguales para las tres
 * variables: la banda mide incertidumbre, no si el escenario es favorable
 * (en el pasivo, un valor mayor no es necesariamente mejor ni peor).
 */
export const ETIQUETAS_BANDA = {
  inferior: 'Escenario bajo',
  central: 'Escenario central',
  superior: 'Escenario alto',
} as const;

export const HORIZONTE_MAXIMO = 4;

export const VARIABLES: { valor: VariableProyeccion; etiqueta: string }[] = [
  { valor: 'activo', etiqueta: 'Activo' },
  { valor: 'pasivo', etiqueta: 'Pasivo' },
  { valor: 'patrimonio', etiqueta: 'Patrimonio' },
];

export const ETIQUETA_VARIABLE: Record<VariableProyeccion, string> = {
  activo: 'Activo',
  pasivo: 'Pasivo',
  patrimonio: 'Patrimonio',
};

export const ETIQUETA_MODELO: Record<ModeloValidacion, string> = {
  red: 'Red neuronal',
  naive: 'Naive (último valor)',
  naive_estacional: 'Naive estacional',
};

/** Colores de los gráficos (validados para daltonismo en claro y oscuro). */
export const COLORES = {
  claro: { real: '#2563eb', proyeccion: '#ea580c' },
  oscuro: { real: '#3b82f6', proyeccion: '#ea580c' },
} as const;

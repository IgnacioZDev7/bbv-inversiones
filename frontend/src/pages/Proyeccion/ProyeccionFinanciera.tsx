/**
 * Validación del modelo de proyección (solo Administrador): MAE de la red
 * neuronal frente al pronóstico ingenuo, cobertura de las bandas y versiones.
 * La proyección de una empresa se hace desde su ficha, no aquí.
 */
import { useState } from 'react';
import { useConsulta } from '../../hooks/useConsulta';
import { getValidacionProyeccion } from '../../services/apiServices';
import type { VariableProyeccion } from '../../types/proyeccion';
import PanelValidacion from '../../components/proyeccion/PanelValidacion';
import VersionesModelo from '../../components/proyeccion/VersionesModelo';
import { ETIQUETA_VARIABLE } from '../../components/proyeccion/etiquetas';

const VARIABLES: VariableProyeccion[] = ['activo', 'pasivo', 'patrimonio'];

export default function ProyeccionFinanciera() {
  const [variable, setVariable] = useState<VariableProyeccion>('activo');
  const validacion = useConsulta(getValidacionProyeccion, []);

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Validación del modelo</h1>
        <p className="mt-1 max-w-3xl text-sm text-gray-600 dark:text-gray-400">
          Error de la red neuronal frente al pronóstico ingenuo en los trimestres de 2026 que no vio al entrenar,
          cobertura de las bandas y versiones del modelo. La proyección de cada empresa está en su ficha.
        </p>
      </div>

      <div role="radiogroup" aria-label="Variable" className="inline-flex rounded-xl border border-gray-200 p-0.5 dark:border-gray-700">
        {VARIABLES.map((v) => (
          <button
            key={v}
            type="button"
            role="radio"
            aria-checked={variable === v}
            onClick={() => setVariable(v)}
            className={`rounded-lg px-4 py-1.5 text-sm font-semibold transition ${
              variable === v
                ? 'bg-brand-600 text-white dark:bg-brand-500'
                : 'text-gray-700 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-white/5'
            }`}
          >
            {ETIQUETA_VARIABLE[v]}
          </button>
        ))}
      </div>

      <PanelValidacion agregado={validacion} variable={variable} />

      <VersionesModelo />
    </div>
  );
}

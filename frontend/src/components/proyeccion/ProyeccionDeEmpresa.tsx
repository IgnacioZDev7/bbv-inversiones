// Proyección financiera dentro de la ficha de una empresa. No consulta nada
// hasta que el usuario pulsa "Realizar proyección": la consulta queda
// registrada en la bitácora por el backend (registrar_consulta).
import { useEffect, useRef, useState } from 'react';
import { useConsulta } from '../../hooks/useConsulta';
import {
  getProyeccionEmpresa,
  getValidacionProyeccion,
  getValidacionProyeccionEmpresa,
} from '../../services/apiServices';
import type { VariableProyeccion } from '../../types/proyeccion';
import PanelValidacion from './PanelValidacion';
import SeccionProyeccion from './SeccionProyeccion';
import { VARIABLES } from './etiquetas';
import { Cargando, MensajeInfo } from './ui';

interface ProyeccionDeEmpresaProps {
  codigo: string;
  /** Si es verdadero, la proyección se genera al montar y la sección se muestra en pantalla. */
  iniciar?: boolean;
}

export default function ProyeccionDeEmpresa({ codigo, iniciar = false }: ProyeccionDeEmpresaProps) {
  const [solicitada, setSolicitada] = useState(iniciar);
  const seccion = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!iniciar) return;
    setSolicitada(true);
    seccion.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [iniciar]);

  const [variable, setVariable] = useState<VariableProyeccion>('activo');

  const proyeccion = useConsulta(solicitada ? () => getProyeccionEmpresa(codigo) : null, [solicitada, codigo]);
  const agregado = useConsulta(solicitada ? getValidacionProyeccion : null, [solicitada]);
  const detalle = useConsulta(
    solicitada ? () => getValidacionProyeccionEmpresa(codigo) : null,
    [solicitada, codigo],
  );

  return (
    <section ref={seccion} id="proyeccion" aria-labelledby="titulo-proyeccion" className="space-y-4 scroll-mt-24">
      <div className="flex flex-col gap-3 rounded-2xl border border-gray-200 bg-white p-5 shadow-sm dark:border-gray-800 dark:bg-white/[0.03] sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 id="titulo-proyeccion" className="text-lg font-bold text-gray-900 dark:text-white">
            Proyección financiera
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-gray-600 dark:text-gray-400">
            Activo, pasivo y patrimonio a 4 trimestres con la red neuronal vigente, bandas orientativas y comparación
            con el pronóstico ingenuo (último valor).
          </p>
        </div>
        {solicitada ? (
          <div role="radiogroup" aria-label="Variable proyectada" className="inline-flex rounded-xl border border-gray-200 p-1 dark:border-gray-700">
            {VARIABLES.map((v) => (
              <button
                key={v.valor}
                type="button"
                role="radio"
                aria-checked={variable === v.valor}
                onClick={() => setVariable(v.valor)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  variable === v.valor
                    ? 'bg-brand-600 text-white'
                    : 'text-gray-700 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-white/5'
                }`}
              >
                {v.etiqueta}
              </button>
            ))}
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setSolicitada(true)}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-300"
          >
            Realizar proyección
          </button>
        )}
      </div>

      {solicitada && (
        <>
          {proyeccion.cargando && <Cargando texto="Generando proyección…" />}
          {proyeccion.error && (
            <MensajeInfo tono={proyeccion.estadoHttp === 404 ? 'neutro' : 'error'}>{proyeccion.error}</MensajeInfo>
          )}
          {proyeccion.datos && <SeccionProyeccion datos={proyeccion.datos} variable={variable} />}
          {proyeccion.datos && (
            <PanelValidacion agregado={agregado} detalle={detalle} hayEmpresa variable={variable} />
          )}
        </>
      )}
    </section>
  );
}

import { useCallback, useMemo, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useAuth } from '../../../context/AuthContext';
import { useUIFeedback } from '../../../context/UIFeedbackContext';
import { useEjecucionPipeline } from '../../../hooks/useEjecucionPipeline';
import { avisarRevisionActualizada, type EjecucionEnSegundoPlano } from '../../../services/apiServices';
import type { Empresa } from '../../../types/api';
import type { DetalleRevision } from '../../../types/revision';
import BarraPasos, { type PasoAsistente } from './BarraPasos';
import PasoSeleccion from './PasoSeleccion';
import PasoExtraccion, { esAmbar } from './PasoExtraccion';
import PasoVerificacion, { type ResultadoVerificacion } from './PasoVerificacion';
import PasoResultado from './PasoResultado';

const icono = (d: string) => (
  <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5">
    <path d={d} stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

const PASOS: PasoAsistente[] = [
  { titulo: 'Selección', icono: icono('M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3') },
  { titulo: 'Descarga y extracción', icono: icono('M12 3v12m0 0l-4-4m4 4l4-4M5 21h14') },
  { titulo: 'Verificación', icono: icono('M9 11l3 3 8-8M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9') },
  { titulo: 'Resultado', icono: icono('M12 2l3 7h7l-5.5 4.5 2 7.5L12 17l-6.5 4 2-7.5L2 9h7z') },
];

const SELECCION = 0;
const EXTRACCION = 1;
const VERIFICACION = 2;
const RESULTADO = 3;

/** Cuentas y totales que cambiaron de valor en la verificación de un reporte. */
const contarEditadas = (detalle: DetalleRevision) =>
  detalle.cuentas.filter((c) => ['EDITADA', 'SIGNO_APLICADO', 'AGREGADA'].includes(c.estado_verificacion)).length +
  Object.values(detalle.totales_verificacion).filter((t) => ['EDITADA', 'SIGNO_APLICADO'].includes(t.estado_verificacion)).length;

/**
 * Asistente de carga del pipeline en 4 pasos: Selección → Descarga y
 * extracción → Verificación → Resultado. El avance viene del backend por
 * polling (useEjecucionPipeline, 1,2 s); nada se simula.
 */
export default function AsistenteCarga({ empresas, cargandoEmpresas, alTerminar }: { empresas: Empresa[]; cargandoEmpresas: boolean; alTerminar?: () => void }) {
  const { user } = useAuth();
  const { notify } = useUIFeedback();
  const reducir = useReducedMotion();
  const [paso, setPaso] = useState(SELECCION);
  const [empresa, setEmpresa] = useState<Empresa | null>(null);
  const [aprobarAutomatico, setAprobarAutomatico] = useState(true);
  const [indiceVerificacion, setIndiceVerificacion] = useState(0);
  const [resultados, setResultados] = useState<Record<number, ResultadoVerificacion>>({});
  const [editadas, setEditadas] = useState<Record<number, number>>({});

  const alTerminarEjecucion = useCallback(
    (final: EjecucionEnSegundoPlano) => {
      const ambar = final.periodos.filter(esAmbar).length;
      avisarRevisionActualizada();
      alTerminar?.();
      if (final.estado === 'CANCELADO') notify('Ejecución cancelada.', 'info');
      else if (ambar > 0) notify(`Ejecución terminada: ${ambar} periodo${ambar !== 1 ? 's' : ''} requiere${ambar !== 1 ? 'n' : ''} verificación.`, 'warning');
      else notify('Ejecución terminada.', 'success');
    },
    [alTerminar, notify],
  );
  const { ejecucion, error, iniciando, enCurso, iniciar, cancelar, reiniciar } = useEjecucionPipeline(alTerminarEjecucion);

  const ambar = useMemo(() => (ejecucion?.periodos ?? []).filter((p) => esAmbar(p) && p.id_reporte), [ejecucion]);

  const resumen = useMemo(() => {
    const periodos = ejecucion?.periodos ?? [];
    const valores = Object.values(resultados);
    return {
      procesados: periodos.filter((p) => !['pendiente', 'en_curso', 'cancelado'].includes(p.estado)).length,
      aprobadosPorRegla: periodos.filter((p) => p.aprobado_por_regla).length,
      verificadosAMano: valores.filter((r) => r === 'APROBADO').length,
      rechazados: valores.filter((r) => r === 'RECHAZADO').length,
      conError: periodos.filter((p) => p.estado === 'error').length,
      cancelados: periodos.filter((p) => p.estado === 'cancelado').length,
      pendientes: ambar.filter((p) => !resultados[p.id_reporte as number]).length,
      cuentasEditadas: Object.values(editadas).reduce((s, n) => s + n, 0),
    };
  }, [ejecucion, resultados, editadas, ambar]);

  const empezar = async (periodos: { gestion: number; trimestre: number }[]) => {
    if (!empresa) return;
    const creada = await iniciar(empresa.id_empresa, periodos, aprobarAutomatico);
    if (creada) {
      setResultados({});
      setEditadas({});
      setIndiceVerificacion(0);
      setPaso(EXTRACCION);
      if (creada.omitidos?.length) notify(`${creada.omitidos.length} periodo(s) omitidos: ya procesados o no publicados.`, 'info');
    }
  };

  const procesarOtro = () => {
    reiniciar();
    setPaso(SELECCION);
  };

  const enlaceAuditoria =
    user?.role === 'Administrador'
      ? { ruta: `/admin/audit?empresa=${empresa?.id_empresa ?? ''}`, texto: 'Ver en auditoría' }
      : { ruta: '/reportes', texto: 'Ver en reportes' };

  const alCambiarDetalle = useCallback((detalle: DetalleRevision) => {
    setEditadas((previo) => ({ ...previo, [detalle.id_reporte]: contarEditadas(detalle) }));
  }, []);

  let contenido;
  if (paso === SELECCION || !ejecucion) {
    contenido = (
      <PasoSeleccion
        empresas={empresas}
        cargandoEmpresas={cargandoEmpresas}
        empresa={empresa}
        alElegirEmpresa={setEmpresa}
        aprobarAutomatico={aprobarAutomatico}
        alCambiarAprobacion={setAprobarAutomatico}
        iniciando={iniciando}
        error={error}
        alIniciar={empezar}
      />
    );
  } else if (paso === EXTRACCION) {
    contenido = (
      <PasoExtraccion
        ejecucion={ejecucion}
        enCurso={enCurso}
        error={error}
        alCancelar={cancelar}
        alVerificar={() => setPaso(VERIFICACION)}
        alVerResultado={() => setPaso(RESULTADO)}
      />
    );
  } else if (paso === VERIFICACION) {
    contenido = (
      <PasoVerificacion
        periodos={ambar}
        indice={Math.min(indiceVerificacion, Math.max(ambar.length - 1, 0))}
        alCambiarIndice={setIndiceVerificacion}
        resultados={resultados}
        alResolver={(id, resultado) => setResultados((previo) => ({ ...previo, [id]: resultado }))}
        alCambiarDetalle={alCambiarDetalle}
        alTerminar={() => setPaso(RESULTADO)}
      />
    );
  } else {
    contenido = (
      <PasoResultado resumen={resumen} idEmpresa={ejecucion.empresa} enlaceAuditoria={enlaceAuditoria} alProcesarOtro={procesarOtro} />
    );
  }

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-gray-200 bg-white p-4 sm:p-5 dark:border-gray-800 dark:bg-white/[0.03]">
        <BarraPasos pasos={PASOS} actual={paso === RESULTADO ? PASOS.length : paso} />
      </div>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={paso}
          initial={reducir ? { opacity: 0 } : { opacity: 0, x: 24 }}
          animate={{ opacity: 1, x: 0 }}
          exit={reducir ? { opacity: 0 } : { opacity: 0, x: -24 }}
          transition={{ duration: reducir ? 0.01 : 0.22, ease: 'easeOut' }}
        >
          <section aria-label={PASOS[paso].titulo}>{contenido}</section>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

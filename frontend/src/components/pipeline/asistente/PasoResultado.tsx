import { Link } from 'react-router';

export interface ResumenCarga {
  procesados: number;
  aprobadosPorRegla: number;
  verificadosAMano: number;
  rechazados: number;
  conError: number;
  cancelados: number;
  pendientes: number;
  cuentasEditadas: number;
}

export interface PasoResultadoProps {
  resumen: ResumenCarga;
  idEmpresa: number;
  enlaceAuditoria: { ruta: string; texto: string };
  alProcesarOtro: () => void;
}

/** Paso 4: check grande animado, resumen de la carga y acciones finales. */
export default function PasoResultado({ resumen, idEmpresa, enlaceAuditoria, alProcesarOtro }: PasoResultadoProps) {
  const aprobados = resumen.aprobadosPorRegla + resumen.verificadosAMano;
  const exito = aprobados > 0 && resumen.pendientes === 0;
  const filas: [string, number][] = [
    ['Periodos procesados', resumen.procesados],
    ['Aprobados automáticamente', resumen.aprobadosPorRegla],
    ['Verificados a mano', resumen.verificadosAMano],
    ['Rechazados', resumen.rechazados],
    ['Con error', resumen.conError],
    ['Cuentas editadas', resumen.cuentasEditadas],
  ];
  if (resumen.cancelados) filas.push(['Cancelados', resumen.cancelados]);
  if (resumen.pendientes) filas.push(['Pendientes en la cola de Revisión', resumen.pendientes]);

  return (
    <div className="mx-auto max-w-2xl space-y-6 py-4 text-center">
      <svg className="mx-auto h-28 w-28" viewBox="0 0 120 120" fill="none" role="img" aria-label={exito ? 'Carga completada' : 'Carga terminada'}>
        <circle cx="60" cy="60" r="48" className={exito ? 'text-emerald-100 dark:text-emerald-500/15' : 'text-amber-100 dark:text-amber-500/15'} fill="currentColor" />
        <circle
          cx="60"
          cy="60"
          r="48"
          stroke="currentColor"
          strokeWidth="5"
          className={`animar-trazo-circulo ${exito ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}`}
          transform="rotate(-90 60 60)"
        />
        <path
          d="M38 62l15 15 30-33"
          stroke="currentColor"
          strokeWidth="7"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={`animar-trazo-largo ${exito ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}`}
        />
      </svg>
      <div>
        <h3 className="text-2xl font-bold text-gray-900 dark:text-white">{exito ? '¡Verificación completada!' : 'Carga terminada'}</h3>
        <p className="mt-1 text-sm text-gray-700 dark:text-gray-300">
          {aprobados > 0
            ? `La ecuación contable cuadra en los ${aprobados} periodo${aprobados !== 1 ? 's' : ''} aprobado${aprobados !== 1 ? 's' : ''} (Activo − (Pasivo + Patrimonio) dentro de ±1).`
            : 'Ningún periodo quedó aprobado en esta carga.'}
          {resumen.pendientes > 0 && ' Los pendientes quedan guardados en la cola de Revisión para retomarlos.'}
        </p>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-left sm:grid-cols-3">
        {filas.map(([titulo, valor]) => (
          <div key={titulo} className="rounded-xl border border-gray-200 bg-white p-3 dark:border-gray-800 dark:bg-white/[0.03]">
            <dt className="text-xs font-semibold text-gray-700 dark:text-gray-300">{titulo}</dt>
            <dd className="text-2xl font-bold tabular-nums text-gray-900 dark:text-white">{valor}</dd>
          </div>
        ))}
      </dl>
      <div className="flex flex-wrap justify-center gap-3">
        <Link to={`/company/${idEmpresa}`} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5">
          Ver ficha de la empresa
        </Link>
        <button type="button" onClick={alProcesarOtro} className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-bold text-white hover:bg-brand-700">
          Procesar otro periodo
        </button>
        <Link to={enlaceAuditoria.ruta} className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-800 hover:bg-gray-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5">
          {enlaceAuditoria.texto}
        </Link>
      </div>
    </div>
  );
}

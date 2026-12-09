import type { SectorMercado } from '../../types/paneles';

const porcentaje = (v: number | null) =>
  v === null ? '—' : `${(v * 100).toLocaleString('es-BO', { maximumFractionDigits: 1 })} %`;
const veces = (v: number | null) =>
  v === null ? '—' : v.toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Resumen por sector con el último reporte de cada empresa (medianas). */
export default function ResumenMercado({ sectores }: { sectores: SectorMercado[] }) {
  return (
    <section className="rounded-2xl border border-gray-200 bg-white dark:border-gray-800 dark:bg-white/[0.03]">
      <div className="border-b border-gray-100 px-5 py-4 dark:border-gray-800">
        <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Resumen por sector</h2>
        <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">
          Medianas del último reporte procesado de cada empresa. Endeudamiento = pasivo / activo; liquidez = activo
          corriente / pasivo corriente.
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-gray-50 text-xs uppercase tracking-wide text-gray-600 dark:bg-white/[0.02] dark:text-gray-400">
            <tr>
              <th scope="col" className="px-5 py-3 font-semibold">Sector</th>
              <th scope="col" className="px-5 py-3 text-right font-semibold">Empresas</th>
              <th scope="col" className="px-5 py-3 text-right font-semibold">Con datos</th>
              <th scope="col" className="px-5 py-3 text-right font-semibold">Endeudamiento</th>
              <th scope="col" className="px-5 py-3 text-right font-semibold">Liquidez</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100 tabular-nums text-gray-800 dark:divide-gray-800 dark:text-gray-200">
            {sectores.length === 0 && (
              <tr>
                <td colSpan={5} className="px-5 py-8 text-center text-gray-600 dark:text-gray-400">Sin sectores registrados.</td>
              </tr>
            )}
            {sectores.map((s) => (
              <tr key={s.sector}>
                <th scope="row" className="px-5 py-3 font-medium text-gray-900 dark:text-white">{s.sector}</th>
                <td className="px-5 py-3 text-right">{s.empresas}</td>
                <td className="px-5 py-3 text-right">{s.con_datos}</td>
                <td className="px-5 py-3 text-right">{porcentaje(s.endeudamiento_mediana)}</td>
                <td className="px-5 py-3 text-right">{veces(s.liquidez_mediana)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

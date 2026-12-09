import { useEffect, useState } from 'react';
import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { getReportesByEmpresa } from '../../services/apiServices';
import type { Empresa, ReporteFinanciero } from '../../types/api';
import { EJE, useColoresGrafico } from '../paneles/comunes';
import { formatoFraccion, formatoNumero } from '../../utils/formatoBolivia';

interface SectorComparisonProps {
  companies: Empresa[];
  selectedCompanyId: number;
}

interface Fila {
  codigo: string;
  nombre: string;
  id: number;
  valor: number;
}

const numero = (r: ReporteFinanciero, clave: string): number | null => {
  const valor = (r.datos_extraidos_json || {})[clave];
  const n = typeof valor === 'number' ? valor : parseFloat(String(valor ?? ''));
  return Number.isFinite(n) ? n : null;
};

/** Último reporte procesado de cada empresa del sector, o null si no tiene. */
async function ultimosReportes(empresas: Empresa[]) {
  const respuestas = await Promise.all(
    empresas.map((e) =>
      getReportesByEmpresa(e.id_empresa, { page_size: 1, estado_procesamiento: 'PROCESADO' }).catch(() => null),
    ),
  );
  return empresas.map((empresa, i) => ({ empresa, reporte: respuestas[i]?.results[0] ?? null }));
}

function Panel({
  titulo,
  unidad,
  filas,
  seleccionada,
  formato,
}: {
  titulo: string;
  unidad: string;
  filas: Fila[];
  seleccionada: number;
  formato: (v: number) => string;
}) {
  const colores = useColoresGrafico();
  const ordenadas = [...filas].sort((a, b) => b.valor - a.valor);
  return (
    <div>
      <h4 className="text-sm font-semibold text-gray-900 dark:text-white">{titulo}</h4>
      <p className="text-xs text-gray-600 dark:text-gray-400">{unidad}</p>
      {ordenadas.length === 0 ? (
        <p className="mt-4 text-sm text-gray-600 dark:text-gray-400">Ninguna empresa del sector tiene este dato.</p>
      ) : (
        <div className="mt-3 text-gray-600 dark:text-gray-400" style={{ height: Math.max(120, ordenadas.length * 34 + 20) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={ordenadas} layout="vertical" margin={{ top: 0, right: 64, bottom: 0, left: 0 }}>
              <XAxis type="number" hide domain={[0, 'dataMax']} />
              <YAxis type="category" dataKey="codigo" width={56} tick={EJE} axisLine={false} tickLine={false} />
              <Tooltip
                cursor={{ fill: 'currentColor', fillOpacity: 0.06 }}
                formatter={(v) => [formato(Number(v)), titulo]}
                labelFormatter={(_, payload) => payload?.[0]?.payload?.nombre ?? ''}
                contentStyle={{ borderRadius: 8, fontSize: 12 }}
              />
              <Bar dataKey="valor" radius={[0, 4, 4, 0]} barSize={18} isAnimationActive={false}>
                {ordenadas.map((f) => (
                  <Cell key={f.id} fill={f.id === seleccionada ? colores.secundaria : colores.principal} />
                ))}
                <LabelList
                  dataKey="valor"
                  position="right"
                  formatter={(v: unknown) => formato(Number(v))}
                  style={{ fontSize: 11, fill: 'currentColor' }}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

/**
 * Comparativa del sector con el último balance procesado de cada empresa.
 * Liquidez (veces) y endeudamiento (%) van en paneles separados porque no
 * comparten escala; las empresas sin el dato se excluyen y se cuentan aparte.
 */
export default function SectorComparison({ companies, selectedCompanyId }: SectorComparisonProps) {
  const [liquidez, setLiquidez] = useState<Fila[]>([]);
  const [endeudamiento, setEndeudamiento] = useState<Fila[]>([]);
  const [sinDatos, setSinDatos] = useState(0);
  const [cargando, setCargando] = useState(true);

  useEffect(() => {
    const actual = companies.find((c) => c.id_empresa === selectedCompanyId);
    if (!actual) return;
    let vigente = true;
    setCargando(true);
    ultimosReportes(companies.filter((c) => c.sector === actual.sector))
      .then((datos) => {
        if (!vigente) return;
        const liq: Fila[] = [];
        const end: Fila[] = [];
        let faltan = 0;
        for (const { empresa, reporte } of datos) {
          const base = { codigo: empresa.codigo_bbv, nombre: empresa.nombre, id: empresa.id_empresa };
          const ac = reporte && numero(reporte, 'total_activo_corriente');
          const pc = reporte && numero(reporte, 'total_pasivo_corriente');
          const activo = reporte && numero(reporte, 'total_activo');
          const pasivo = reporte && numero(reporte, 'total_pasivo');
          const tieneLiq = ac != null && pc != null && pc > 0 && ac > 0;
          const tieneEnd = activo != null && pasivo != null && activo > 0;
          if (tieneLiq) liq.push({ ...base, valor: ac / pc });
          if (tieneEnd) end.push({ ...base, valor: pasivo / activo });
          if (!tieneLiq && !tieneEnd) faltan += 1;
        }
        setLiquidez(liq);
        setEndeudamiento(end);
        setSinDatos(faltan);
      })
      .finally(() => vigente && setCargando(false));
    return () => {
      vigente = false;
    };
  }, [companies, selectedCompanyId]);

  if (cargando) {
    return <div className="h-64 animate-pulse rounded-2xl bg-gray-100 dark:bg-gray-800" />;
  }

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 dark:border-gray-800 dark:bg-white/[0.03]">
      <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Comparativa sectorial</h3>
      <p className="mt-0.5 text-xs text-gray-600 dark:text-gray-400">
        Último balance procesado de cada empresa del sector. La empresa elegida aparece resaltada.
        {sinDatos > 0 && ` ${sinDatos} ${sinDatos === 1 ? 'empresa' : 'empresas'} sin datos.`}
      </p>
      <div className="mt-4 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel
          titulo="Liquidez corriente"
          unidad="Veces (activo corriente / pasivo corriente)"
          filas={liquidez}
          seleccionada={selectedCompanyId}
          formato={(v) => formatoNumero(v, 2)}
        />
        <Panel
          titulo="Endeudamiento"
          unidad="% (pasivo total / activo total)"
          filas={endeudamiento}
          seleccionada={selectedCompanyId}
          formato={(v) => formatoFraccion(v, 2)}
        />
      </div>
    </section>
  );
}

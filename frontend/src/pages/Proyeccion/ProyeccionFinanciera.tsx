// Contenedor de la página "Proyección financiera": maneja la selección y
// las consultas; los componentes de components/proyeccion solo presentan.
import { useCallback, useMemo, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { useConsulta } from '../../hooks/useConsulta';
import {
  getAllEmpresas,
  getAllSectores,
  getProyeccionEmpresa,
  getProyeccionSector,
  getValidacionProyeccion,
  getValidacionProyeccionEmpresa,
} from '../../services/apiServices';
import type { Empresa, SectorEmpresa } from '../../types/api';
import type { VariableProyeccion } from '../../types/proyeccion';
import PanelValidacion from '../../components/proyeccion/PanelValidacion';
import SeccionProyeccion from '../../components/proyeccion/SeccionProyeccion';
import SelectorProyeccion from '../../components/proyeccion/SelectorProyeccion';
import TablaSector from '../../components/proyeccion/TablaSector';
import VersionesModelo from '../../components/proyeccion/VersionesModelo';
import { Cargando, MensajeInfo } from '../../components/proyeccion/ui';

interface Catalogo {
  sectores: SectorEmpresa[];
  empresas: Empresa[];
}

const cargarCatalogo = async (): Promise<Catalogo> => {
  const [sectores, empresas] = await Promise.all([getAllSectores(), getAllEmpresas()]);
  const ordenar = <T,>(lista: T[], clave: (x: T) => string) =>
    [...lista].sort((a, b) => clave(a).localeCompare(clave(b), 'es'));
  return {
    sectores: ordenar(sectores.filter((s) => s.activo), (s) => s.nombre),
    empresas: ordenar(empresas, (e) => e.codigo_bbv),
  };
};

export default function ProyeccionFinanciera() {
  const { user } = useAuth();
  const esAdministrador = user?.role === 'Administrador';

  const [idSector, setIdSector] = useState<number | null>(null);
  const [codigoEmpresa, setCodigoEmpresa] = useState<string | null>(null);
  const [variable, setVariable] = useState<VariableProyeccion>('activo');

  const catalogo = useConsulta<Catalogo>(cargarCatalogo, []);
  const validacion = useConsulta(getValidacionProyeccion, []);
  const validacionEmpresa = useConsulta(
    codigoEmpresa ? () => getValidacionProyeccionEmpresa(codigoEmpresa) : null,
    [codigoEmpresa],
  );
  const proyeccion = useConsulta(codigoEmpresa ? () => getProyeccionEmpresa(codigoEmpresa) : null, [codigoEmpresa]);
  const verSector = idSector !== null && codigoEmpresa === null;
  const sector = useConsulta(
    idSector !== null && codigoEmpresa === null ? () => getProyeccionSector(idSector) : null,
    [verSector, idSector],
  );

  const empresas = useMemo(() => catalogo.datos?.empresas ?? [], [catalogo.datos]);
  const sectores = useMemo(() => catalogo.datos?.sectores ?? [], [catalogo.datos]);

  const cambiarSector = useCallback(
    (nuevo: number | null) => {
      setIdSector(nuevo);
      // Si la empresa elegida no pertenece al sector nuevo, se pasa a la vista del sector.
      const nombreSector = sectores.find((s) => s.id_sector === nuevo)?.nombre;
      const empresa = empresas.find((e) => e.codigo_bbv === codigoEmpresa);
      if (nuevo !== null && empresa && empresa.sector_nombre !== nombreSector) setCodigoEmpresa(null);
    },
    [sectores, empresas, codigoEmpresa],
  );

  const seleccionarEmpresa = useCallback((codigo: string | null) => {
    setCodigoEmpresa(codigo);
    if (codigo) window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  return (
    <div className="space-y-6 p-4 sm:p-6 lg:p-8">
      <div>
        <p className="text-xs font-bold uppercase tracking-wide text-brand-500">Inteligencia artificial</p>
        <h1 className="mt-1 text-2xl font-bold text-gray-900 dark:text-white">Proyección financiera</h1>
        <p className="mt-1 max-w-3xl text-sm text-gray-500 dark:text-gray-400">
          Proyección de activo, pasivo y patrimonio a 4 trimestres con una red neuronal entrenada solo con reportes
          validados, con bandas orientativas y su validación contra los datos reales de 2026.
        </p>
      </div>

      {catalogo.error && <MensajeInfo tono="error">No se pudo cargar la lista de empresas: {catalogo.error}</MensajeInfo>}
      <SelectorProyeccion
        sectores={sectores}
        empresas={empresas}
        idSector={idSector}
        codigoEmpresa={codigoEmpresa}
        variable={variable}
        cargando={catalogo.cargando}
        onCambiarSector={cambiarSector}
        onCambiarEmpresa={seleccionarEmpresa}
        onCambiarVariable={setVariable}
      />

      {codigoEmpresa && (
        <>
          {proyeccion.cargando && <Cargando texto="Cargando proyección…" />}
          {proyeccion.error && (
            <MensajeInfo tono={proyeccion.estadoHttp === 404 ? 'neutro' : 'error'}>{proyeccion.error}</MensajeInfo>
          )}
          {proyeccion.datos && <SeccionProyeccion datos={proyeccion.datos} variable={variable} />}
        </>
      )}

      {verSector && (
        <>
          {sector.cargando && <Cargando texto="Cargando proyección del sector…" />}
          {sector.error && <MensajeInfo tono={sector.estadoHttp === 404 ? 'neutro' : 'error'}>{sector.error}</MensajeInfo>}
          {sector.datos && (
            <TablaSector datos={sector.datos} variable={variable} onSeleccionarEmpresa={seleccionarEmpresa} />
          )}
        </>
      )}

      {!codigoEmpresa && !verSector && (
        <MensajeInfo>
          Seleccione una empresa para ver su proyección, o un sector para comparar la variación proyectada de sus
          empresas.
        </MensajeInfo>
      )}

      <PanelValidacion
        agregado={validacion}
        detalle={validacionEmpresa}
        hayEmpresa={codigoEmpresa !== null}
        variable={variable}
      />

      {esAdministrador && <VersionesModelo />}
    </div>
  );
}

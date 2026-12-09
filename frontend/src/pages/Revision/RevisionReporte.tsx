import { Link, useParams, useSearchParams } from 'react-router';
import VerificacionReporte from '../../components/revision/VerificacionReporte';

/**
 * /reportes/:id/revision: la verificación de un reporte desde la cola de
 * Revisión, Reportes o Auditoría. Con ?modo=lectura ("Ver extracción") se
 * muestra sin acciones.
 */
export default function RevisionReporte() {
  const { id } = useParams();
  const [parametros] = useSearchParams();
  const soloLectura = parametros.get('modo') === 'lectura';

  return (
    <div className="p-4 sm:p-6">
      <VerificacionReporte
        idReporte={Number(id)}
        soloLectura={soloLectura}
        encabezado={
          <div className="flex items-center justify-between">
            <h1 className="text-sm font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-400">
              {soloLectura ? 'Extracción del reporte' : 'Verificación del reporte'}
            </h1>
            <Link to="/reportes/revision" className="text-sm font-semibold text-brand-700 hover:underline dark:text-brand-300">
              ← Volver a la cola de revisión
            </Link>
          </div>
        }
      />
    </div>
  );
}

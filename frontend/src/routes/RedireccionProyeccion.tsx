import { Navigate } from 'react-router';
import { useAuth } from '../context/AuthContext';
import { rutaInicio } from '../utils/navegacion';

// La proyección ahora se realiza desde la ficha de cada empresa. Los enlaces
// guardados a /proyeccion llevan al administrador a la gestión del modelo y
// al resto de los roles a su listado de empresas.
const DESTINO_POR_ROL: Record<string, string> = {
  Administrador: '/admin/proyeccion',
  Analista: '/analyst/companies',
  Inversionista: '/investor/companies',
};

export default function RedireccionProyeccion() {
  const { user } = useAuth();
  const destino = (user?.role && DESTINO_POR_ROL[user.role]) || rutaInicio(user?.role);
  return <Navigate to={destino} replace />;
}

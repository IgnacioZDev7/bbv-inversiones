import { useEffect } from 'react';
import { useLocation } from 'react-router';
import { tituloDeRuta } from '../../utils/navegacion';

/** Pone el título de la pestaña según la ruta: "<página> | GEDECON S.R.L.". */
export default function TituloPestana() {
  const { pathname } = useLocation();
  useEffect(() => {
    document.title = tituloDeRuta(pathname);
  }, [pathname]);
  return null;
}

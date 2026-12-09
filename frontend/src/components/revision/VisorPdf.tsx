import { useEffect, useState } from 'react';
import { getPdfReporte } from '../../services/apiServices';

const NIVELES_ZOOM = [50, 75, 100, 125, 150, 200];

interface VisorPdfProps {
  idReporte: number;
  tienePdf: boolean;
  urlOrigen: string;
}

/** PDF original del reporte con zoom y "Abrir en otra ventana". */
export default function VisorPdf({ idReporte, tienePdf, urlOrigen }: VisorPdfProps) {
  const [url, setUrl] = useState<string | null>(null);
  const [fallo, setFallo] = useState(false);
  const [zoom, setZoom] = useState(100);

  useEffect(() => {
    setUrl(null);
    setFallo(false);
    if (!tienePdf) return;
    let actual: string | null = null;
    let vigente = true;
    getPdfReporte(idReporte)
      .then((blob) => {
        actual = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
        if (vigente) setUrl(actual);
      })
      .catch(() => vigente && setFallo(true));
    return () => {
      vigente = false;
      if (actual) URL.revokeObjectURL(actual);
    };
  }, [idReporte, tienePdf]);

  if (!tienePdf || fallo) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center text-sm text-gray-700 dark:text-gray-300">
        <p>El PDF descargado no está disponible en el servidor.</p>
        {urlOrigen && (
          <a href={urlOrigen} target="_blank" rel="noopener noreferrer" className="font-semibold text-brand-700 underline dark:text-brand-300">
            Abrir el PDF en el sitio de la BBV
          </a>
        )}
      </div>
    );
  }

  const indice = NIVELES_ZOOM.indexOf(zoom);
  const boton =
    'rounded-md border border-gray-300 px-2.5 py-1 text-xs font-semibold text-gray-800 hover:bg-gray-50 disabled:opacity-50 dark:border-gray-600 dark:text-gray-200 dark:hover:bg-white/5';

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-gray-200 px-3 py-2 dark:border-gray-800">
        <div className="flex items-center gap-1.5" role="group" aria-label="Zoom del PDF">
          <button type="button" className={boton} onClick={() => setZoom(NIVELES_ZOOM[indice - 1])} disabled={indice <= 0} aria-label="Alejar">
            −
          </button>
          <span className="w-12 text-center text-xs tabular-nums text-gray-700 dark:text-gray-300" aria-live="polite">{zoom} %</span>
          <button
            type="button"
            className={boton}
            onClick={() => setZoom(NIVELES_ZOOM[indice + 1])}
            disabled={indice >= NIVELES_ZOOM.length - 1}
            aria-label="Acercar"
          >
            +
          </button>
        </div>
        <button type="button" className={boton} onClick={() => url && window.open(url, '_blank', 'noopener')} disabled={!url}>
          Abrir en otra ventana
        </button>
      </div>
      {url ? (
        // El parámetro #zoom lo interpreta el visor de PDF del navegador.
        <iframe key={zoom} src={`${url}#zoom=${zoom}`} title="PDF original del reporte" className="w-full flex-1 border-0" />
      ) : (
        <div className="flex-1 animate-pulse bg-gray-100 motion-reduce:animate-none dark:bg-gray-800" />
      )}
    </div>
  );
}

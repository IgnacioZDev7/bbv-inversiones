/**
 * Filigrana de velas japonesas con línea de tendencia.
 *
 * Eco estático del canvas del panel izquierdo (RibbonBackdrop) para la
 * esquina inferior derecha de la columna del formulario. Es SVG puro y
 * sin animación a propósito: no se abre un segundo bucle de dibujo, así
 * que tampoco hay nada que desactivar con prefers-reduced-motion.
 *
 * Es decorativa: aria-hidden y sin interacción.
 */

/** Una vela del gráfico: cuerpo entre apertura y cierre más la mecha. */
type Vela = {
  /** Centro horizontal de la vela. */
  x: number;
  /** Extremo superior de la mecha. */
  mechaArriba: number;
  /** Extremo inferior de la mecha. */
  mechaAbajo: number;
  /** Borde superior del cuerpo. */
  cuerpoArriba: number;
  /** Borde inferior del cuerpo. */
  cuerpoAbajo: number;
  /** true = cierre por encima de la apertura (cuerpo relleno). */
  alcista: boolean;
};

/* Serie fija con sesgo alcista hacia la derecha. El viewBox es
   320 x 200 y el eje Y crece hacia abajo. */
const VELAS: Vela[] = [
  { x: 18, mechaArriba: 118, mechaAbajo: 168, cuerpoArriba: 128, cuerpoAbajo: 158, alcista: false },
  { x: 46, mechaArriba: 108, mechaAbajo: 160, cuerpoArriba: 120, cuerpoAbajo: 150, alcista: true },
  { x: 74, mechaArriba: 96, mechaAbajo: 148, cuerpoArriba: 108, cuerpoAbajo: 138, alcista: true },
  { x: 102, mechaArriba: 104, mechaAbajo: 152, cuerpoArriba: 114, cuerpoAbajo: 142, alcista: false },
  { x: 130, mechaArriba: 84, mechaAbajo: 134, cuerpoArriba: 94, cuerpoAbajo: 124, alcista: true },
  { x: 158, mechaArriba: 72, mechaAbajo: 122, cuerpoArriba: 82, cuerpoAbajo: 112, alcista: true },
  { x: 186, mechaArriba: 80, mechaAbajo: 128, cuerpoArriba: 90, cuerpoAbajo: 118, alcista: false },
  { x: 214, mechaArriba: 58, mechaAbajo: 110, cuerpoArriba: 68, cuerpoAbajo: 100, alcista: true },
  { x: 242, mechaArriba: 44, mechaAbajo: 96, cuerpoArriba: 54, cuerpoAbajo: 86, alcista: true },
  { x: 270, mechaArriba: 52, mechaAbajo: 100, cuerpoArriba: 62, cuerpoAbajo: 90, alcista: false },
  { x: 298, mechaArriba: 30, mechaAbajo: 82, cuerpoArriba: 40, cuerpoAbajo: 72, alcista: true },
];

/** Ancho del cuerpo de cada vela. */
const ANCHO_CUERPO = 12;

/* Línea de tendencia: pasa por el punto medio del cuerpo de cada vela. */
const TENDENCIA = VELAS.map(
  (vela) => `${vela.x},${(vela.cuerpoArriba + vela.cuerpoAbajo) / 2}`
).join(" ");

export default function CandlestickWatermark() {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 320 200"
      preserveAspectRatio="xMaxYMax meet"
      className="pointer-events-none absolute bottom-0 right-0 h-auto w-[min(26rem,70vw)] text-[#2F80C4] opacity-[0.07] dark:text-[#7FA7CF] dark:opacity-[0.06]"
    >
      {VELAS.map((vela) => (
        <g key={vela.x}>
          {/* Mecha. */}
          <line
            x1={vela.x}
            y1={vela.mechaArriba}
            x2={vela.x}
            y2={vela.mechaAbajo}
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          {/* Cuerpo: relleno si es alcista, solo contorno si es bajista. */}
          <rect
            x={vela.x - ANCHO_CUERPO / 2}
            y={vela.cuerpoArriba}
            width={ANCHO_CUERPO}
            height={vela.cuerpoAbajo - vela.cuerpoArriba}
            rx="2"
            fill={vela.alcista ? "currentColor" : "none"}
            stroke="currentColor"
            strokeWidth="1.6"
          />
        </g>
      ))}

      {/* Línea de tendencia por encima de las velas. */}
      <polyline
        points={TENDENCIA}
        fill="none"
        stroke="currentColor"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

import { useEffect, useRef } from "react";

/**
 * Fondo animado del panel izquierdo del inicio de sesión: cintas
 * verticales onduladas, una capa de nodos que deriva muy levemente hacia
 * el cursor y, al fondo, una línea de tendencia con velas translúcidas.
 *
 * Todo se dibuja en un canvas 2D. La animación se detiene cuando la
 * pestaña queda oculta y se cancela al desmontar; con
 * prefers-reduced-motion solo se pinta un fotograma fijo.
 */

/** Configuración de una cinta. Las medidas van en fracción del tamaño. */
type ConfiguracionCinta = {
  /** Posición horizontal base, como fracción del ancho. */
  centro: number;
  /** Ancho de la cinta, como fracción del ancho total. */
  grosor: number;
  /** Amplitud de la onda, como fracción del ancho total. */
  amplitud: number;
  /** Ondas por píxel de alto. */
  frecuencia: number;
  /** Segundos que tarda un ciclo completo (entre 8 y 12 s). */
  ciclo: number;
  /** Desfase inicial, para que no ondeen todas a la vez. */
  fase: number;
  /** Cuánto responde al cursor; da la sensación de profundidad. */
  profundidad: number;
  /** Opacidad de relleno. */
  alfa: number;
  /** Color superior del degradado. */
  colorInicio: string;
  /** Color inferior del degradado. */
  colorFin: string;
};

const CINTAS: ConfiguracionCinta[] = [
  {
    centro: 0.1,
    grosor: 0.2,
    amplitud: 0.055,
    frecuencia: 0.0062,
    ciclo: 11.5,
    fase: 0,
    profundidad: 0.018,
    alfa: 0.55,
    colorInicio: "#1D5F9E",
    colorFin: "#0E2A4F",
  },
  {
    centro: 0.32,
    grosor: 0.16,
    amplitud: 0.075,
    frecuencia: 0.0048,
    ciclo: 9.5,
    fase: 1.3,
    profundidad: 0.034,
    alfa: 0.46,
    colorInicio: "#2F80C4",
    colorFin: "#1D5F9E",
  },
  {
    centro: 0.54,
    grosor: 0.12,
    amplitud: 0.065,
    frecuencia: 0.007,
    ciclo: 12,
    fase: 2.6,
    profundidad: 0.05,
    alfa: 0.36,
    colorInicio: "#7FA7CF",
    colorFin: "#2F80C4",
  },
  {
    centro: 0.74,
    grosor: 0.22,
    amplitud: 0.05,
    frecuencia: 0.0055,
    ciclo: 8.5,
    fase: 3.9,
    profundidad: 0.026,
    alfa: 0.42,
    colorInicio: "#1D5F9E",
    colorFin: "#0E2A4F",
  },
  {
    centro: 0.92,
    grosor: 0.15,
    amplitud: 0.08,
    frecuencia: 0.0042,
    ciclo: 10.5,
    fase: 5.1,
    profundidad: 0.06,
    alfa: 0.28,
    colorInicio: "#7FA7CF",
    colorFin: "#1D5F9E",
  },
];

const CANTIDAD_NODOS = 24;
const DISTANCIA_ENLACE = 130;

type Nodo = { x: number; y: number; vx: number; vy: number; radio: number };

/**
 * Nodos con posiciones deterministas (generador congruencial simple) para
 * que el fondo se vea igual en cada carga y no dependa de Math.random.
 */
function crearNodos(): Nodo[] {
  let semilla = 20261212;
  const aleatorio = () => {
    semilla = (semilla * 1664525 + 1013904223) % 4294967296;
    return semilla / 4294967296;
  };
  return Array.from({ length: CANTIDAD_NODOS }, () => ({
    x: aleatorio(),
    y: aleatorio(),
    vx: (aleatorio() - 0.5) * 0.0004,
    vy: (aleatorio() - 0.5) * 0.0004,
    radio: 0.9 + aleatorio() * 1.6,
  }));
}

export default function RibbonBackdrop() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const consultaMovimiento = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    );

    let identificadorAnimacion = 0;
    let ancho = 0;
    let alto = 0;

    // Posición suavizada del cursor, en fracción del panel (0,5 = centro).
    const puntero = { x: 0.5, y: 0.5, destinoX: 0.5, destinoY: 0.5 };
    const nodos = crearNodos();

    const redimensionar = () => {
      const medidas = canvas.getBoundingClientRect();
      if (medidas.width === 0 || medidas.height === 0) return;
      const densidad = Math.min(window.devicePixelRatio || 1, 2);
      ancho = medidas.width;
      alto = medidas.height;
      canvas.width = Math.round(ancho * densidad);
      canvas.height = Math.round(alto * densidad);
      ctx.setTransform(densidad, 0, 0, densidad, 0, 0);
    };

    const dibujarCintas = (tiempo: number, desvioX: number) => {
      const pasos = 40;
      for (const cinta of CINTAS) {
        const velocidad = (Math.PI * 2) / cinta.ciclo;
        const parallax = desvioX * cinta.profundidad * ancho;
        const borde = (y: number, lado: number) =>
          cinta.centro * ancho +
          Math.sin(y * cinta.frecuencia + tiempo * velocidad + cinta.fase) *
            cinta.amplitud *
            ancho +
          Math.sin(
            y * cinta.frecuencia * 0.5 -
              tiempo * velocidad * 0.6 +
              cinta.fase
          ) *
            cinta.amplitud *
            ancho *
            0.35 +
          parallax +
          lado * cinta.grosor * ancho;

        ctx.beginPath();
        for (let paso = 0; paso <= pasos; paso++) {
          const y = (paso / pasos) * alto;
          const x = borde(y, 0);
          if (paso === 0) {
            ctx.moveTo(x, y);
          } else {
            ctx.lineTo(x, y);
          }
        }
        for (let paso = pasos; paso >= 0; paso--) {
          const y = (paso / pasos) * alto;
          ctx.lineTo(borde(y, 1), y);
        }
        ctx.closePath();

        const degradado = ctx.createLinearGradient(0, 0, 0, alto);
        degradado.addColorStop(0, cinta.colorInicio);
        degradado.addColorStop(1, cinta.colorFin);
        ctx.globalAlpha = cinta.alfa;
        ctx.fillStyle = degradado;
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    };

    const dibujarNodos = () => {
      ctx.lineWidth = 1;
      ctx.strokeStyle = "#7FA7CF";
      for (let i = 0; i < nodos.length; i++) {
        for (let j = i + 1; j < nodos.length; j++) {
          const dx = (nodos[i].x - nodos[j].x) * ancho;
          const dy = (nodos[i].y - nodos[j].y) * alto;
          const distancia = Math.hypot(dx, dy);
          if (distancia >= DISTANCIA_ENLACE) continue;
          ctx.globalAlpha = (1 - distancia / DISTANCIA_ENLACE) * 0.16;
          ctx.beginPath();
          ctx.moveTo(nodos[i].x * ancho, nodos[i].y * alto);
          ctx.lineTo(nodos[j].x * ancho, nodos[j].y * alto);
          ctx.stroke();
        }
      }

      ctx.globalAlpha = 0.5;
      ctx.fillStyle = "#DCE9F7";
      for (const nodo of nodos) {
        ctx.beginPath();
        ctx.arc(nodo.x * ancho, nodo.y * alto, nodo.radio, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    };

    const dibujarTendencia = (tiempo: number) => {
      const baseY = alto * 0.9;
      const altoGrafico = alto * 0.16;

      // Velas: el rojo de la paleta solo aparece aquí, como detalle.
      const velas = 18;
      for (let indice = 0; indice < velas; indice++) {
        const fraccion = (indice + 0.5) / velas;
        const cuerpo =
          Math.sin(fraccion * 9 + tiempo * 0.3) * 0.5 +
          Math.sin(fraccion * 4 - tiempo * 0.2) * 0.3;
        const x = fraccion * ancho;
        const centro = baseY - (0.35 + cuerpo * 0.3) * altoGrafico;
        const altura = Math.max(4, Math.abs(cuerpo) * altoGrafico * 0.55);
        const color = cuerpo >= 0 ? "#7FA7CF" : "#C0392B";

        ctx.globalAlpha = 0.12;
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, centro - altura / 2 - 6);
        ctx.lineTo(x, centro + altura / 2 + 6);
        ctx.stroke();

        ctx.globalAlpha = 0.18;
        ctx.fillStyle = color;
        ctx.fillRect(x - 2.5, centro - altura / 2, 5, altura);
      }

      // Línea de tendencia por encima de las velas.
      const puntos = 48;
      ctx.globalAlpha = 0.45;
      ctx.strokeStyle = "#BBD4EC";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      for (let punto = 0; punto <= puntos; punto++) {
        const fraccion = punto / puntos;
        const onda =
          Math.sin(fraccion * 7 + tiempo * 0.35) * 0.35 +
          Math.sin(fraccion * 13 + tiempo * 0.21) * 0.18;
        const x = fraccion * ancho;
        const y = baseY - (fraccion * 0.55 + onda * 0.45) * altoGrafico;
        if (punto === 0) {
          ctx.moveTo(x, y);
        } else {
          ctx.lineTo(x, y);
        }
      }
      ctx.stroke();
      ctx.globalAlpha = 1;
    };

    const dibujar = (tiempo: number) => {
      if (ancho === 0 || alto === 0) return;
      ctx.clearRect(0, 0, ancho, alto);
      dibujarCintas(tiempo, puntero.x - 0.5);
      dibujarNodos();
      dibujarTendencia(tiempo);
    };

    const avanzar = () => {
      // Suavizado del cursor para que el parallax nunca dé saltos.
      puntero.x += (puntero.destinoX - puntero.x) * 0.045;
      puntero.y += (puntero.destinoY - puntero.y) * 0.045;
      for (const nodo of nodos) {
        nodo.x += nodo.vx + (puntero.x - nodo.x) * 0.0012;
        nodo.y += nodo.vy + (puntero.y - nodo.y) * 0.0012;
        if (nodo.x < -0.05) nodo.x = 1.05;
        if (nodo.x > 1.05) nodo.x = -0.05;
        if (nodo.y < -0.05) nodo.y = 1.05;
        if (nodo.y > 1.05) nodo.y = -0.05;
      }
    };

    const bucle = (milisegundos: number) => {
      avanzar();
      dibujar(milisegundos / 1000);
      identificadorAnimacion = requestAnimationFrame(bucle);
    };

    const iniciar = () => {
      if (identificadorAnimacion !== 0) return;
      if (consultaMovimiento.matches || document.hidden) return;
      identificadorAnimacion = requestAnimationFrame(bucle);
    };

    const detener = () => {
      if (identificadorAnimacion === 0) return;
      cancelAnimationFrame(identificadorAnimacion);
      identificadorAnimacion = 0;
    };

    const alCambiarVisibilidad = () => {
      if (document.hidden) {
        detener();
      } else {
        iniciar();
      }
    };

    const alMoverPuntero = (evento: PointerEvent) => {
      const medidas = canvas.getBoundingClientRect();
      if (medidas.width === 0 || medidas.height === 0) return;
      const x = (evento.clientX - medidas.left) / medidas.width;
      const y = (evento.clientY - medidas.top) / medidas.height;
      puntero.destinoX = Math.min(Math.max(x, 0), 1);
      puntero.destinoY = Math.min(Math.max(y, 0), 1);
    };

    const alSalirPuntero = () => {
      puntero.destinoX = 0.5;
      puntero.destinoY = 0.5;
    };

    const alCambiarPreferencia = () => {
      if (consultaMovimiento.matches) {
        detener();
        puntero.x = 0.5;
        puntero.y = 0.5;
        dibujar(0);
      } else {
        iniciar();
      }
    };

    const observador = new ResizeObserver(() => {
      redimensionar();
      // Sin bucle activo hay que repintar a mano tras el cambio de tamaño.
      if (identificadorAnimacion === 0) dibujar(0);
    });
    observador.observe(canvas);

    redimensionar();
    dibujar(0);
    iniciar();

    window.addEventListener("pointermove", alMoverPuntero);
    window.addEventListener("pointerleave", alSalirPuntero);
    window.addEventListener("blur", alSalirPuntero);
    document.addEventListener("visibilitychange", alCambiarVisibilidad);
    consultaMovimiento.addEventListener("change", alCambiarPreferencia);

    return () => {
      detener();
      observador.disconnect();
      window.removeEventListener("pointermove", alMoverPuntero);
      window.removeEventListener("pointerleave", alSalirPuntero);
      window.removeEventListener("blur", alSalirPuntero);
      document.removeEventListener("visibilitychange", alCambiarVisibilidad);
      consultaMovimiento.removeEventListener("change", alCambiarPreferencia);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="absolute inset-0 h-full w-full"
    />
  );
}

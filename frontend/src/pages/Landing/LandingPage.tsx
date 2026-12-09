import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import PageMeta from "../../components/common/PageMeta";
import RibbonBackdrop from "../AuthPages/components/RibbonBackdrop";

/**
 * Landing pública en /inicio. Vive fuera de ProtectedRoute: es la puerta de
 * entrada para quien todavía no tiene sesión.
 *
 * Reutiliza el sistema visual del login (paleta, Playfair, RibbonBackdrop).
 * El marquee y el desplazamiento suave se desactivan con
 * prefers-reduced-motion mediante las reglas de index.css.
 */

/** Enlaces de la barra de navegación; todos son anclas dentro de la página. */
const ENLACES_NAV = [
  { etiqueta: "Inicio", ancla: "#inicio" },
  { etiqueta: "Cómo funciona", ancla: "#como-funciona" },
  { etiqueta: "Módulos", ancla: "#modulos" },
  { etiqueta: "Contacto", ancla: "#contacto" },
];

/** Cifras del marquee. Son las del sistema: no inventar ni redondear. */
const CIFRAS_MARQUEE = [
  { icono: "M4 19V5m0 14h16M8 15V9m4 6V7m4 8v-4", texto: "2.014 reportes procesados" },
  { icono: "M20 6L9 17l-5-5", texto: "51.565 cuentas validadas" },
  { icono: "M5 12h14M12 5v14", texto: "0 descuadres contables" },
  { icono: "M3 17l6-6 4 4 7-7", texto: "Proyección a 4 trimestres" },
  { icono: "M8 2v4M16 2v4M3 10h18M5 4h14v16H5z", texto: "Datos 2013–2026" },
];

const PASOS = [
  {
    titulo: "Extracción de PDF",
    detalle:
      "Los estados financieros publicados por la BBV se descargan y se parsean cuenta por cuenta.",
    icono: "M14 2H6v20h12V8zM14 2v6h6M9 13h6M9 17h4",
  },
  {
    titulo: "Validación contable",
    detalle:
      "Se comprueba que activo, pasivo y patrimonio cuadren antes de aceptar un reporte.",
    icono: "M20 6L9 17l-5-5",
  },
  {
    titulo: "Análisis e indicadores",
    detalle:
      "Liquidez, endeudamiento, solvencia y crecimiento se calculan sobre los datos validados.",
    icono: "M4 19V5m0 14h16M8 15V9m4 6V7m4 8v-4",
  },
  {
    titulo: "Proyección con red MLP",
    detalle:
      "Una red neuronal multicapa estima la evolución de los indicadores en los próximos trimestres.",
    icono: "M3 17l6-6 4 4 7-7M21 7h-4m4 0v4",
  },
];

const MODULOS = [
  {
    titulo: "Indicadores financieros",
    detalle:
      "Ratios calculados por empresa y por trimestre, con su serie histórica completa.",
    icono: "M4 19V5m0 14h16M8 15V9m4 6V7m4 8v-4",
  },
  {
    titulo: "Comparativos entre empresas",
    detalle:
      "Contraste de emisores dentro de un mismo sector para situar su desempeño relativo.",
    icono: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
  },
  {
    titulo: "Proyección trimestral",
    detalle:
      "Estimación a cuatro trimestres con bandas de confianza y validación retrospectiva.",
    icono: "M3 17l6-6 4 4 7-7M21 7h-4m4 0v4",
  },
  {
    titulo: "Bitácora de auditoría",
    detalle:
      "Registro inmutable de altas, bajas, modificaciones y eventos de seguridad.",
    icono: "M12 2l8 4v6c0 5-3.4 9.1-8 10-4.6-.9-8-5-8-10V6z",
  },
];

/** Ícono de trazo reutilizable: solo cambia el path. */
function Icono({ d, className = "" }: { d: string; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      <path d={d} />
    </svg>
  );
}

/** Ancho mínimo a partir del cual el recorrido se anima con el scroll. */
const CONSULTA_ESCRITORIO = "(min-width: 768px)";
const CONSULTA_SIN_MOVIMIENTO = "(prefers-reduced-motion: reduce)";

/**
 * Recorrido vertical de los 4 pasos. La línea de progreso se llena por
 * segmentos: cada paso pinta el tramo que lo une con el siguiente en cuanto
 * el recorrido lo deja atrás, así que el relleno queda alineado con los
 * círculos sin medir nada.
 *
 * El paso activo es el que cruza el centro de la pantalla: el rootMargin
 * -50%/-50% reduce la raíz del observador a esa línea, de modo que solo un
 * paso intersecta a la vez y el recorrido avanza y retrocede con el scroll.
 *
 * En móvil y con prefers-reduced-motion no se observa nada: los cuatro pasos
 * se muestran completos y sin transiciones.
 */
function RecorridoPasos() {
  const [indiceActivo, setIndiceActivo] = useState(-1);
  const [animar, setAnimar] = useState(false);
  const pasosRef = useRef<Array<HTMLLIElement | null>>([]);

  useEffect(() => {
    const sinMovimiento = window.matchMedia(CONSULTA_SIN_MOVIMIENTO);
    const escritorio = window.matchMedia(CONSULTA_ESCRITORIO);

    const evaluar = () => setAnimar(escritorio.matches && !sinMovimiento.matches);

    evaluar();
    sinMovimiento.addEventListener("change", evaluar);
    escritorio.addEventListener("change", evaluar);
    return () => {
      sinMovimiento.removeEventListener("change", evaluar);
      escritorio.removeEventListener("change", evaluar);
    };
  }, []);

  useEffect(() => {
    if (!animar) {
      setIndiceActivo(-1);
      return;
    }
    const observador = new IntersectionObserver(
      (entradas) => {
        for (const entrada of entradas) {
          if (!entrada.isIntersecting) continue;
          const indice = Number((entrada.target as HTMLElement).dataset.indice);
          if (!Number.isNaN(indice)) setIndiceActivo(indice);
        }
      },
      { rootMargin: "-50% 0px -50% 0px", threshold: 0 },
    );
    for (const nodo of pasosRef.current) {
      if (nodo) observador.observe(nodo);
    }
    return () => observador.disconnect();
  }, [animar]);

  // Sin animación, el recorrido se presenta terminado.
  const todosCompletos = !animar;

  return (
    <ol className="mt-12 max-w-3xl">
      {PASOS.map((paso, indice) => {
        const completo = todosCompletos || indice < indiceActivo;
        const activo = !todosCompletos && indice === indiceActivo;
        const alcanzado = completo || activo;
        const ultimo = indice === PASOS.length - 1;

        return (
          <li
            key={paso.titulo}
            ref={(nodo) => {
              pasosRef.current[indice] = nodo;
            }}
            data-indice={indice}
            aria-current={activo ? "step" : undefined}
            className={`relative flex gap-5 ${ultimo ? "pb-0" : "pb-14 sm:pb-20"}`}
          >
            {/* Riel hacia el paso siguiente, con su tramo de progreso. */}
            {!ultimo && (
              <span
                aria-hidden="true"
                className="absolute bottom-0 left-[21px] top-11 w-[2px] overflow-hidden rounded-full bg-[#0E2A4F]/10 dark:bg-white/10"
              >
                <span
                  className={`block w-full rounded-full bg-[#2F80C4] ${
                    todosCompletos ? "" : "transition-[height] duration-700 ease-out"
                  }`}
                  style={{ height: completo ? "100%" : "0%" }}
                />
              </span>
            )}

            {/* Número del paso (o visto bueno si ya está completado). */}
            <span
              className={`relative z-10 flex size-11 shrink-0 items-center justify-center rounded-full border text-sm font-bold ${
                todosCompletos ? "" : "transition-colors duration-500"
              } ${
                alcanzado
                  ? "border-[#2F80C4] bg-[#2F80C4] text-white"
                  : "border-[#0E2A4F]/15 bg-white text-[#566477] dark:border-white/15 dark:bg-white/5 dark:text-[#8FA3BD]"
              } ${activo ? "ring-4 ring-[#2F80C4]/20" : ""}`}
            >
              {completo ? (
                <>
                  <Icono d="M20 6L9 17l-5-5" className="size-5" />
                  <span className="sr-only">Paso {indice + 1}, completado</span>
                </>
              ) : (
                indice + 1
              )}
            </span>

            <div
              className={`pt-1 ${
                todosCompletos ? "" : "transition-opacity duration-500"
              } ${alcanzado ? "opacity-100" : "opacity-55"}`}
            >
              <div className="flex items-center gap-2.5">
                <span
                  className={`flex size-8 shrink-0 items-center justify-center rounded-lg ${
                    todosCompletos ? "" : "transition-colors duration-500"
                  } ${
                    alcanzado
                      ? "bg-[#2F80C4]/15 text-[#1D5F9E] dark:text-[#7FA7CF]"
                      : "bg-[#0E2A4F]/5 text-[#566477] dark:bg-white/5 dark:text-[#8FA3BD]"
                  }`}
                >
                  <Icono d={paso.icono} className="size-4" />
                </span>
                <h3 className="text-lg font-semibold sm:text-xl">{paso.titulo}</h3>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-[#4B5B70] dark:text-[#A9C2DC]">
                {paso.detalle}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export default function LandingPage() {
  const anio = new Date().getFullYear();

  return (
    <>
      <PageMeta
        title="GEDECON S.R.L."
        description="Sistema web de análisis financiero de las empresas registradas en la Bolsa Boliviana de Valores."
      />

      <div className="min-h-screen overflow-x-hidden bg-[#F5F8FC] text-[#0E2A4F] dark:bg-[#0A1628] dark:text-white">
        {/* ─────────────────────────── HERO ─────────────────────────── */}
        <section
          id="inicio"
          className="relative flex min-h-screen flex-col bg-gradient-to-br from-[#0A1628] via-[#0E2A4F] to-[#1D5F9E]"
        >
          {/* Las cintas del login, atenuadas para no competir con el texto. */}
          <div aria-hidden="true" className="absolute inset-0 opacity-30">
            <RibbonBackdrop />
          </div>

          {/* Barra de navegación */}
          <header className="relative z-10 mx-auto flex w-full max-w-7xl items-center justify-between gap-4 px-5 py-5 sm:px-8">
            <Link to="/inicio" className="flex shrink-0 items-center gap-2.5">
              <span className="flex size-10 items-center justify-center rounded-full bg-white">
                <img
                  src="/images/logo/logo-bbv-analisis-icono.png"
                  alt=""
                  className="size-7"
                />
              </span>
              <span className="text-lg tracking-tight text-white">
                <span className="font-extrabold">GEDECON</span>{" "}
                <span className="font-light text-[#7FA7CF]">S.R.L.</span>
              </span>
            </Link>

            <nav
              aria-label="Secciones"
              className="hidden items-center gap-7 md:flex"
            >
              {ENLACES_NAV.map((enlace) => (
                <a
                  key={enlace.ancla}
                  href={enlace.ancla}
                  className="text-sm text-[#C8DAED] transition-colors hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
                >
                  {enlace.etiqueta}
                </a>
              ))}
            </nav>

            <Link
              to="/signin"
              className="shrink-0 rounded-full bg-white px-5 py-2.5 text-xs font-semibold text-[#0E2A4F] transition-transform hover:scale-[1.03] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white sm:text-sm"
            >
              Ingresar al sistema &rarr;
            </Link>
          </header>

          {/* Contenido del hero */}
          <div className="relative z-10 mx-auto flex w-full max-w-7xl flex-1 flex-col justify-center px-5 py-14 sm:px-8">
            <p className="inline-flex w-fit items-center gap-2.5 rounded-full border border-white/20 bg-white/10 px-4 py-2 text-[10px] font-semibold uppercase tracking-[0.18em] text-[#C8DAED] backdrop-blur-sm sm:text-[11px]">
              <Icono d="M4 19V5m0 14h16M8 15V9m4 6V7m4 8v-4" className="size-4" />
              Bolsa Boliviana de Valores · Análisis financiero
            </p>

            <h1 className="font-playfair mt-7 text-6xl leading-[0.95] tracking-tight sm:text-7xl lg:text-8xl">
              <span className="block text-white">GEDECON</span>
              <span className="block bg-gradient-to-r from-[#7FA7CF] to-[#2F80C4] bg-clip-text text-transparent">
                S.R.L.
              </span>
            </h1>

            <p className="mt-7 max-w-2xl text-base leading-relaxed text-[#C8DAED] sm:text-lg">
              Sistema web que procesa los{" "}
              <strong className="font-semibold text-white">
                estados financieros históricos
              </strong>{" "}
              de las empresas registradas en la BBV, calcula{" "}
              <strong className="font-semibold text-white">
                indicadores financieros
              </strong>{" "}
              y proyecta su evolución trimestral con{" "}
              <strong className="font-semibold text-white">
                redes neuronales
              </strong>
              .
            </p>

            <div className="mt-9 flex flex-wrap items-center gap-3.5">
              <Link
                to="/signin"
                className="group inline-flex items-center gap-3 rounded-full bg-white py-2 pl-2 pr-6 text-sm font-semibold text-[#0E2A4F] transition-transform hover:scale-[1.03] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                <span className="flex size-9 items-center justify-center rounded-full bg-[#1D5F9E] text-white">
                  <Icono d="M5 12h14M13 6l6 6-6 6" className="size-4" />
                </span>
                Explorar el sistema
              </Link>

              <a
                href="#como-funciona"
                className="inline-flex items-center gap-2 rounded-full border border-white/30 px-6 py-3.5 text-sm font-medium text-white transition-colors hover:bg-white/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                Ver cómo funciona
              </a>
            </div>
          </div>

          {/* Franja inferior: cifra fija + marquee */}
          <div className="relative z-10 flex items-stretch border-t border-white/10 bg-[#0A1628]/60 backdrop-blur-sm">
            <p className="flex shrink-0 items-center border-r border-white/10 px-5 py-4 text-[10px] font-bold uppercase tracking-[0.16em] text-white sm:px-7 sm:text-[11px]">
              50 emisores analizados
            </p>
            <div className="marquee-ventana flex-1">
              {/* Dos copias seguidas: el bucle se ve continuo. */}
              <div className="marquee-pista">
                {[0, 1].map((copia) => (
                  <ul
                    key={copia}
                    aria-hidden={copia === 1}
                    className="flex shrink-0 items-center"
                  >
                    {CIFRAS_MARQUEE.map((cifra) => (
                      <li
                        key={cifra.texto}
                        className="flex items-center gap-2.5 whitespace-nowrap px-6 py-4 text-[11px] uppercase tracking-[0.12em] text-[#C8DAED] sm:text-xs"
                      >
                        <Icono d={cifra.icono} className="size-4 text-[#7FA7CF]" />
                        {cifra.texto}
                      </li>
                    ))}
                  </ul>
                ))}
              </div>
            </div>
          </div>

          {/* Onda que separa el hero de la sección siguiente. */}
          <svg
            aria-hidden="true"
            viewBox="0 0 1440 90"
            preserveAspectRatio="none"
            className="block h-[60px] w-full fill-[#F5F8FC] dark:fill-[#0A1628]"
          >
            <path d="M0,48 C240,96 480,0 720,24 C960,48 1200,96 1440,56 L1440,90 L0,90 Z" />
          </svg>
        </section>

        {/* ──────────────────────── CÓMO FUNCIONA ──────────────────────── */}
        <section
          id="como-funciona"
          className="mx-auto w-full max-w-7xl scroll-mt-20 px-5 py-20 sm:px-8"
        >
          <p className="text-[11px] font-semibold uppercase tracking-[0.3em] text-[#7F5A10] dark:text-[#4A96D6]">
            Cómo funciona
          </p>
          <h2 className="font-playfair mt-3 text-4xl tracking-tight sm:text-5xl">
            Del PDF publicado a la proyección
          </h2>

          <RecorridoPasos />
        </section>

        {/* ─────────────────────────── MÓDULOS ─────────────────────────── */}
        <section
          id="modulos"
          className="scroll-mt-20 bg-[#EAF1F8] py-20 dark:bg-white/[0.03]"
        >
          <div className="mx-auto w-full max-w-7xl px-5 sm:px-8">
            <p className="text-[11px] font-semibold uppercase tracking-[0.3em] text-[#7F5A10] dark:text-[#4A96D6]">
              Módulos
            </p>
            <h2 className="font-playfair mt-3 text-4xl tracking-tight sm:text-5xl">
              Qué incluye el sistema
            </h2>

            <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {MODULOS.map((modulo) => (
                <article
                  key={modulo.titulo}
                  className="h-full rounded-2xl border border-[#0E2A4F]/10 bg-white p-6 transition-transform hover:-translate-y-1 dark:border-white/10 dark:bg-white/5"
                >
                  <span className="flex size-11 items-center justify-center rounded-xl bg-[#1D5F9E]/10 text-[#1D5F9E] dark:bg-[#2F80C4]/15 dark:text-[#7FA7CF]">
                    <Icono d={modulo.icono} className="size-5" />
                  </span>
                  <h3 className="mt-4 text-lg font-semibold">{modulo.titulo}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-[#4B5B70] dark:text-[#A9C2DC]">
                    {modulo.detalle}
                  </p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ──────────────────────────── PIE ──────────────────────────── */}
        <footer
          id="contacto"
          className="scroll-mt-20 border-t border-[#0E2A4F]/10 px-5 py-10 dark:border-white/10 sm:px-8"
        >
          <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center justify-between gap-4">
            <p className="text-xs text-[#566477] dark:text-[#8FA3BD]">
              &copy; {anio} GEDECON S.R.L.
            </p>
            <Link
              to="/signin"
              className="text-xs font-semibold text-[#1D5F9E] underline underline-offset-4 dark:text-[#7FA7CF]"
            >
              Ingresar al sistema &rarr;
            </Link>
          </div>
        </footer>
      </div>
    </>
  );
}

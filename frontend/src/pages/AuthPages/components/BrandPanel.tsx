import RibbonBackdrop from "./RibbonBackdrop";

/**
 * Panel inmersivo izquierdo del inicio de sesión: saludo en serif con la
 * onda de pesos letra por letra, cintas animadas de fondo y la marca del
 * sistema al centro. Solo se muestra desde el breakpoint lg.
 */

/** Una línea del saludo con la animación de peso letra por letra. */
function LineaSaludo({ texto, retraso }: { texto: string; retraso: number }) {
  return (
    <span className="block">
      {/* El texto real queda disponible para lectores de pantalla y las
          letras animadas se marcan como decorativas. */}
      <span className="sr-only">{texto}</span>
      <span aria-hidden="true">
        {Array.from(texto).map((letra, indice) => (
          <span
            key={`${letra}-${indice}`}
            className="letter-weight-wave"
            style={{ animationDelay: `${retraso + indice * 0.1}s` }}
          >
            {letra === " " ? " " : letra}
          </span>
        ))}
      </span>
    </span>
  );
}

export default function BrandPanel() {
  return (
    <aside className="relative hidden overflow-hidden bg-[#0E2A4F] lg:flex lg:w-1/2 lg:flex-col">
      <RibbonBackdrop />

      {/* Velo para que el texto siempre tenga contraste sobre las cintas. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(120%_90%_at_50%_45%,rgba(14,42,79,0.25)_0%,rgba(10,22,40,0.82)_100%)]"
      />

      <div className="relative flex h-full flex-col justify-between p-10 xl:p-14">
        <h2 className="font-playfair text-5xl leading-[1.05] text-white xl:text-6xl">
          <LineaSaludo texto="Bienvenido" retraso={0} />
          <LineaSaludo texto="de nuevo" retraso={0.5} />
        </h2>

        <div className="flex flex-col items-center text-center">
          <div className="relative mb-7 flex size-24 items-center justify-center rounded-full bg-white shadow-[0_22px_60px_-24px_rgba(0,0,0,0.9)]">
            <span
              aria-hidden="true"
              className="absolute -inset-3 rounded-full border border-white/25"
            />
            <span
              aria-hidden="true"
              className="absolute -inset-7 rounded-full border border-white/10"
            />
            {/* El círculo mide 96px (size-24): 67px es ~70% de su
                diámetro. La cabecera móvil de SignIn usa la misma
                proporción sobre su círculo de 44px. */}
            <img
              src="/images/logo/logo-bbv-analisis-icono.png"
              alt="Logotipo de GEDECON S.R.L."
              className="size-[67px]"
            />
          </div>

          <p className="text-3xl tracking-tight text-white xl:text-4xl">
            <span className="font-extrabold">GEDECON</span>{" "}
            <span className="font-light text-[#7FA7CF]">S.R.L.</span>
          </p>
        </div>

        {/* Espaciador inferior: equilibra el saludo de arriba y deja respirar
            la línea de tendencia que dibuja el canvas. */}
        <div aria-hidden="true" className="h-16" />
      </div>
    </aside>
  );
}

import { useTheme } from "../../../context/ThemeContext";

/**
 * Botón circular para alternar tema claro y oscuro.
 *
 * Reutiliza el ThemeContext que ya trae el proyecto (ese contexto es el que
 * guarda la preferencia en localStorage y pone o quita la clase "dark" en
 * <html>); aquí solo cambia la presentación respecto a ThemeTogglerTwo.
 */
export default function ThemeToggleCircle() {
  const { theme, toggleTheme } = useTheme();
  const esOscuro = theme === "dark";
  const etiqueta = esOscuro ? "Activar el tema claro" : "Activar el tema oscuro";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={etiqueta}
      title={etiqueta}
      className="inline-flex size-11 items-center justify-center rounded-full border border-[#0E2A4F]/15 bg-white/70 text-[#1D5F9E] shadow-sm backdrop-blur-sm transition-colors hover:border-[#2F80C4]/40 hover:bg-white hover:text-[#2F80C4] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2F80C4] dark:border-white/15 dark:bg-white/10 dark:text-[#7FA7CF] dark:hover:bg-white/20 dark:hover:text-white"
    >
      {esOscuro ? (
        // Sol: en tema oscuro el botón lleva al claro.
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
          aria-hidden="true"
        >
          <circle cx="12" cy="12" r="4.2" />
          <path d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2M5.4 5.4l1.6 1.6M17 17l1.6 1.6M18.6 5.4L17 7M7 17l-1.6 1.6" />
        </svg>
      ) : (
        // Luna: en tema claro el botón lleva al oscuro.
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M20.5 14.3A8.6 8.6 0 1 1 9.7 3.5a6.9 6.9 0 0 0 10.8 10.8Z" />
        </svg>
      )}
    </button>
  );
}

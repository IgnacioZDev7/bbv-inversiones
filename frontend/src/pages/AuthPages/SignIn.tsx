import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import PageMeta from "../../components/common/PageMeta";
import { useAuth } from "../../context/AuthContext";
import { useGoogleLogin } from "@react-oauth/google";
import apiClient from "../../api/client";
import BrandPanel from "./components/BrandPanel";
import GoogleButton from "./components/GoogleButton";
import ThemeToggleCircle from "./components/ThemeToggleCircle";
import CandlestickWatermark from "./components/CandlestickWatermark";
import EmailLoginForm from "./components/EmailLoginForm";

export default function SignIn() {
  const { isAuthenticated, user, loginWithTokens } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (isAuthenticated && user) {
      navigate('/');
    }
  }, [isAuthenticated, user, navigate]);

  const login = useGoogleLogin({
    onSuccess: async (tokenResponse) => {
      setIsLoading(true);
      setError(null);
      try {
        // Enviamos el access_token obtenido de Google al backend Django
        const response = await apiClient.post('/auth/google/', {
          access_token: tokenResponse.access_token
        });

        // Asumimos que Django devuelve access y refresh tokens en el body
        const { access, refresh } = response.data;
        if (access && refresh) {
          await loginWithTokens(access, refresh);
          navigate('/');
        } else {
          setError("Respuesta inesperada del servidor de autenticación.");
        }
      } catch (err: any) {
        console.error("Error validando el token con el backend", err);
        setError("Error al autenticar con el servidor. Verifica tus credenciales.");
      } finally {
        setIsLoading(false);
      }
    },
    onError: () => {
      // Fallo del propio flujo OAuth: hay que liberar el botón.
      setIsLoading(false);
      setError("Fallo la autenticación con Google.");
    },
    onNonOAuthError: (nonOAuthError) => {
      // Errores ajenos a OAuth: el usuario cerró el popup o el navegador lo
      // bloqueó. Sin esto el botón quedaría deshabilitado para siempre.
      setIsLoading(false);
      if (nonOAuthError.type === 'popup_closed') {
        // Cancelación deliberada: no es un error que haya que mostrar.
        setError(null);
      } else {
        setError("No se pudo abrir la ventana de Google. Revisa el bloqueador de ventanas emergentes.");
      }
    }
  });

  // El estado de carga arranca en el clic, no en onSuccess: así el botón
  // refleja "Conectando con Google…" mientras el popup está abierto.
  const iniciarSesionConGoogle = () => {
    setIsLoading(true);
    setError(null);
    login();
  };

  return (
    <>
      <PageMeta
        title="Iniciar Sesión | GEDECON S.R.L."
        description="Página de inicio de sesión del sistema de análisis financiero de GEDECON S.R.L."
      />

      <div className="relative min-h-screen w-full overflow-x-hidden bg-[#F5F8FC] text-[#0E2A4F] dark:bg-[#0A1628] dark:text-white">
        {/* Capa decorativa. Va ANTES del contenedor posicionado del
            contenido para que siempre quede por debajo de él: los dos son
            hermanos posicionados y el orden del DOM decide quién pinta
            encima. overflow-hidden evita que las manchas y la filigrana
            desborden y provoquen scroll horizontal. */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 overflow-hidden"
        >
          {/* Base: degradado frío en claro, resplandor radial tenue en
              oscuro (en oscuro el color plano lo pone el contenedor). */}
          <div className="absolute inset-0 bg-[linear-gradient(155deg,#F5F8FC_0%,#EEF4FA_55%,#E6EFF8_100%)] dark:bg-[radial-gradient(90%_70%_at_80%_15%,rgba(47,128,196,0.16)_0%,rgba(10,22,40,0)_70%)]" />

          {/* Dos manchas radiales difusas de #2F80C4 al 12% y al 10%:
              arriba a la derecha y abajo a la izquierda. Solo en claro,
              porque el tema oscuro ya tiene su propio resplandor. */}
          <div className="absolute -right-32 -top-40 size-[34rem] rounded-full bg-[radial-gradient(circle_at_center,rgba(47,128,196,0.12)_0%,rgba(47,128,196,0)_70%)] dark:hidden" />
          <div className="absolute -bottom-40 -left-32 size-[30rem] rounded-full bg-[radial-gradient(circle_at_center,rgba(47,128,196,0.10)_0%,rgba(47,128,196,0)_70%)] dark:hidden" />

          {/* Filigrana de velas japonesas en la esquina inferior derecha:
              eco estático del canvas del panel izquierdo. */}
          <CandlestickWatermark />

          {/* Sombra de la unión de los dos paneles, proyectada hacia la
              derecha: suaviza el corte entre el azul marino y el fondo
              claro. Solo desde lg, que es cuando existe el panel. */}
          <div className="absolute inset-y-0 left-1/2 hidden w-16 bg-[linear-gradient(90deg,rgba(14,42,79,0.20)_0%,rgba(14,42,79,0.09)_38%,rgba(14,42,79,0)_100%)] lg:block dark:bg-[linear-gradient(90deg,rgba(0,0,0,0.38)_0%,rgba(0,0,0,0.14)_38%,rgba(0,0,0,0)_100%)]" />
        </div>

        <div className="relative flex min-h-screen w-full flex-col lg:flex-row">
          <BrandPanel />

          <section className="flex w-full flex-1 flex-col px-6 py-8 sm:px-10 lg:w-1/2 lg:px-14 xl:px-20">
            <header className="flex items-center justify-between gap-4">
              {/* Marca reducida: sustituye al panel izquierdo por debajo de lg. */}
              <div className="flex items-center gap-3 lg:hidden">
                <span className="flex size-11 items-center justify-center rounded-full bg-white shadow-sm ring-1 ring-[#0E2A4F]/10 dark:bg-white/95">
                  {/* 31px es ~70% del círculo de 44px (size-11); misma
                      proporción que el logo grande de BrandPanel. */}
                  <img
                    src="/images/logo/logo-bbv-analisis-icono.png"
                    alt="Logotipo de GEDECON S.R.L."
                    className="size-[31px]"
                  />
                </span>
                <span className="text-sm tracking-tight">
                  <span className="font-extrabold">GEDECON</span>{" "}
                  <span className="font-light text-[#1D5F9E] dark:text-[#7FA7CF]">
                    S.R.L.
                  </span>
                </span>
              </div>
              <div className="ml-auto">
                <ThemeToggleCircle />
              </div>
            </header>

            <div className="flex flex-1 flex-col justify-center py-12">
              <div className="mx-auto w-full max-w-md">
                {/* Dorado y azul oscurecidos respecto a la paleta base: con
                    #B8892A / #2F80C4 este texto de 11px no llegaba al 4.5:1
                    de WCAG AA sobre el fondo claro ni sobre la mancha radial. */}
                <p className="text-[11px] font-semibold uppercase tracking-[0.3em] text-[#7F5A10] dark:text-[#4A96D6]">
                  ACCESO AL SISTEMA
                </p>

                <h1 className="mt-5 font-playfair text-[2.5rem] leading-[1.1] sm:text-5xl">
                  <span className="text-[#0E2A4F] dark:text-white">
                    Iniciar{" "}
                  </span>
                  {/* En claro el degradado es más oscuro para que resalte
                      sobre el fondo frío; en oscuro se mantiene el claro. */}
                  <span className="bg-gradient-to-r from-[#1D5F9E] via-[#2670B1] to-[#2F80C4] bg-clip-text text-transparent dark:from-[#2F80C4] dark:via-[#5A93CB] dark:to-[#7FA7CF]">
                    sesión
                  </span>
                </h1>

                <p className="mt-5 max-w-sm text-sm leading-relaxed text-[#4B5B70] dark:text-[#7FA7CF]">
                  Accede al panel para analizar estados financieros,
                  indicadores y proyecciones.
                </p>

                {error && (
                  <div
                    role="alert"
                    className="mt-7 flex items-start gap-3 rounded-[14px] border border-[#C0392B]/30 bg-[rgba(192,57,43,0.08)] px-4 py-3 text-sm text-[#C0392B] dark:border-[#C0392B]/45 dark:bg-[#C0392B]/15 dark:text-[#F0A79E]"
                  >
                    <svg
                      className="mt-0.5 size-4 shrink-0"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      aria-hidden="true"
                    >
                      <circle cx="12" cy="12" r="9" />
                      <path d="M12 7.5v6M12 16.4v.1" />
                    </svg>
                    <span>{error}</span>
                  </div>
                )}

                <div className="mt-8">
                  <GoogleButton onClick={iniciarSesionConGoogle} conectando={isLoading} />
                </div>

                {/* Formulario de correo: solo presentacional, con su propio
                    estado local. No comparte nada con el flujo de Google. */}
                <EmailLoginForm />
              </div>
            </div>

            <footer className="text-center text-[11px] text-[#566477] dark:text-[#8FA3BD]">
              &copy; {new Date().getFullYear()} GEDECON S.R.L.
            </footer>
          </section>
        </div>
      </div>
    </>
  );
}

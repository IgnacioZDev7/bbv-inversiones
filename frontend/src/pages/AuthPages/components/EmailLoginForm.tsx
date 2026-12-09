import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import axios from "axios";
import { useAuth } from "../../../context/AuthContext";
import { loginConCorreo } from "../../../services/apiServices";

/**
 * Formulario de correo y contraseña del inicio de sesión.
 *
 * Llama a POST /api/auth/login/ (loginConCorreo), guarda los tokens con
 * loginWithTokens y navega a '/', donde Home redirige según el rol. No
 * comparte estado con el flujo de Google: su estado (correo, contrasena,
 * enviando, errores) vive aquí dentro, aparte del isLoading/error que SignIn
 * usa para Google.
 *
 * Reutiliza las utilidades .glow-field, .glow-field-error y
 * .glow-field-message que ya estaban escritas en index.css para estos
 * campos; no hace falta CSS nuevo.
 *
 * Nota: los atributos HTML (name, id, autoComplete) se mantienen en inglés
 * a propósito. El autocompletado del navegador y los gestores de
 * contraseñas los interpretan por su valor literal.
 */

/** Mensajes de validación por campo; null = ese campo está bien. */
type ErroresFormulario = {
  correo: string | null;
  contrasena: string | null;
};

const SIN_ERRORES: ErroresFormulario = { correo: null, contrasena: null };

// Validación de formato simple; la definitiva la hace el backend.
const FORMATO_CORREO = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function validarCorreo(correo: string): string | null {
  if (correo === "") return "Ingresa tu correo electrónico.";
  if (!FORMATO_CORREO.test(correo)) return "Ingresa un correo electrónico válido.";
  return null;
}

function mensajeDeError(error: unknown): string {
  const estado = axios.isAxiosError(error) ? error.response?.status : undefined;
  if (estado === 400) return "Correo o contraseña incorrectos.";
  if (estado === 429) return "Demasiados intentos. Espera un minuto e intenta de nuevo.";
  return "No se pudo iniciar sesión. Intenta de nuevo más tarde.";
}

export default function EmailLoginForm() {
  const { loginWithTokens } = useAuth();
  const navigate = useNavigate();
  const [correo, setCorreo] = useState("");
  const [contrasena, setContrasena] = useState("");
  const [mostrarContrasena, setMostrarContrasena] = useState(false);
  const [mantenerSesion, setMantenerSesion] = useState(false);
  const [errorFormulario, setErrorFormulario] =
    useState<ErroresFormulario>(SIN_ERRORES);
  /** Error del servidor (credenciales, límite de intentos, red). */
  const [errorEnvio, setErrorEnvio] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const alEnviar = async (evento: FormEvent<HTMLFormElement>) => {
    // Sin esto el navegador recargaría la página al pulsar Enter.
    evento.preventDefault();
    if (enviando) return;
    setErrorEnvio(null);

    const correoLimpio = correo.trim();
    const siguienteError: ErroresFormulario = {
      correo: validarCorreo(correoLimpio),
      contrasena: contrasena === "" ? "Ingresa tu contraseña." : null,
    };
    setErrorFormulario(siguienteError);

    if (siguienteError.correo || siguienteError.contrasena) {
      return;
    }

    setEnviando(true);
    try {
      const { access, refresh } = await loginConCorreo(correoLimpio, contrasena);
      await loginWithTokens(access, refresh);
      navigate("/");
    } catch (error) {
      setErrorEnvio(mensajeDeError(error));
      setEnviando(false);
    }
  };

  const etiquetaOjo = mostrarContrasena
    ? "Ocultar contraseña"
    : "Mostrar contraseña";

  return (
    <form onSubmit={alEnviar} noValidate className="mt-7">
      {/* Divisor entre el acceso con Google y el acceso con correo. */}
      <div className="flex items-center gap-4">
        <span
          aria-hidden="true"
          className="h-px flex-1 bg-[#0E2A4F]/15 dark:bg-white/15"
        />
        <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-[#4B5B70] dark:text-[#7FA7CF]">
          O ENTRA CON TU CORREO
        </span>
        <span
          aria-hidden="true"
          className="h-px flex-1 bg-[#0E2A4F]/15 dark:bg-white/15"
        />
      </div>

      {/* Correo electrónico */}
      <div className="mt-6">
        <label
          htmlFor="login-email"
          className="block text-xs font-semibold uppercase tracking-[0.12em] text-[#4B5B70] dark:text-[#7FA7CF]"
        >
          Correo electrónico
        </label>
        <div
          className={`glow-field mt-2 flex items-center ${
            errorFormulario.correo ? "glow-field-error" : ""
          }`}
        >
          <input
            id="login-email"
            name="email"
            type="email"
            autoComplete="email"
            value={correo}
            onChange={(evento) => setCorreo(evento.target.value)}
            aria-invalid={errorFormulario.correo ? true : undefined}
            aria-describedby="login-email-error"
            placeholder="nombre@empresa.com"
            className="w-full bg-transparent px-4 py-3.5 text-sm text-[#0E2A4F] placeholder:text-[#5C6B80] focus:outline-none dark:text-white dark:placeholder:text-[#7FA7CF]"
          />
        </div>
        {/* El hueco del mensaje se reserva siempre para que el bloque no
            salte de alto al aparecer el error. */}
        <span id="login-email-error" className="glow-field-message">
          {errorFormulario.correo}
        </span>
      </div>

      {/* Contraseña */}
      <div className="mt-3">
        <div className="flex items-baseline justify-between gap-3">
          <label
            htmlFor="login-password"
            className="block text-xs font-semibold uppercase tracking-[0.12em] text-[#4B5B70] dark:text-[#7FA7CF]"
          >
            Contraseña
          </label>
          {/* Marcador de posición: todavía no existe una ruta de
              recuperación de contraseña en el enrutador. */}
          <button
            type="button"
            disabled
            title="Recuperación de contraseña disponible próximamente"
            className="cursor-not-allowed text-xs text-[#1D5F9E] underline decoration-[#1D5F9E]/30 underline-offset-2 dark:text-[#7FA7CF] dark:decoration-[#7FA7CF]/30"
          >
            ¿Olvidaste tu contraseña?
          </button>
        </div>
        <div
          className={`glow-field mt-2 flex items-center ${
            errorFormulario.contrasena ? "glow-field-error" : ""
          }`}
        >
          <input
            id="login-password"
            name="password"
            type={mostrarContrasena ? "text" : "password"}
            autoComplete="current-password"
            value={contrasena}
            onChange={(evento) => setContrasena(evento.target.value)}
            aria-invalid={errorFormulario.contrasena ? true : undefined}
            aria-describedby="login-password-error"
            placeholder="••••••••"
            className="w-full bg-transparent px-4 py-3.5 text-sm text-[#0E2A4F] placeholder:text-[#5C6B80] focus:outline-none dark:text-white dark:placeholder:text-[#7FA7CF]"
          />
          <button
            type="button"
            onClick={() => setMostrarContrasena((anterior) => !anterior)}
            aria-label={etiquetaOjo}
            aria-pressed={mostrarContrasena}
            title={etiquetaOjo}
            className="mr-2 flex size-9 shrink-0 items-center justify-center rounded-lg text-[#4B5B70] transition-colors hover:bg-[#0E2A4F]/5 hover:text-[#1D5F9E] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2F80C4] dark:text-[#7FA7CF] dark:hover:bg-white/10 dark:hover:text-white"
          >
            {/* EyeOff cuando la contraseña está visible (la acción es
                ocultarla) y Eye cuando está oculta (la acción es mostrarla).
                Ambos comparten el mismo trazo del ojo: lo único que cambia
                es la barra diagonal, para que la diferencia se lea de un
                vistazo a 18px. */}
            {mostrarContrasena ? (
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" />
                <circle cx="12" cy="12" r="3.2" />
                <path d="M4 20L20 4" />
              </svg>
            ) : (
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" />
                <circle cx="12" cy="12" r="3.2" />
              </svg>
            )}
          </button>
        </div>
        <span id="login-password-error" className="glow-field-message">
          {errorFormulario.contrasena}
        </span>
      </div>

      {/* Mantener la sesión / volver al inicio */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <label
          htmlFor="login-remember"
          className="flex cursor-pointer items-center gap-2 text-xs text-[#4B5B70] dark:text-[#7FA7CF]"
        >
          <input
            id="login-remember"
            name="rememberMe"
            type="checkbox"
            checked={mantenerSesion}
            onChange={(evento) => setMantenerSesion(evento.target.checked)}
            className="size-4 rounded border-[#0E2A4F]/30 text-[#1D5F9E] accent-[#1D5F9E] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#2F80C4] dark:border-white/30"
          />
          Mantener la sesión
        </label>

        {/* Ahora sí hay destino: /inicio es la landing pública. */}
        <Link
          to="/inicio"
          className="text-xs text-[#1D5F9E] underline decoration-[#1D5F9E]/30 underline-offset-2 transition-colors hover:decoration-[#1D5F9E] dark:text-[#7FA7CF] dark:decoration-[#7FA7CF]/30 dark:hover:decoration-[#7FA7CF]"
        >
          &larr; Volver al inicio
        </Link>
      </div>

      <button
        type="submit"
        disabled={enviando}
        aria-busy={enviando}
        className="glow-field mt-6 w-full disabled:cursor-not-allowed disabled:opacity-60 border-transparent bg-[#0E2A4F] px-4 py-4 text-[11px] font-semibold uppercase tracking-[0.16em] text-white focus-visible:outline-none sm:text-[12.5px] sm:tracking-[0.18em] dark:bg-white dark:text-[#0E2A4F]"
      >
        {enviando ? "Ingresando…" : "Ingresar"}
      </button>

      {/* Error del servidor: se anuncia a los lectores de pantalla. */}
      <p
        role="alert"
        aria-live="assertive"
        className="mt-3 min-h-[1.125rem] text-center text-xs text-red-600 dark:text-red-400"
      >
        {errorEnvio}
      </p>
    </form>
  );
}

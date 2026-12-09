import { useState } from "react";
import { useNavigate } from "react-router";
import { DropdownItem } from "../ui/dropdown/DropdownItem";
import { Dropdown } from "../ui/dropdown/Dropdown";
import { useAuth } from "../../context/AuthContext";
import AvatarUsuario from "../common/AvatarUsuario";

const CLASE_ITEM =
  "flex items-center gap-3 px-3 py-2 font-medium text-gray-700 rounded-lg group text-theme-sm hover:bg-gray-100 hover:text-gray-900 dark:text-gray-300 dark:hover:bg-white/5 dark:hover:text-white";

function IconoPerfil() {
  return (
    <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.8} aria-hidden="true">
      <path strokeLinecap="round" strokeLinejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
    </svg>
  );
}

function IconoConfiguracion() {
  return (
    <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.8} aria-hidden="true">
      <path strokeLinecap="round" strokeLinejoin="round" d="M10.3 4.3c.4-1.7 2.9-1.7 3.4 0a1.7 1.7 0 002.6 1.1c1.5-.9 3.3.8 2.4 2.4a1.7 1.7 0 001 2.5c1.8.4 1.8 2.9 0 3.4a1.7 1.7 0 00-1 2.5c.9 1.5-.9 3.3-2.4 2.4a1.7 1.7 0 00-2.6 1c-.4 1.8-2.9 1.8-3.4 0a1.7 1.7 0 00-2.5-1c-1.5.9-3.3-.9-2.4-2.4a1.7 1.7 0 00-1.1-2.5c-1.7-.5-1.7-3 0-3.4a1.7 1.7 0 001.1-2.5c-.9-1.6.9-3.3 2.4-2.4a1.7 1.7 0 002.5-1.1z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

function IconoSalir() {
  return (
    <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.8} aria-hidden="true">
      <path strokeLinecap="round" strokeLinejoin="round" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
    </svg>
  );
}

export default function UserDropdown() {
  const [isOpen, setIsOpen] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const cerrar = () => setIsOpen(false);

  const cerrarSesion = () => {
    cerrar();
    logout();
    navigate("/signin", { replace: true });
  };

  return (
    <div className="relative">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center gap-3 text-gray-700 dropdown-toggle dark:text-gray-300"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-label="Menú del usuario"
      >
        <AvatarUsuario tamano={40} />
        <span className="hidden sm:block font-medium text-theme-sm">{user?.name || "Usuario"}</span>
        <svg
          className={`transition-transform duration-200 ${isOpen ? "rotate-180" : ""}`}
          width="18"
          height="20"
          viewBox="0 0 18 20"
          fill="none"
          aria-hidden="true"
        >
          <path d="M4.3125 8.65625L9 13.3437L13.6875 8.65625" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>

      <Dropdown
        isOpen={isOpen}
        onClose={cerrar}
        className="absolute right-0 mt-[17px] flex w-[260px] flex-col rounded-2xl border border-gray-200 bg-white p-3 shadow-theme-lg dark:border-gray-800 dark:bg-gray-dark"
      >
        <div className="flex items-center gap-3 px-1">
          <AvatarUsuario tamano={40} />
          <div className="min-w-0">
            <span className="block truncate font-semibold text-gray-900 text-theme-sm dark:text-white">
              {user?.name || "Usuario"}
            </span>
            <span className="block truncate text-theme-xs text-gray-600 dark:text-gray-400">{user?.email || ""}</span>
            <span className="mt-0.5 block text-theme-xs font-semibold text-brand-700 dark:text-brand-300">{user?.role}</span>
          </div>
        </div>

        <ul className="flex flex-col gap-1 pt-4 pb-3 border-b border-gray-200 dark:border-gray-800">
          <li>
            <DropdownItem onItemClick={cerrar} tag="a" to="/perfil" className={CLASE_ITEM}>
              <IconoPerfil />
              Mi perfil
            </DropdownItem>
          </li>
          <li>
            <DropdownItem onItemClick={cerrar} tag="a" to="/perfil#preferencias" className={CLASE_ITEM}>
              <IconoConfiguracion />
              Configuración
            </DropdownItem>
          </li>
        </ul>
        <button type="button" onClick={cerrarSesion} className={`${CLASE_ITEM} mt-3 w-full text-left`}>
          <IconoSalir />
          Cerrar sesión
        </button>
      </Dropdown>
    </div>
  );
}

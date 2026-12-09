import React, { createContext, useContext, useState, useEffect } from 'react';
import apiClient from '../api/client';
import { rolPrincipal } from '../utils/roles';
import { borrarHistorialAsistente } from '../utils/historialAsistente';
import { obtenerFotoPerfil } from '../services/apiServices';

export type Role = 'Administrador' | 'Auditor' | 'Analista' | 'Inversionista';

/** Marca de sesión: hay que saludar al usuario recién autenticado. */
export const CLAVE_BIENVENIDA = 'gedecon-bienvenida-pendiente';

export interface User {
  id: string;
  name: string;
  email: string;
  role: Role;
  groups: string[]; // Grupos devueltos por Django
  avatar?: string;
  first_name?: string;
  last_name?: string;
  profileComplete: boolean;
  tienePassword: boolean;
  tieneFoto: boolean;
}

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  /** URL local (blob) de la foto de perfil, o null si no tiene. */
  fotoUrl: string | null;
  loginWithTokens: (access: string, refresh: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
  refrescarFoto: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [fotoUrl, setFotoUrl] = useState<string | null>(null);

  const reemplazarFoto = (nueva: string | null) => {
    setFotoUrl((anterior) => {
      if (anterior) URL.revokeObjectURL(anterior);
      return nueva;
    });
  };

  const refrescarFoto = async () => {
    try {
      const blob = await obtenerFotoPerfil();
      reemplazarFoto(URL.createObjectURL(blob));
    } catch {
      reemplazarFoto(null);
    }
  };

  const fetchMe = async () => {
    const token = localStorage.getItem('access_token');
    if (token) {
      try {
        const response = await apiClient.get('/accounts/me/');
        const data = response.data;
        
        // Rol por prioridad (Administrador > Analista > Auditor > Inversionista),
        // no el primer grupo: el orden de group_names no está garantizado.
        const userGroups: string[] = data.group_names || [];
        const mappedRole: Role = rolPrincipal(userGroups) ?? 'Inversionista';

        const loggedUser: User = {
          //id: data.id?.toString(),
          id: data.id_usuario?.toString(),
          name: data.nombre || data.first_name || data.username || data.email,
          email: data.email,
          role: mappedRole,
          groups: userGroups,
          first_name: data.nombre || data.first_name,
          last_name: data.apellido_paterno || data.last_name,
          profileComplete: !!data.profile_complete,
          tienePassword: data.tiene_password !== false,
          tieneFoto: !!data.tiene_foto,
        };

        setUser(loggedUser);
        if (loggedUser.tieneFoto) {
          void refrescarFoto();
        } else {
          reemplazarFoto(null);
        }
      } catch (error) {
        console.error("Error fetching user profile", error);
        setUser(null);
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
      }
    } else {
      setUser(null);
    }
    setIsLoading(false);
  };

  useEffect(() => {
    fetchMe();
  }, []);

  const loginWithTokens = async (access: string, refresh: string) => {
    setIsLoading(true);
    localStorage.setItem('access_token', access);
    localStorage.setItem('refresh_token', refresh);
    // El saludo se muestra una sola vez, en el primer panel tras iniciar sesión.
    sessionStorage.setItem(CLAVE_BIENVENIDA, '1');
    await fetchMe();
  };

  const logout = () => {
    const refresh = localStorage.getItem('refresh_token');
    try {
      apiClient.post('/auth/logout/', { refresh });
    } catch {
      // silent — siempre limpiamos localStorage aunque falle
    }
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    borrarHistorialAsistente();
    reemplazarFoto(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{
      user,
      isAuthenticated: !!user,
      isLoading,
      fotoUrl,
      loginWithTokens,
      logout,
      refreshUser: fetchMe,
      refrescarFoto,
    }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

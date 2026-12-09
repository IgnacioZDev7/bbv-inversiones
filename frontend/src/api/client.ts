import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios';

// URL base de la API: VITE_API_URL en el despliegue (p. ej. https://api.dominio/api/).
// Sin ella se usa /api/ del mismo origen; en desarrollo Vite lo redirige a Django
// (proxy en vite.config.ts).
const API_URL = (import.meta.env.VITE_API_URL || '/api/').replace(/\/?$/, '/');

const apiClient = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Interceptor de Request: Añade el token de acceso a las cabeceras
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    if (token) {
      config.headers['Authorization'] = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Refresh en curso compartido: varios 401 simultáneos esperan la misma
// petición, porque con la rotación activa cada refresh token sirve una sola vez.
let refrescoEnCurso: Promise<string> | null = null;

function refrescarAccessToken(refreshToken: string): Promise<string> {
  if (!refrescoEnCurso) {
    refrescoEnCurso = axios
      .post(`${API_URL}auth/token/refresh/`, { refresh: refreshToken })
      .then((response) => {
        const { access, refresh } = response.data;
        localStorage.setItem('access_token', access);
        // El backend rota el refresh token: el anterior queda en la blacklist.
        if (refresh) {
          localStorage.setItem('refresh_token', refresh);
        }
        return access as string;
      })
      .finally(() => {
        refrescoEnCurso = null;
      });
  }
  return refrescoEnCurso;
}

type ConfigConReintento = InternalAxiosRequestConfig & { _retry?: boolean };

// Interceptor de Response: Maneja el refresh automático del token si recibimos 401
apiClient.interceptors.response.use(
  (response) => {
    return response;
  },
  async (error: AxiosError) => {
    const originalRequest = error.config as ConfigConReintento | undefined;

    // Si el error es 401 Unauthorized y no hemos intentado refrescar ya
    if (error.response?.status === 401 && originalRequest && !originalRequest._retry) {
      originalRequest._retry = true;
      const refreshToken = localStorage.getItem('refresh_token');

      if (refreshToken) {
        try {
          const newAccessToken = await refrescarAccessToken(refreshToken);

          // Actualizar el header de la petición original y reintentar
          originalRequest.headers['Authorization'] = `Bearer ${newAccessToken}`;
          return apiClient(originalRequest);
        } catch (refreshError) {
          // Solo un refresh rechazado (401/400: expirado, inválido o en la blacklist)
          // cierra la sesión. Ante 429, 5xx o un error de red la sesión se conserva
          // y la petición original falla con ese error.
          const estadoRefresh = axios.isAxiosError(refreshError) ? refreshError.response?.status : undefined;
          if (estadoRefresh === 401 || estadoRefresh === 400) {
            localStorage.removeItem('access_token');
            localStorage.removeItem('refresh_token');
            window.location.href = '/signin';
          }
          return Promise.reject(refreshError);
        }
      } else {
        // No hay refresh token
        window.location.href = '/signin';
      }
    }

    return Promise.reject(error);
  }
);

export default apiClient;

import axios, { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from "axios";

// ── Types ────────────────────────────────────────────────────────────────────

export interface ApiResponse<T = unknown> {
  code: number;
  data: T;
  message: string;
  timestamp?: number;
}

// ── Axios Instance ───────────────────────────────────────────────────────────

const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1",
  timeout: 15_000,
  headers: { "Content-Type": "application/json" },
});

// ── Request Interceptor ──────────────────────────────────────────────────────

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("auth_token");
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

// ── Response Interceptor ─────────────────────────────────────────────────────

apiClient.interceptors.response.use(
  (response: AxiosResponse<ApiResponse>) => {
    return response;
  },
  (error: AxiosError<ApiResponse>) => {
    if (error.response?.status === 401) {
      if (typeof window !== "undefined") {
        localStorage.removeItem("auth_token");
        // Redirect to login page — guard against redirect loops
        if (!window.location.pathname.startsWith("/login")) {
          window.location.href = `/login?redirect=${encodeURIComponent(window.location.pathname)}`;
        }
      }
    }
    return Promise.reject(error);
  },
);

// ── Convenience Wrapper ──────────────────────────────────────────────────────

/**
 * Extract `data` from the unified response envelope.
 * Returns `response.data.data` on success, throws the whole `ApiResponse`
 * (or `AxiosError`) on failure so callers can inspect `code` and `message`.
 */
async function request<T>(config: Parameters<typeof apiClient.request>[0]): Promise<T> {
  const response = await apiClient.request<ApiResponse<T>>(config);
  const envelope = response.data;
  if (envelope.code !== 0 && envelope.code !== 200) {
    // Business-level error — reject so callers can catch it
    return Promise.reject(envelope);
  }
  return envelope.data;
}

// ── Exports ──────────────────────────────────────────────────────────────────

/**
 * Raw Axios instance — use for full control (file uploads, custom headers, etc.)
 */
export { apiClient };

/**
 * Convenience wrapper that auto-unwraps `{ code, data, message }`.
 *
 * @example
 * const users = await api.get<User[]>({ url: "/users/list", method: "POST" });
 */
export const api = {
  get<T = unknown>(url: string, params?: Record<string, unknown>): Promise<T> {
    return request<T>({ url, method: "GET", params });
  },
  post<T = unknown>(url: string, data?: unknown): Promise<T> {
    return request<T>({ url, method: "POST", data });
  },
  put<T = unknown>(url: string, data?: unknown): Promise<T> {
    return request<T>({ url, method: "PUT", data });
  },
  patch<T = unknown>(url: string, data?: unknown): Promise<T> {
    return request<T>({ url, method: "PATCH", data });
  },
  delete<T = unknown>(url: string, params?: Record<string, unknown>): Promise<T> {
    return request<T>({ url, method: "DELETE", params });
  },
};

export default apiClient;

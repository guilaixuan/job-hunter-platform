import { create } from "zustand";
import { api, type ApiResponse } from "@/lib/api-client";

// ── Types ────────────────────────────────────────────────────────────────────

export interface User {
  id: string;
  email: string;
  full_name: string;
  avatar?: string;
  role?: string;
}

interface AuthState {
  /** Current JWT token (mirrors localStorage for reactivity). */
  token: string | null;
  /** Authenticated user profile. */
  user: User | null;
  /** Derived convenience flag. */
  isAuthenticated: boolean;

  // Actions
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, name: string) => Promise<void>;
  logout: () => void;
  setUser: (user: User) => void;
}

// ── Token helpers ────────────────────────────────────────────────────────────

const TOKEN_KEY = "auth_token";

function persistToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

function loadToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

// ── Store ────────────────────────────────────────────────────────────────────

export const useAuthStore = create<AuthState>((set, get) => ({
  // Initialise from localStorage so state survives page reloads
  token: loadToken(),
  user: null,
  isAuthenticated: !!loadToken(),

  // ── Actions ──────────────────────────────────────────────────────────────

  async login(email: string, password: string) {
    const res = await api.post<{ access_token: string; user: User }>("/auth/login", {
      email,
      password,
    });
    persistToken(res.access_token);
    set({ token: res.access_token, user: res.user, isAuthenticated: true });
  },

  async register(email: string, password: string, full_name: string) {
    const res = await api.post<{ access_token: string; user: User }>("/auth/register", {
      email,
      password,
      full_name,
    });
    persistToken(res.access_token);
    set({ token: res.access_token, user: res.user, isAuthenticated: true });
  },

  logout() {
    persistToken(null);
    set({ token: null, user: null, isAuthenticated: false });
  },

  setUser(user: User) {
    set({ user });
  },
}));

import {
  createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState,
} from "react";
import { api } from "./api";
import type { TokenResponse, User } from "../types/api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login(role: string, identifier: string, password: string): Promise<void>;
  logout(): void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem("iutsos.token");
    if (!token) {
      setLoading(false);
      return;
    }
    api.get<User>("/auth/me")
      .then((r) => setUser(r.data))
      .catch(() => {
        localStorage.removeItem("iutsos.token");
        localStorage.removeItem("iutsos.user");
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(
    async (role: string, identifier: string, password: string) => {
      const res = await api.post<TokenResponse>("/auth/login", {
        role, identifier, password,
      });
      localStorage.setItem("iutsos.token", res.data.access_token);
      const me = await api.get<User>("/auth/me", {
        headers: { Authorization: `Bearer ${res.data.access_token}` },
      });
      setUser(me.data);
    },
    []
  );

  const logout = useCallback(() => {
    localStorage.removeItem("iutsos.token");
    localStorage.removeItem("iutsos.user");
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, logout }),
    [user, loading, login, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

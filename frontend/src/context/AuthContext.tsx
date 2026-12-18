import React, { createContext, useContext, useEffect, useState } from "react";
import { api, UserProfile } from "../lib/api";

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: { email: string; username: string; password: string; full_name?: string }) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("codeguard_token"));
  const [loading, setLoading] = useState<boolean>(true);

  const refreshUser = async () => {
    const saved = localStorage.getItem("codeguard_token");
    if (!saved) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await api.get<UserProfile>("/api/auth/me");
      setUser(res.data);
    } catch {
      localStorage.removeItem("codeguard_token");
      setToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.post<{ access_token: string; user: UserProfile }>("/api/auth/login", {
      email,
      password,
    });
    localStorage.setItem("codeguard_token", res.data.access_token);
    setToken(res.data.access_token);
    setUser(res.data.user);
  };

  const register = async (payload: {
    email: string;
    username: string;
    password: string;
    full_name?: string;
  }) => {
    const res = await api.post<{ access_token: string; user: UserProfile }>(
      "/api/auth/register",
      payload
    );
    localStorage.setItem("codeguard_token", res.data.access_token);
    setToken(res.data.access_token);
    setUser(res.data.user);
  };

  const logout = () => {
    localStorage.removeItem("codeguard_token");
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

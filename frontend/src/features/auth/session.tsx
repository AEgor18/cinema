"use client";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api, ApiError } from "@/shared/api/client";

type Tokens = { access_token: string; refresh_token: string };
type Session = {
  signedIn: boolean;
  ready: boolean;
  login: (identifier: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  request: <T>(path: string, options?: RequestInit) => Promise<T>;
};
const Context = createContext<Session | null>(null);
const key = "cinema.session";

export function SessionProvider({ children }: { children: ReactNode }) {
  const [signedIn, setSignedIn] = useState(false);
  const [ready, setReady] = useState(false);
  const tokens = useRef<Tokens | null>(null);
  const refresh = useRef<Promise<Tokens> | null>(null);
  const save = useCallback((next: Tokens | null) => {
    tokens.current = next;
    if (next) sessionStorage.setItem(key, JSON.stringify(next));
    else sessionStorage.removeItem(key);
    setSignedIn(Boolean(next));
  }, []);
  useEffect(() => {
    try {
      save(JSON.parse(sessionStorage.getItem(key) ?? "null"));
    } catch {
      save(null);
    }
    setReady(true);
  }, [save]);
  const login = useCallback(
    async (identifier: string, password: string) => {
      const identity = identifier.includes("@")
        ? { email: identifier }
        : { username: identifier };
      save(
        await api<Tokens>("/auth/login", {
          method: "POST",
          body: JSON.stringify({ ...identity, password }),
        }),
      );
    },
    [save],
  );
  const logout = useCallback(async () => {
    const current = tokens.current;
    if (!current) return;
    try {
      await api("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: current.refresh_token }),
      });
    } finally {
      save(null);
    }
  }, [save]);
  const request = useCallback(
    async <T,>(path: string, options?: RequestInit): Promise<T> => {
      const current = tokens.current;
      if (!current) throw new ApiError(401, "Войдите в аккаунт.");
      try {
        return await api<T>(path, options, current.access_token);
      } catch (error) {
        if (
          !(error instanceof ApiError) ||
          error.status !== 401 ||
          !tokens.current
        )
          throw error;
        if (tokens.current !== current)
          return api<T>(path, options, tokens.current.access_token);
        refresh.current ??= api<Tokens>("/auth/refresh", {
          method: "POST",
          body: JSON.stringify({ refresh_token: current.refresh_token }),
        })
          .then((next) => {
            if (tokens.current === current) save(next);
            return next;
          })
          .catch((reason) => {
            if (
              tokens.current === current &&
              reason instanceof ApiError &&
              reason.status === 401
            )
              save(null);
            throw reason;
          })
          .finally(() => {
            refresh.current = null;
          });
        const next = await refresh.current;
        if (tokens.current !== next)
          throw new ApiError(401, "Войдите в аккаунт.");
        return api<T>(path, options, next.access_token);
      }
    },
    [save],
  );
  return (
    <Context.Provider value={{ signedIn, ready, login, logout, request }}>
      {children}
    </Context.Provider>
  );
}
export function useSession() {
  const session = useContext(Context);
  if (!session) throw new Error("SessionProvider is missing");
  return session;
}

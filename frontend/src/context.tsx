import { Alert, Snackbar } from "@mui/material";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, setUnauthorizedHandler, type EventItem, type User } from "./api";

/* ---------------- Oturum ---------------- */
interface AuthCtx {
  user: User | null;
  loading: boolean;
  login: (u: string, p: string) => Promise<void>;
  logout: () => Promise<void>;
  isAdmin: boolean;
}
const Auth = createContext<AuthCtx>(null!);
export const useAuth = () => useContext(Auth);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    api<User>("/api/auth/me").then(setUser).catch(() => setUser(null)).finally(() => setLoading(false));
  }, []);

  const login = async (username: string, password: string) => {
    const r = await api<{ user: User }>("/api/auth/login", { json: { username, password } });
    setUser(r.user);
  };
  const logout = async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
  };
  return (
    <Auth.Provider value={{ user, loading, login, logout, isAdmin: user?.role === "admin" }}>{children}</Auth.Provider>
  );
}

/* ---------------- Bildirim ---------------- */
type Toast = { id: number; msg: string; severity: "success" | "error" | "info" | "warning" };
const ToastCtx = createContext<(msg: string, severity?: Toast["severity"]) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast | null>(null);
  const show = useCallback((msg: string, severity: Toast["severity"] = "success") => {
    setToast({ id: Date.now(), msg, severity });
  }, []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      <Snackbar
        key={toast?.id}
        open={!!toast}
        autoHideDuration={4000}
        onClose={() => setToast(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
      >
        <Alert severity={toast?.severity ?? "info"} variant="filled" onClose={() => setToast(null)}>
          {toast?.msg}
        </Alert>
      </Snackbar>
    </ToastCtx.Provider>
  );
}

/** Hata yakalayıp bildirim gösteren sarmalayıcı */
export function useRun() {
  const toast = useToast();
  return useCallback(
    async <T,>(fn: () => Promise<T>, ok?: string): Promise<T | undefined> => {
      try {
        const r = await fn();
        if (ok) toast(ok);
        return r;
      } catch (e: any) {
        toast(e?.message ?? String(e), "error");
        return undefined;
      }
    },
    [toast],
  );
}

/* ---------------- Canlı olaylar (WebSocket) ---------------- */
type Listener = (ev: EventItem) => void;
interface LiveCtx { connected: boolean; subscribe: (fn: Listener) => () => void }
const Live = createContext<LiveCtx>({ connected: false, subscribe: () => () => {} });
export const useLive = () => useContext(Live);

export function LiveProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const toast = useToast();
  const [connected, setConnected] = useState(false);
  const listeners = useRef(new Set<Listener>());

  useEffect(() => {
    if (!user) return;
    let ws: WebSocket | null = null;
    let stopped = false;
    let timer: number | undefined;
    const connect = () => {
      ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/ws`);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!stopped) timer = window.setTimeout(connect, 3000);
      };
      ws.onmessage = (m) => {
        const msg = JSON.parse(m.data);
        if (msg.type !== "event") return;
        const ev = msg.data as EventItem;
        if (ev.decision === "suspicious" && !ev.resolved) toast(`Şüpheli geçiş: ${ev.read_text}`, "warning");
        listeners.current.forEach((fn) => fn(ev));
      };
    };
    connect();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      ws?.close();
    };
  }, [user, toast]);

  const subscribe = useCallback((fn: Listener) => {
    listeners.current.add(fn);
    return () => { listeners.current.delete(fn); };
  }, []);

  return <Live.Provider value={{ connected, subscribe }}>{children}</Live.Provider>;
}

// Backend API istemcisi ve tipler

export type Decision = "auto_open" | "manual_open" | "suspicious" | "denied" | "logged";

export interface User { id: number; username: string; role: "admin" | "guard" | "resident"; active: boolean }

export interface EventItem {
  id: number;
  gate_id: string;
  ts: string;
  direction: "entry" | "exit";
  read_text: string;
  score: number;
  decision: Decision;
  candidate_kind: "vehicle" | "guest" | "blacklist" | null;
  candidate_ref_id: number | null;
  candidate_plate: string | null;
  vehicle_id: number | null;
  unit_label?: string;
  owner_name?: string;
  decided_by: string;
  reasons: Record<string, any>;
  snapshot_path: string | null;
  crop_path: string | null;
  relay_ok: boolean | null;
  frames?: PassFrame[] | null;   // geçişte modele verilen kareler
  motion_at?: string | null;
  opened_at?: string | null;
  first_plate_s?: number | null; // ilk hareketten plakanın ilk görüldüğü kareye (sn)
  recognize_s?: number | null;   // ilk hareketten karara (sn)
  wait_s?: number | null;        // ilk hareketten bariyerin açılmasına (sn): kapıda bekleme
  resolved: boolean;
  note: string;
}

/** Geçişte modele verilen bir kare. t: ilk hareketten sn; text yoksa bu karede plaka bulunamadı. */
export interface PassFrame { path: string; t: number; text?: string; conf?: number; box?: number[]; best?: boolean }
export interface FrameRead { id: number; frame_idx: number; text: string; char_confs: number[]; box: number[] | null }
export interface Label { id: number; event_id: number; vote: "yes" | "no" | "fix"; true_plate: string | null; source: string; ts: string }

export interface Unit { id: number; block: string; number: string; owner_name: string; phone: string; note: string; vehicle_count?: number }

export interface Vehicle {
  id: number; plate: string; unit_id: number | null; make_model: string; color: string; vtype: string;
  active: boolean; t_high_override: number | null; cover_event_id: number | null; note: string;
  valid_tr?: boolean; presence?: "inside" | "outside" | "unknown"; unit_label?: string; owner_name?: string; last_seen?: string | null;
}

export interface Guest {
  id: number; plate: string; unit_id: number | null; kind: "single" | "timed"; valid_from: string;
  valid_to: string | null; remaining_uses: number | null; status: string; note: string; created_at: string;
}

export interface BlacklistItem { id: number; plate: string; note: string; created_at: string }

/** Kara liste alarmı (karar motorunun blacklist kuralı, puan şüpheli eşiğini geçtiyse). */
export const blacklistAlarm = (e: EventItem) =>
  e.candidate_kind === "blacklist" && (e.reasons?.rules ?? []).some((r: any) => r.rule === "blacklist" && r.alarm);

export interface Gate {
  id: string; name: string; direction: string; open_on_exit: boolean; enabled: boolean;
  door: string; parking: string; camera_online: boolean; camera_configured: boolean; relay_url: string; relay_online: boolean;
  relay_status: any; last_event_id: number | null; stats: { bursts: number; events: number; last_ms: number } | null;
  motion: number | null;
}

export interface GateCfg {
  id: string; name: string; direction: "entry" | "exit" | "both"; open_on_exit: boolean; block_wrong_way: boolean; enabled: boolean;
  door: string; parking: string;
  camera: {
    sub_url: string; main_url: string; roi: [number, number][]; motion_threshold: number;
    burst_frames: number; burst_interval_s: number; min_reads: number;
  };
  relay: { url: string; token: string; pulse_ms: number; timeout_s: number };
}

export interface Parking { id: string; name: string; capacity: number }
export interface Occupancy extends Parking { inside: number; vehicles: number; guests: number; free: number | null }

export interface CameraTest { ok: boolean; error?: string; width?: number; height?: number; image?: string | null }

export const fmtSecs = (s: number | null | undefined) => (s == null ? "" : `${s.toFixed(1)} sn`);

export interface DecisionCfg {
  t_high: number; t_low: number; guest_t_high: number | null; margin_min: number; min_matching_chars: number;
  require_city_code: boolean; cooldown_s: number; anti_passback: boolean; weights: { ocr: number; consistency: number };
}

export interface SystemStatus {
  uptime_s: number; version: string; alpr: string; alpr_available: boolean; dev_mode: boolean;
  retention_days: number; rss_mb?: number; cpu_percent?: number;
  proc_cpu_percent?: number; mem_percent?: number; mem_total_mb?: number;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) { onUnauthorized = fn; }

type Opts = { method?: string; json?: unknown; body?: BodyInit };

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const init: RequestInit = { credentials: "same-origin", method: opts.method ?? "GET", headers: {} };
  if (opts.json !== undefined) {
    init.body = JSON.stringify(opts.json);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
    if (!opts.method) init.method = "POST";
  } else if (opts.body) {
    init.body = opts.body;
    if (!opts.method) init.method = "POST";
  }
  const r = await fetch(path, init);
  if (r.status === 401 && !path.startsWith("/api/auth/")) onUnauthorized();
  const ct = r.headers.get("content-type") ?? "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    const d = (data as any)?.detail;
    const msg = typeof d === "string" ? d : d ? JSON.stringify(d) : r.statusText;
    throw new ApiError(r.status, msg);
  }
  return data as T;
}

export const imageUrl = (p: string | null | undefined) => (p ? `/api/images/${p}` : undefined);

export function prettyPlate(p: string | null | undefined): string {
  if (!p) return "";
  const m = /^(\d{2})([A-Z]{1,3})(\d{2,5})$/.exec(p);
  return m ? `${m[1]} ${m[2]} ${m[3]}` : p;
}

export function fmtTime(t: string | null | undefined): string {
  if (!t) return "";
  const iso = /Z$|[+-]\d\d:\d\d$/.test(t) ? t : t + "Z";
  return new Date(iso).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "medium" });
}

export const DECISION_LABEL: Record<Decision, string> = {
  auto_open: "Otomatik açıldı",
  manual_open: "Elle açıldı",
  suspicious: "Şüpheli",
  denied: "Reddedildi",
  logged: "Kaydedildi",
};

export const DIRECTION_LABEL: Record<string, string> = { entry: "Giriş", exit: "Çıkış" };

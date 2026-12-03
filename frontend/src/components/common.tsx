import { Box, Chip, TableCell, TableSortLabel, type ChipProps } from "@mui/material";
import { useState, type ReactNode } from "react";
import { DECISION_LABEL, imageUrl, prettyPlate, type Decision } from "../api";

/** Türk plakası görünümünde etiket */
export function Plate({ value, size = "md" }: { value: string | null | undefined; size?: "sm" | "md" | "lg" }) {
  if (!value) return <Box component="span" sx={{ color: "text.disabled" }}>—</Box>;
  const fs = { sm: 12, md: 14, lg: 20 }[size];
  return (
    <Box
      component="span"
      sx={{
        display: "inline-flex", alignItems: "stretch", border: "2px solid #111", borderRadius: "4px",
        bgcolor: "#fff", color: "#111", fontFamily: "ui-monospace, Consolas, monospace", fontWeight: 700,
        fontSize: fs, letterSpacing: 1, lineHeight: 1.5, whiteSpace: "nowrap", overflow: "hidden",
      }}
    >
      <Box component="span" sx={{ bgcolor: "#1e40af", color: "#fff", fontSize: fs * 0.55, px: 0.4,
        display: "flex", alignItems: "flex-end", pb: 0.2 }}>TR</Box>
      <Box component="span" sx={{ px: 1 }}>{prettyPlate(value)}</Box>
    </Box>
  );
}

const DECISION_COLOR: Record<Decision, ChipProps["color"]> = {
  auto_open: "success", manual_open: "success", suspicious: "warning", denied: "error", logged: "default",
};

export function DecisionChip({ value }: { value: Decision }) {
  return <Chip size="small" color={DECISION_COLOR[value]} label={DECISION_LABEL[value] ?? value} />;
}

export function StatusChip({ ok, label }: { ok: boolean; label: string }) {
  return <Chip size="small" variant="outlined" color={ok ? "success" : "error"} label={label} />;
}

export function Thumb({ path, height = 64, width }: { path: string | null | undefined; height?: number; width?: number }) {
  const src = imageUrl(path);
  if (!src) return null;
  return (
    <Box component="img" src={src} loading="lazy" alt=""
      sx={{ height, width: width ?? "auto", maxWidth: "100%", alignSelf: "flex-start", objectFit: "cover", borderRadius: 1, bgcolor: "action.hover", display: "block" }} />
  );
}

export function ReadText({ value }: { value: string }) {
  return <Box component="span" sx={{ fontFamily: "ui-monospace, Consolas, monospace", color: "text.secondary" }}>{value || "—"}</Box>;
}

/** Türkçe + doğal sıralama: "A 2" < "A 10", "Ç" doğru yerde. */
/** Eşleşen aracın sahibi ve dairesi: plakayı ezbere bilmeyen görevli isimden tanısın. */
export function Owner({ e }: { e: { owner_name?: string; unit_label?: string; candidate_kind?: string | null } }) {
  if (!e.owner_name && !e.unit_label) return <Box component="span" sx={{ color: "text.disabled" }}>—</Box>;
  return (
    <Box component="span" sx={{ whiteSpace: "nowrap" }}>
      {e.owner_name}
      <Box component="span" sx={{ color: "text.secondary", ml: e.owner_name ? 0.75 : 0 }}>
        {e.unit_label}{e.candidate_kind === "guest" && " · misafir"}
      </Box>
    </Box>
  );
}

export const natCmp = new Intl.Collator("tr", { numeric: true, sensitivity: "base" }).compare;

const isEmpty = (v: unknown) => v == null || v === "";

/** Tablo sıralaması: başlığa tıkla → artan/azalan. Boş değerler her iki yönde de en sonda. */
export function useSort<T>(rows: T[], keys: Record<string, (r: T) => unknown>, init: string) {
  const [s, setS] = useState({ key: init, asc: true });
  const get = keys[s.key];
  const sorted = [...rows].sort((a, b) => {
    const x = get(a), y = get(b);
    if (isEmpty(x) || isEmpty(y)) return Number(isEmpty(x)) - Number(isEmpty(y));
    const c = typeof x === "number" && typeof y === "number" ? x - y : natCmp(String(x), String(y));
    return s.asc ? c : -c;
  });
  const head = (key: string, label: ReactNode) => (
    <TableCell sortDirection={s.key === key ? (s.asc ? "asc" : "desc") : false}>
      <TableSortLabel active={s.key === key} direction={s.key === key && !s.asc ? "desc" : "asc"}
        onClick={() => setS((p) => ({ key, asc: p.key === key ? !p.asc : true }))}>{label}</TableSortLabel>
    </TableCell>
  );
  return { sorted, head };
}

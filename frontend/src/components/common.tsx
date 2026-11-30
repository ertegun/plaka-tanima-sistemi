import { Box, Chip, type ChipProps } from "@mui/material";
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
      sx={{ height, width: width ?? "auto", maxWidth: "100%", alignSelf: "flex-start", objectFit: "cover", borderRadius: 1, bgcolor: "grey.200", display: "block" }} />
  );
}

export function ReadText({ value }: { value: string }) {
  return <Box component="span" sx={{ fontFamily: "ui-monospace, Consolas, monospace", color: "text.secondary" }}>{value || "—"}</Box>;
}

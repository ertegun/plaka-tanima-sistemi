import {
  Box, Button, Card, CardContent, Chip, Divider, LinearProgress, Stack, TextField, Typography,
} from "@mui/material";
import { useCallback, useEffect, useState } from "react";
import { api, fmtTime, type EventItem } from "../api";
import { useRun } from "../context";
import { DecisionChip, Owner, Plate, ReadText, Thumb } from "../components/common";
import EventDetail from "../components/EventDetail";

interface Stats { by_vote: Record<string, number>; labeled: number; events_with_read: number }

/** M8: "Görseldeki plaka aday mı?" — admin oylaması. Evet = aday doğru; okunan doğruysa okunan düzeltme olarak kaydedilir. */
export default function Labeling() {
  const [items, setItems] = useState<EventItem[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [fix, setFix] = useState<Record<number, string>>({});
  const [detail, setDetail] = useState<number | null>(null);
  const run = useRun();

  const load = useCallback(async () => {
    const [d, s] = await Promise.all([
      api<{ items: EventItem[] }>("/api/events?unlabeled=true&decision=suspicious,auto_open,denied,manual_open&limit=30"),
      api<Stats>("/api/labels/stats"),
    ]);
    setItems(d.items);
    setStats(s);
  }, []);
  useEffect(() => { load().catch(() => {}); }, [load]);

  const vote = useCallback(async (id: number, v: "yes" | "no" | "fix", plate?: string) => {
    const r = await run(() => api(`/api/events/${id}/label`, { json: { vote: v, true_plate: v === "fix" ? plate : null } }));
    if (r) { setItems((x) => x.filter((e) => e.id !== id)); api<Stats>("/api/labels/stats").then(setStats).catch(() => {}); }
  }, [run]);

  // Okunan doğru ama aday farklı: okunanı gerçek plaka olarak kaydet
  const readOk = (e: EventItem) => !!e.read_text && e.read_text.length >= 5 && e.read_text !== e.candidate_plate;

  // Klavye: E = aday doğru, O = okunan doğru, H = hayır (ilk kart)
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).tagName === "INPUT" || !items.length || detail !== null) return;
      const first = items[0];
      if (e.key.toLowerCase() === "e" && first.candidate_plate) vote(first.id, "yes");
      if (e.key.toLowerCase() === "o" && readOk(first)) vote(first.id, "fix", first.read_text);
      if (e.key.toLowerCase() === "h") vote(first.id, "no");
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [items, vote, detail]);

  const pct = stats && stats.events_with_read ? (100 * stats.labeled) / stats.events_with_read : 0;

  return (
    <Card>
      <CardContent>
        <Stack direction="row" spacing={2} sx={{ alignItems: "center", mb: 1 }}>
          <Typography variant="h6" sx={{ flex: 1 }}>Etiketleme</Typography>
          {stats && (
            <Stack direction="row" spacing={1}>
              <Chip size="small" label={`Etiketli ${stats.labeled} / ${stats.events_with_read}`} />
              <Chip size="small" color="success" variant="outlined" label={`Evet ${stats.by_vote.yes ?? 0}`} />
              <Chip size="small" color="error" variant="outlined" label={`Hayır ${stats.by_vote.no ?? 0}`} />
              <Chip size="small" color="info" variant="outlined" label={`Düzeltme ${stats.by_vote.fix ?? 0}`} />
            </Stack>
          )}
        </Stack>
        <LinearProgress variant="determinate" value={pct} sx={{ mb: 1 }} />
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Görseldeki plakaya bakın: <b>Aday doğru</b> (E) görseldeki plaka adayla aynıysa; aday yanlış ama <b>Okunan doğru</b> (O)
          ise onu seçin; ikisi de yanlışsa doğru plakayı yazıp <b>Düzelt</b>. <b>Hayır</b> (H) sadece plaka okunamıyorsa: gerçek plaka
          bilinmediği için model eğitiminde kullanılamaz. Bu etiketler modelin Türk plakalarıyla eğitilmesinde ve eşiklerin ayarlanmasında kullanılır.
        </Typography>

        <Stack divider={<Divider />} spacing={1.5}>
          {items.map((e, i) => (
            <Stack key={e.id} direction={{ xs: "column", md: "row" }} spacing={2} sx={{ alignItems: { md: "center" }, bgcolor: i === 0 ? "action.hover" : undefined, p: 1, borderRadius: 1 }}>
              <Box sx={{ cursor: "pointer" }} onClick={() => setDetail(e.id)}>
                <Thumb path={e.snapshot_path ?? e.crop_path} height={90} width={160} />
              </Box>
              <Stack spacing={0.5} sx={{ flex: 1, minWidth: 0 }}>
                <Thumb path={e.crop_path} height={44} />
                <Typography variant="body2">Okunan: <ReadText value={e.read_text} /></Typography>
                <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                  <Typography variant="body2">Aday:</Typography><Plate value={e.candidate_plate} size="sm" />
                  <Typography variant="body2"><Owner e={e} /></Typography>
                  <DecisionChip value={e.decision} />
                  <Typography variant="caption" color="text.secondary">{e.score.toFixed(2)} · {fmtTime(e.ts)}</Typography>
                </Stack>
              </Stack>
              <Stack direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap", rowGap: 1 }}>
                <Button variant="contained" color="success" disabled={!e.candidate_plate} onClick={() => vote(e.id, "yes")}>Aday doğru</Button>
                <Button variant="contained" color="info" disabled={!readOk(e)} onClick={() => vote(e.id, "fix", e.read_text)}>Okunan doğru</Button>
                <Button variant="contained" color="error" onClick={() => vote(e.id, "no")}>Hayır</Button>
                <TextField size="small" placeholder="Doğru plaka" sx={{ width: 140 }} value={fix[e.id] ?? ""}
                  onChange={(x) => setFix((f) => ({ ...f, [e.id]: x.target.value.toUpperCase() }))}
                  onKeyDown={(x) => x.key === "Enter" && (fix[e.id] ?? "").length >= 5 && vote(e.id, "fix", fix[e.id])} />
                <Button variant="outlined" disabled={(fix[e.id] ?? "").length < 5} onClick={() => vote(e.id, "fix", fix[e.id])}>Düzelt</Button>
              </Stack>
            </Stack>
          ))}
          {items.length === 0 && <Typography color="text.secondary" sx={{ textAlign: "center", py: 4 }}>Etiketlenecek geçiş yok 🎉</Typography>}
        </Stack>
      </CardContent>
      <EventDetail id={detail} onClose={() => setDetail(null)} ids={items.map((e) => e.id)} onNav={setDetail} onChanged={load} />
    </Card>
  );
}

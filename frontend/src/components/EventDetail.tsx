import {
  Alert, Box, Button, Chip, Dialog, DialogContent, DialogTitle, Grid, IconButton, Stack, Table, TableBody,
  TableCell, TableHead, TableRow, TextField, Typography,
} from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import { useEffect, useState } from "react";
import { api, DIRECTION_LABEL, fmtSecs, fmtTime, imageUrl, type EventItem, type FrameRead, type Label } from "../api";
import { useAuth, useRun } from "../context";
import { DecisionChip, Owner, Plate, ReadText } from "./common";
import FramePlayer from "./FramePlayer";

interface Detail { event: EventItem; reads: FrameRead[]; labels: Label[] }

const VOTE_LABEL: Record<string, string> = { yes: "Evet", no: "Hayır", fix: "Düzeltme" };

export default function EventDetail({ id, onClose, onChanged, ids, onNav }: {
  id: number | null; onClose: () => void; onChanged?: () => void;
  ids?: number[]; onNav?: (id: number) => void; // listedeki sıra: önceki/sonraki gezinme
}) {
  const [d, setD] = useState<Detail | null>(null);
  const [fix, setFix] = useState("");
  const { isAdmin } = useAuth();
  const run = useRun();

  const load = () => { if (id) api<Detail>(`/api/events/${id}`).then(setD).catch(() => setD(null)); };
  useEffect(() => { setD(null); setFix(""); load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  const idx = id !== null && ids ? ids.indexOf(id) : -1;
  const prev = idx > 0 ? ids![idx - 1] : null;
  const next = idx >= 0 && idx < ids!.length - 1 ? ids![idx + 1] : null;
  useEffect(() => {
    if (id === null || !onNav) return;
    const h = (ev: KeyboardEvent) => {
      if ((ev.target as HTMLElement).tagName === "INPUT") return;
      const to = ev.key === "ArrowLeft" ? prev : ev.key === "ArrowRight" ? next : null;
      if (to !== null) { ev.preventDefault(); onNav(to); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [id, prev, next, onNav]);

  const label = async (vote: "yes" | "no" | "fix") => {
    const r = await run(() => api(`/api/events/${id}/label`, { json: { vote, true_plate: vote === "fix" ? fix : null } }), "Etiket kaydedildi");
    if (r) { load(); onChanged?.(); }
  };

  const e = d?.event;
  const r = e?.reasons ?? {};
  return (
    <Dialog open={id !== null} onClose={onClose} maxWidth="lg" fullWidth
      sx={{ "& .MuiDialog-container": { alignItems: "flex-start" } }}>{/* üste yaslı: geçişte içerik boyu değişince başlık kaymasın */}
      <DialogTitle sx={{ display: "grid", gridTemplateColumns: "1fr auto 1fr", alignItems: "center", gap: 1 }}>
        <span>Olay #{id}</span>
        <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
          {onNav && <>
            <Button size="small" disabled={prev === null} onClick={() => onNav(prev!)}>← Önceki</Button>
            <Typography variant="caption" color="text.secondary">{idx >= 0 ? `${idx + 1} / ${ids!.length}` : ""}</Typography>
            <Button size="small" disabled={next === null} onClick={() => onNav(next!)}>Sonraki →</Button>
          </>}
        </Stack>
        <IconButton aria-label="Kapat" onClick={onClose} sx={{ justifySelf: "end" }}><CloseIcon /></IconButton>
      </DialogTitle>
      <DialogContent dividers>
        {!e ? <Typography color="text.secondary">Yükleniyor…</Typography> : (
          <Stack spacing={2}>
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, md: 7 }}>
                {e.frames?.length
                  ? <FramePlayer frames={e.frames} readText={e.read_text} />
                  : e.snapshot_path
                    ? <Box component="img" src={imageUrl(e.snapshot_path)} sx={{ width: "100%", borderRadius: 1 }} />
                    : <Alert severity="info">Görüntü yok</Alert>}
                {e.crop_path && <Box component="img" src={imageUrl(e.crop_path)} sx={{ mt: 1, height: 64, borderRadius: 1 }} />}
              </Grid>
              <Grid size={{ xs: 12, md: 5 }}>
                <Table size="small">
                  <TableBody>
                    {[
                      ["Zaman", fmtTime(e.ts)],
                      ["Kapı / yön", `${e.gate_id} · ${DIRECTION_LABEL[e.direction] ?? e.direction}`],
                      ["Okunan", <><ReadText value={e.read_text} />{e.reasons?.read_tr && (
                        <Typography component="span" variant="body2" color="text.secondary"> → TR formatı: <ReadText value={e.reasons.read_tr} /></Typography>
                      )}</>],
                      ["Eşleşen", <><Plate value={e.candidate_plate} /> {e.candidate_kind === "guest" && <Chip size="small" label="misafir" />}</>],
                      ["Sahip / daire", <Owner e={{ ...e, candidate_kind: null }} />],
                      ["Puan", e.score?.toFixed(3)],
                      ["Karar", <><DecisionChip value={e.decision} /> {e.relay_ok === false && <Chip size="small" color="error" label="röle hatası" />}</>],
                      ["Karar veren", e.decided_by],
                      ...(e.motion_at ? [["Kapıda süre", <>
                        <div>İlk hareket: {fmtTime(e.motion_at)}</div>
                        {e.first_plate_s != null && <div>Plaka ilk görüldü: +{fmtSecs(e.first_plate_s)}</div>}
                        <div>Karar: +{fmtSecs(e.recognize_s)}{e.first_plate_s != null && e.recognize_s != null && (
                          <Typography component="span" variant="body2" color="text.secondary"> (tanıma {fmtSecs(e.recognize_s - e.first_plate_s)})</Typography>
                        )}</div>
                        <div>Bariyer açılışı: {e.wait_s != null ? <b>+{fmtSecs(e.wait_s)}</b> : <Typography component="span" variant="body2" color="text.secondary">açılmadı</Typography>}</div>
                      </>]] : []),
                      ...(e.note ? [["Not", e.note]] : []),
                      ["Etiketler", d.labels.length ? d.labels.map((l) => (
                        <div key={l.id}>{VOTE_LABEL[l.vote]} {l.true_plate && <Plate value={l.true_plate} size="sm" />} <Typography component="span" variant="caption" color="text.secondary">({l.source})</Typography></div>
                      )) : <Typography variant="body2" color="text.secondary">yok</Typography>],
                    ].map(([k, v], i) => (
                      <TableRow key={i}><TableCell sx={{ color: "text.secondary", width: 120 }}>{k}</TableCell><TableCell>{v}</TableCell></TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Grid>
            </Grid>

            {isAdmin && e.read_text && (
              <Alert severity="info" icon={false}>
                <Stack direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap", rowGap: 1 }}>
                  <Typography>Bu araç <Plate value={e.candidate_plate} size="sm" /> mıydı?</Typography>
                  <Button size="small" variant="contained" color="success" disabled={!e.candidate_plate} onClick={() => label("yes")}>Evet</Button>
                  <Button size="small" variant="contained" color="error" onClick={() => label("no")}>Hayır</Button>
                  <TextField size="small" placeholder="Doğru plaka" value={fix} onChange={(x) => setFix(x.target.value.toUpperCase())} />
                  <Button size="small" variant="outlined" disabled={fix.length < 5} onClick={() => label("fix")}>Düzelt</Button>
                </Stack>
              </Alert>
            )}

            {r.top?.length > 0 && (
              <Box>
                <Typography variant="subtitle2" gutterBottom>Adaylar</Typography>
                <Table size="small">
                  <TableHead><TableRow><TableCell>Plaka</TableCell><TableCell>Tür</TableCell><TableCell>Benzerlik</TableCell><TableCell>Tam tutan</TableCell></TableRow></TableHead>
                  <TableBody>
                    {r.top.map((t: any, i: number) => (
                      <TableRow key={i}><TableCell><Plate value={t.plate} size="sm" /></TableCell><TableCell>{t.kind === "guest" ? "misafir" : "araç"}</TableCell><TableCell>{t.sim}</TableCell><TableCell>{t.exact}</TableCell></TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Box>
            )}

            {d.reads.length > 0 && (
              <Box>
                <Typography variant="subtitle2" gutterBottom>Kare okumaları ({d.reads.length})</Typography>
                <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap", rowGap: 1 }}>
                  {d.reads.map((x) => <Chip key={x.id} size="small" variant="outlined" label={x.text} sx={{ fontFamily: "monospace" }} />)}
                </Stack>
              </Box>
            )}

            <Box>
              <Typography variant="subtitle2" gutterBottom>Karar gerekçesi</Typography>
              <Box component="pre" sx={{ bgcolor: "action.hover", border: 1, borderColor: "divider", borderRadius: 1, p: 1.5, m: 0, fontSize: 12, maxHeight: 260, overflow: "auto" }}>
                {JSON.stringify(r, null, 2)}
              </Box>
            </Box>
          </Stack>
        )}
      </DialogContent>
    </Dialog>
  );
}

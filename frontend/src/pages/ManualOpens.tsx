import { Box, Button, Card, CardActionArea, CardContent, Chip, Grid, MenuItem, Stack, TablePagination, TextField, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, fmtTime, imageUrl, type EventItem, type Gate } from "../api";
import EventDetail from "../components/EventDetail";
import { Owner, Plate } from "../components/common";

/** Elle açılan bariyerlerin fotoğraflı ve saatli raporu (Canlı'daki buton + şüpheli kuyruğundan onay). */
export default function ManualOpens() {
  const [sp, setSp] = useSearchParams();
  const [gates, setGates] = useState<Gate[]>([]);
  const [data, setData] = useState<{ total: number; items: EventItem[] }>({ total: 0, items: [] });
  const [detail, setDetail] = useState<number | null>(null);
  const page = Number(sp.get("page") ?? 0);
  const rows = Number(sp.get("rows") ?? 24);
  const gateName = (id: string) => gates.find((g) => g.id === id)?.name ?? id;

  useEffect(() => { api<Gate[]>("/api/gates").then(setGates).catch(() => {}); }, []);
  useEffect(() => {
    const qs = new URLSearchParams({ decision: "manual_open", limit: String(rows), offset: String(page * rows) });
    for (const k of ["gate_id", "since", "until"]) { const v = sp.get(k); if (v) qs.set(k, v); }
    api<{ total: number; items: EventItem[] }>(`/api/events?${qs}`).then(setData).catch(() => {});
  }, [sp, page, rows]);

  const set = (k: string, v: string) => {
    const n = new URLSearchParams(sp);
    if (v) n.set(k, v); else n.delete(k);
    n.delete("page");
    setSp(n);
  };

  return (
    <Card>
      <CardContent>
        <Stack direction="row" spacing={1.5} sx={{ mb: 2, alignItems: "center", flexWrap: "wrap", rowGap: 1.5 }}>
          <Typography variant="h6" sx={{ flex: 1 }}>Manuel Bariyer Açma Raporu <Typography component="span" color="text.secondary">({data.total} kayıt)</Typography></Typography>
          <TextField size="small" select label="Kapı" value={sp.get("gate_id") ?? ""} onChange={(e) => set("gate_id", e.target.value)} sx={{ minWidth: 140 }}>
            <MenuItem value="">Tümü</MenuItem>
            {gates.map((g) => <MenuItem key={g.id} value={g.id}>{g.name}</MenuItem>)}
          </TextField>
          <TextField size="small" type="date" label="Başlangıç" value={sp.get("since")?.slice(0, 10) ?? ""}
            onChange={(e) => set("since", e.target.value ? `${e.target.value}T00:00:00` : "")} slotProps={{ inputLabel: { shrink: true } }} />
          <TextField size="small" type="date" label="Bitiş" value={sp.get("until")?.slice(0, 10) ?? ""}
            onChange={(e) => set("until", e.target.value ? `${e.target.value}T23:59:59` : "")} slotProps={{ inputLabel: { shrink: true } }} />
          <Button color="inherit" onClick={() => setSp(new URLSearchParams())}>Temizle</Button>
        </Stack>

        <Grid container spacing={2}>
          {data.items.map((e) => {
            const img = imageUrl(e.snapshot_path ?? e.crop_path);
            return (
              <Grid key={e.id} size={{ xs: 12, sm: 6, md: 4, lg: 3 }}>
                <Card variant="outlined">
                  <CardActionArea onClick={() => setDetail(e.id)}>
                    <Box sx={{ aspectRatio: "16/9", bgcolor: "#111", display: "grid", placeItems: "center" }}>
                      {img
                        ? <Box component="img" src={img} loading="lazy" alt="" sx={{ width: "100%", height: "100%", objectFit: "cover" }} />
                        : <Typography sx={{ color: "grey.500" }}>Fotoğraf yok</Typography>}
                    </Box>
                    <CardContent sx={{ py: 1.25 }}>
                      <Typography sx={{ fontWeight: 600 }}>{fmtTime(e.ts)}</Typography>
                      <Typography variant="body2" color="text.secondary">{gateName(e.gate_id)} · {e.decided_by.split(":").pop() || "—"}</Typography>
                      <Stack direction="row" spacing={1} sx={{ mt: 0.75, alignItems: "center" }}>
                        {e.candidate_plate ? <><Plate value={e.candidate_plate} size="sm" /><Typography variant="body2"><Owner e={e} /></Typography></> : null}
                        {e.relay_ok === false && <Chip size="small" color="error" label="röle hatası" />}
                        {e.note && <Typography variant="caption" color="text.secondary" noWrap>{e.note}</Typography>}
                      </Stack>
                    </CardContent>
                  </CardActionArea>
                </Card>
              </Grid>
            );
          })}
          {data.items.length === 0 && (
            <Grid size={12}><Typography color="text.secondary" sx={{ textAlign: "center", py: 4 }}>Kayıt yok</Typography></Grid>
          )}
        </Grid>

        <TablePagination component="div" count={data.total} page={page} rowsPerPage={rows} rowsPerPageOptions={[12, 24, 48, 96]}
          labelRowsPerPage="Sayfa başına" labelDisplayedRows={({ from, to, count }) => `${from}–${to} / ${count}`}
          onPageChange={(_, p) => { const n = new URLSearchParams(sp); n.set("page", String(p)); setSp(n); }}
          onRowsPerPageChange={(e) => { const n = new URLSearchParams(sp); n.set("rows", e.target.value); n.delete("page"); setSp(n); }} />
      </CardContent>
      <EventDetail id={detail} onClose={() => setDetail(null)} ids={data.items.map((e) => e.id)} onNav={setDetail} />
    </Card>
  );
}

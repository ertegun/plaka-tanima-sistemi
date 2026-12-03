import {
  Box, Button, Card, CardContent, CardHeader, Grid, Stack, Typography,
} from "@mui/material";
import LockOpenIcon from "@mui/icons-material/LockOpen";
import { useEffect, useState } from "react";
import { api, type EventItem, type Gate } from "../api";
import { useLive, useRun } from "../context";
import { StatusChip } from "../components/common";
import EventDetail from "../components/EventDetail";
import EventTable from "../components/EventTable";

function CameraView({ gate }: { gate: Gate }) {
  const [t, setT] = useState(Date.now());
  const [ok, setOk] = useState(true);
  useEffect(() => {
    const iv = window.setInterval(() => setT(Date.now()), 1500);
    return () => window.clearInterval(iv);
  }, []);
  if (!gate.camera_configured) return <Typography color="text.secondary">Kamera tanımlı değil — Ayarlar → Kapılar → Düzenle</Typography>;
  return (
    <Box sx={{ position: "relative", aspectRatio: "16/9", bgcolor: "#111", borderRadius: 1, overflow: "hidden" }}>
      <Box component="img" src={`/api/gates/${gate.id}/snapshot.jpg?t=${t}`} onLoad={() => setOk(true)} onError={() => setOk(false)}
        sx={{ width: "100%", height: "100%", objectFit: "contain", display: ok ? "block" : "none" }} />
      {!ok && <Typography sx={{ color: "grey.500", position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>Kameraya bağlanılıyor…</Typography>}
    </Box>
  );
}

export default function Live() {
  const [gates, setGates] = useState<Gate[]>([]);
  const [feed, setFeed] = useState<EventItem[]>([]);
  const [detail, setDetail] = useState<number | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  const { subscribe } = useLive();
  const run = useRun();

  // Sebep sormadan anında aç; sunucu kamera karesini kaydeder (Manuel Açma Raporu)
  const openNow = async (g: Gate) => {
    setOpening(g.id);
    await run(() => api(`/api/gates/${g.id}/open`, { json: {} }), `${g.name}: bariyer açıldı`);
    setOpening(null);
  };

  const load = async () => {
    const [g, evs] = await Promise.all([
      api<Gate[]>("/api/gates"),
      api<{ items: EventItem[] }>("/api/events?limit=40"),
    ]);
    setGates(g);
    setFeed(evs.items);
  };

  useEffect(() => {
    load().catch(() => {});
    const iv = window.setInterval(() => api<Gate[]>("/api/gates").then(setGates).catch(() => {}), 3000);
    const unsub = subscribe((ev) =>
      setFeed((f) => {
        const i = f.findIndex((x) => x.id === ev.id);
        if (i >= 0) { const c = [...f]; c[i] = ev; return c; }
        return [ev, ...f].slice(0, 50);
      }),
    );
    return () => { window.clearInterval(iv); unsub(); };
  }, [subscribe]);

  return (
    <Stack spacing={2}>
      {gates.length === 0 && <Card><CardContent><Typography color="text.secondary">Kapı tanımlı değil (config.yaml).</Typography></CardContent></Card>}
      <Grid container spacing={2}>
        {gates.map((g) => (
          <Grid key={g.id} size={{ xs: 12, lg: 6 }}>
            <Card>
              <CardHeader
                title={g.name}
                subheader={
                  <Stack direction="row" spacing={1} sx={{ mt: 0.5 }}>
                    <StatusChip ok={g.camera_online} label={g.camera_online ? "kamera açık" : "kamera kapalı"} />
                    <StatusChip ok={g.relay_online} label={g.relay_online ? "röle açık" : "röle kapalı"} />
                  </Stack>
                }
                action={<Button variant="contained" startIcon={<LockOpenIcon />} disabled={opening === g.id} onClick={() => openNow(g)}>Bariyeri aç</Button>}
              />
              <CardContent sx={{ pt: 0 }}><CameraView gate={g} /></CardContent>
            </Card>
          </Grid>
        ))}
      </Grid>

      <Card>
        <CardHeader title="Son geçişler" />
        <Box sx={{ maxHeight: 560, overflow: "auto" }}>
          <EventTable items={feed} onOpen={setDetail} dense />
        </Box>
      </Card>

      <EventDetail id={detail} onClose={() => setDetail(null)} ids={feed.map((e) => e.id)} onNav={setDetail} />
    </Stack>
  );
}

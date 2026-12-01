import {
  Box, Button, Card, CardContent, CardHeader, Divider, Grid, Stack, Typography,
} from "@mui/material";
import LockOpenIcon from "@mui/icons-material/LockOpen";
import { useEffect, useState } from "react";
import { api, fmtTime, type EventItem, type Gate } from "../api";
import { useLive, useRun } from "../context";
import { Plate, ReadText, StatusChip, Thumb } from "../components/common";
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
      {!ok && <Typography sx={{ color: "grey.500", position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>Görüntü yok — kamerayı Ayarlar → Kapılar → Düzenle ile seçin</Typography>}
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
    const [g, evs, q] = await Promise.all([
      api<Gate[]>("/api/gates"),
      api<{ items: EventItem[] }>("/api/events?limit=40"),
      api<EventItem[]>("/api/queue"),
    ]);
    setGates(g);
    setFeed([...q, ...evs.items.filter((e) => !q.some((x) => x.id === e.id))].slice(0, 50));
  };

  useEffect(() => {
    load().catch(() => {});
    const iv = window.setInterval(() => api<Gate[]>("/api/gates").then(setGates).catch(() => {}), 10000);
    const unsub = subscribe((ev) =>
      setFeed((f) => {
        const i = f.findIndex((x) => x.id === ev.id);
        if (i >= 0) { const c = [...f]; c[i] = ev; return c; }
        return [ev, ...f].slice(0, 50);
      }),
    );
    return () => { window.clearInterval(iv); unsub(); };
  }, [subscribe]);

  const resolve = async (id: number, approve: boolean) => {
    const ev = await run(() => api<EventItem>(`/api/events/${id}/resolve`, { json: { approve } }), approve ? "Bariyer açıldı" : "Reddedildi");
    if (ev) setFeed((f) => f.map((x) => (x.id === ev.id ? ev : x)));
  };

  const queue = feed.filter((e) => e.decision === "suspicious" && !e.resolved);

  return (
    <Stack spacing={2}>
      <Grid container spacing={2}>
        <Grid size={{ xs: 12, lg: 7 }}>
          <Stack spacing={2}>
            {gates.length === 0 && <Card><CardContent><Typography color="text.secondary">Kapı tanımlı değil (config.yaml).</Typography></CardContent></Card>}
            {gates.map((g) => (
              <Card key={g.id}>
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
            ))}
          </Stack>
        </Grid>
        <Grid size={{ xs: 12, lg: 5 }}>
          <Card sx={{ height: "100%" }}>
            <CardHeader title="Şüpheli kuyruğu" subheader={queue.length ? `${queue.length} geçiş onay bekliyor` : "Bekleyen geçiş yok"} />
            <CardContent sx={{ pt: 0 }}>
              <Stack divider={<Divider />} spacing={1.5}>
                {queue.map((e) => (
                  <Stack key={e.id} direction="row" spacing={1.5} sx={{ alignItems: "center" }}>
                    <Box sx={{ cursor: "pointer" }} onClick={() => setDetail(e.id)}>
                      <Thumb path={e.snapshot_path ?? e.crop_path} height={72} width={128} />
                    </Box>
                    <Box sx={{ flex: 1, minWidth: 0 }}>
                      <Typography variant="body2">Okunan: <ReadText value={e.read_text} /></Typography>
                      <Typography variant="body2" component="div">Aday: <Plate value={e.candidate_plate} size="sm" /> <Typography component="span" variant="caption" color="text.secondary">puan {e.score.toFixed(2)}</Typography></Typography>
                      <Typography variant="caption" color="text.secondary">{fmtTime(e.ts)} · {e.gate_id}</Typography>
                    </Box>
                    <Stack spacing={0.5}>
                      <Button size="small" variant="contained" color="success" onClick={() => resolve(e.id, true)}>Aç</Button>
                      <Button size="small" variant="outlined" color="error" onClick={() => resolve(e.id, false)}>Reddet</Button>
                    </Stack>
                  </Stack>
                ))}
              </Stack>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <Card>
        <CardHeader title="Son geçişler" />
        <Box sx={{ maxHeight: 560, overflow: "auto" }}>
          <EventTable items={feed} onOpen={setDetail} dense />
        </Box>
      </Card>

      <EventDetail id={detail} onClose={() => setDetail(null)} />
    </Stack>
  );
}

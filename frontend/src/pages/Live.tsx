import {
  Alert, AlertTitle, Box, Button, Card, CardContent, CardHeader, Grid, Stack, Typography,
} from "@mui/material";
import LockOpenIcon from "@mui/icons-material/LockOpen";
import { useEffect, useState } from "react";
import { api, blacklistAlarm, fmtTime, type EventItem, type Gate } from "../api";
import { Plate } from "../components/common";
import { useLive, useRun } from "../context";
import { StatusChip } from "../components/common";
import EventDetail from "../components/EventDetail";
import EventTable from "../components/EventTable";

const HEADER_END = [13, 10, 13, 10];   // CRLF CRLF (multipart parca basligi sonu)

function indexOfSeq(buf: Uint8Array, seq: number[], from = 0): number {
  outer: for (let i = from; i <= buf.length - seq.length; i++) {
    for (let k = 0; k < seq.length; k++) if (buf[i + k] !== seq[k]) continue outer;
    return i;
  }
  return -1;
}

/** MJPEG akışını okur (multipart, her parçada Content-Length), her kareyi onFrame'e verir.
 *  Akış biter, koparsa ya da 6 sn kare gelmezse 2 sn sonra yeniden bağlanır. */
function useMjpeg(url: string, onFrame: (b: Blob | null) => void) {
  useEffect(() => {
    let stopped = false;
    let ctrl: AbortController | null = null;
    let lastFrame = 0;
    const watchdog = window.setInterval(() => {
      if (ctrl && lastFrame && Date.now() - lastFrame > 6000) ctrl.abort();
    }, 1000);
    (async () => {
      while (!stopped) {
        ctrl = new AbortController();
        lastFrame = Date.now();
        try {
          const res = await fetch(url, { credentials: "same-origin", signal: ctrl.signal, cache: "no-store" });
          if (!res.ok || !res.body) throw new Error(String(res.status));
          const reader = res.body.getReader();
          let buf = new Uint8Array(0);
          for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            const nb = new Uint8Array(buf.length + value.length);
            nb.set(buf); nb.set(value, buf.length); buf = nb;
            for (;;) {
              const h = indexOfSeq(buf, HEADER_END);
              if (h < 0) break;
              const head = new TextDecoder().decode(buf.subarray(0, h));
              const m = /Content-Length:\s*(\d+)/i.exec(head);
              if (!m) { buf = buf.subarray(h + 4); continue; }
              const len = Number(m[1]);
              if (buf.length < h + 4 + len) break;
              onFrame(new Blob([buf.slice(h + 4, h + 4 + len)], { type: "image/jpeg" }));
              lastFrame = Date.now();
              buf = buf.subarray(h + 4 + len);
            }
          }
        } catch { /* koptu: aşağıda yeniden bağlan */ }
        if (stopped) break;
        onFrame(null);
        await new Promise((r) => setTimeout(r, 2000));
      }
    })();
    return () => { stopped = true; ctrl?.abort(); window.clearInterval(watchdog); };
  }, [url]);   // eslint-disable-line react-hooks/exhaustive-deps
}

/** Kara liste uyarı sesi: üç kısa bip. Tarayıcı ses izni vermediyse sessizce geçer (uyarı kutusu yine görünür). */
function alarmBeep() {
  try {
    const ctx = new AudioContext();
    for (let i = 0; i < 3; i++) {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.value = 880; o.connect(g); g.connect(ctx.destination);
      const t = ctx.currentTime + i * 0.35;
      g.gain.setValueAtTime(0.3, t); g.gain.setValueAtTime(0, t + 0.2);
      o.start(t); o.stop(t + 0.2);
    }
    window.setTimeout(() => ctx.close(), 1500);
  } catch { /* ses yok */ }
}

function CameraView({ gate }: { gate: Gate }) {
  const [src, setSrc] = useState<string | null>(null);
  useMjpeg(`/api/gates/${gate.id}/live.mjpg`, (b) => setSrc((old) => {
    if (old) URL.revokeObjectURL(old);
    return b ? URL.createObjectURL(b) : null;
  }));
  if (!gate.camera_configured) return <Typography color="text.secondary">Kamera tanımlı değil — Ayarlar → Kapılar → Düzenle</Typography>;
  return (
    <Box sx={{ position: "relative", aspectRatio: "16/9", bgcolor: "#111", borderRadius: 1, overflow: "hidden" }}>
      {src
        ? <Box component="img" src={src} sx={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }} />
        : <Typography sx={{ color: "grey.500", position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>Kameraya bağlanılıyor…</Typography>}
    </Box>
  );
}

export default function Live() {
  const [gates, setGates] = useState<Gate[]>([]);
  const [feed, setFeed] = useState<EventItem[]>([]);
  const [detail, setDetail] = useState<number | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  const [alarms, setAlarms] = useState<EventItem[]>([]);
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
    const unsub = subscribe((ev) => {
      if (blacklistAlarm(ev)) setAlarms((a) => {
        if (a.some((x) => x.id === ev.id)) return a;
        alarmBeep();
        return [ev, ...a];
      });
      setFeed((f) => {
        const i = f.findIndex((x) => x.id === ev.id);
        if (i >= 0) { const c = [...f]; c[i] = ev; return c; }
        return [ev, ...f].slice(0, 50);
      });
    });
    return () => { window.clearInterval(iv); unsub(); };
  }, [subscribe]);

  return (
    <Stack spacing={2}>
      {alarms.map((a) => (
        <Alert key={a.id} severity="error" variant="filled"
          action={<Stack direction="row" spacing={1}>
            <Button color="inherit" size="small" onClick={() => setDetail(a.id)}>Görüntü</Button>
            <Button color="inherit" size="small" onClick={() => setAlarms((x) => x.filter((y) => y.id !== a.id))}>Kapat</Button>
          </Stack>}>
          <AlertTitle>KARA LİSTEDEKİ ARAÇ — bariyer açılmadı</AlertTitle>
          <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
            <Plate value={a.candidate_plate} size="sm" />
            <span>{gates.find((g) => g.id === a.gate_id)?.name ?? a.gate_id} · {fmtTime(a.ts)}</span>
            {a.owner_name && <span>{a.owner_name.replace(/^KARA LİSTE( · )?/, "")}</span>}
          </Stack>
        </Alert>
      ))}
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
          <EventTable items={feed} onOpen={setDetail} dense openedOnly />
        </Box>
      </Card>

      <EventDetail id={detail} onClose={() => setDetail(null)} ids={feed.map((e) => e.id)} onNav={setDetail} />
    </Stack>
  );
}

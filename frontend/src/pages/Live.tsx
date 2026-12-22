import {
  Alert, AlertTitle, Box, Button, Card, CardContent, CardHeader, FormControlLabel, Grid, LinearProgress, List, ListItemButton,
  Stack, Switch, Tab, Tabs, Typography,
} from "@mui/material";
import LockOpenIcon from "@mui/icons-material/LockOpen";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { api, blacklistAlarm, DIRECTION_LABEL, fmtTime, type EventItem, type Gate, type Occupancy } from "../api";
import { DecisionChip, Owner, Plate, StatusChip } from "../components/common";
import { useAuth, useLive, useRun } from "../context";
import EventDetail from "../components/EventDetail";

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

function CameraView({ gate, label }: { gate: Gate; label?: boolean }) {
  const [src, setSrc] = useState<string | null>(null);
  useMjpeg(`/api/gates/${gate.id}/live.mjpg`, (b) => setSrc((old) => {
    if (old) URL.revokeObjectURL(old);
    return b ? URL.createObjectURL(b) : null;
  }));
  return (
    <Box sx={{ position: "relative", aspectRatio: "16/9", bgcolor: "#111", borderRadius: 1, overflow: "hidden" }}>
      <Stack direction="row" spacing={0.5} sx={{ position: "absolute", top: 8, left: 8, zIndex: 1, alignItems: "center" }}>
        {label && <Typography variant="caption" sx={{ color: "#fff", bgcolor: "rgba(0,0,0,.55)", px: 0.75, borderRadius: 0.5 }}>{gate.name}</Typography>}
        {gate.camera_configured && !gate.camera_online && <StatusChip ok={false} label="kamera kapalı" />}
      </Stack>
      {!gate.camera_configured
        ? <Typography sx={{ color: "grey.500", position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>Kamera tanımlı değil — Ayarlar → Kapılar</Typography>
        : src
        ? <Box component="img" src={src} sx={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }} />
        : <Typography sx={{ color: "grey.500", position: "absolute", inset: 0, display: "grid", placeItems: "center" }}>Kameraya bağlanılıyor…</Typography>}
    </Box>
  );
}

const ROTATE_MS = 10_000;   // kapılar arasında sırayla geçiş
const HOLD_MS = 30_000;     // geçiş olan ya da elle seçilen kapıda bu kadar kal

/** Kısa zaman: bugünse saat, değilse gün.ay saat */
function fmtShort(ts: string) {
  const d = new Date(/Z$|[+-]\d\d:\d\d$/.test(ts) ? ts : ts + "Z");
  return d.toDateString() === new Date().toDateString()
    ? d.toLocaleTimeString("tr-TR")
    : d.toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function OccupancyCard({ p }: { p: Occupancy }) {
  const pct = p.capacity ? Math.min(100, (p.inside / p.capacity) * 100) : 0;
  return (
    <Card variant="outlined" sx={{ height: "100%" }}>
      <CardContent sx={{ py: 1.5, "&:last-child": { pb: 1.5 } }}>
        <Typography variant="body2" color="text.secondary" noWrap
          title="Deneysel: yalnız plakası okunan giriş/çıkışlarla sayılır; çıkışı sensörle yapılan kapıda gerçek sayıyı vermez">{p.name} · deneysel</Typography>
        <Stack direction="row" spacing={3} sx={{ alignItems: "baseline", mt: 0.5 }}>
          <Box>
            <Typography variant="h4" component="span" sx={{ fontWeight: 700 }}>{p.inside}</Typography>
            <Typography component="span" color="text.secondary">{p.capacity ? ` / ${p.capacity}` : ""} içeride</Typography>
          </Box>
          {p.free != null && (
            <Box>
              <Typography variant="h4" component="span" sx={{ fontWeight: 700, color: p.free === 0 ? "error.main" : "success.main" }}>{p.free}</Typography>
              <Typography component="span" color="text.secondary"> boş</Typography>
            </Box>
          )}
        </Stack>
        {p.capacity > 0 && <LinearProgress variant="determinate" value={pct} sx={{ mt: 1, height: 6, borderRadius: 1 }}
          color={pct >= 95 ? "error" : pct >= 80 ? "warning" : "primary"} />}
        {p.guests > 0 && <Typography variant="caption" color="text.secondary">{p.vehicles} kayıtlı · {p.guests} misafir</Typography>}
      </CardContent>
    </Card>
  );
}

export default function Live() {
  const [gates, setGates] = useState<Gate[]>([]);
  const [parkings, setParkings] = useState<Occupancy[]>([]);
  const [feed, setFeed] = useState<EventItem[]>([]);
  const [detail, setDetail] = useState<number | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  const [alarms, setAlarms] = useState<EventItem[]>([]);
  const [door, setDoor] = useState("");
  const [rotate, setRotate] = useState(() => localStorage.getItem("canli:sirayla") !== "0");
  const hold = useRef(0);
  const gatesRef = useRef<Gate[]>([]);
  gatesRef.current = gates;
  const { subscribe } = useLive();
  const run = useRun();
  const { isAdmin } = useAuth();

  // Aynı fiziksel kapının kameraları (door) tek sekmede
  const doors = useMemo(() => {
    const m = new Map<string, Gate[]>();
    for (const g of gates) m.set(g.door, [...(m.get(g.door) ?? []), g]);
    return [...m].map(([name, lanes]) => ({ name, lanes }));
  }, [gates]);
  const doorNames = doors.map((d) => d.name);
  // Kapının kameralarının bağlı olduğu otopark(lar); boş parking = ilk otopark
  const lotOf = (lanes: Gate[]) => [...new Set(lanes.map((g) => (parkings.find((p) => p.id === g.parking) ?? parkings[0])?.name).filter(Boolean))].join(", ");
  const doorLabel = (d: { name: string; lanes: Gate[] }) => (
    <Box sx={{ textAlign: "left", lineHeight: 1.2 }}>
      {d.name}
      {lotOf(d.lanes) && <Typography component="div" variant="caption" color="text.secondary" sx={{ textTransform: "none" }}>{lotOf(d.lanes)}</Typography>}
    </Box>
  );
  const cur = doors.find((d) => d.name === door) ?? doors[0];
  const pick = (name: string) => { setDoor(name); hold.current = Date.now() + HOLD_MS; };

  // Sırayla geç: son geçişten / elle seçimden HOLD_MS sonra ROTATE_MS'de bir sonraki kapı
  const namesKey = doorNames.join("\u0000");
  useEffect(() => {
    if (!rotate || doorNames.length < 2) return;
    const t = window.setInterval(() => {
      if (Date.now() < hold.current) return;
      setDoor((d) => doorNames[(Math.max(0, doorNames.indexOf(d)) + 1) % doorNames.length]);
    }, ROTATE_MS);
    return () => window.clearInterval(t);
  }, [rotate, namesKey]);   // eslint-disable-line react-hooks/exhaustive-deps

  // Bir kapıda ayrı röleler (ör. giriş ve çıkış bariyeri) ayrı buton; aynı röleyi süren kameralar tek buton
  const relays = cur ? [...new Map(cur.lanes.map((g) => [g.relay_url, cur.lanes.filter((x) => x.relay_url === g.relay_url)])).values()] : [];

  // Sebep sormadan anında aç; sunucu kamera karesini kaydeder (Manuel Açma Raporu)
  const openNow = async (g: Gate, label: string) => {
    setOpening(g.id);
    await run(() => api(`/api/gates/${g.id}/open`, { json: {} }), `${label}: bariyer açıldı`);
    setOpening(null);
  };

  useEffect(() => {
    const poll = () => Promise.all([
      api<Gate[]>("/api/gates").then(setGates),
      api<Occupancy[]>("/api/parkings").then(setParkings),
    ]).catch(() => {});
    poll();
    api<{ items: EventItem[] }>("/api/events?limit=40").then((r) => setFeed(r.items)).catch(() => {});
    const iv = window.setInterval(poll, 3000);
    const seen = new Set<number>();
    const unsub = subscribe((ev) => {
      if (blacklistAlarm(ev)) setAlarms((a) => {
        if (a.some((x) => x.id === ev.id)) return a;
        alarmBeep();
        return [ev, ...a];
      });
      if (!seen.has(ev.id)) {   // yeni geçiş: o kapının sekmesine geç
        seen.add(ev.id);
        const d = gatesRef.current.find((g) => g.id === ev.gate_id)?.door;
        if (d) pick(d);
      }
      setFeed((f) => {
        const i = f.findIndex((x) => x.id === ev.id);
        if (i >= 0) { const c = [...f]; c[i] = ev; return c; }
        return [ev, ...f].slice(0, 50);
      });
    });
    return () => { window.clearInterval(iv); unsub(); };
  }, [subscribe]);

  const gateName = (id: string) => gates.find((g) => g.id === id)?.name ?? id;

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
            <span>{gateName(a.gate_id)} · {fmtTime(a.ts)}</span>
            {a.owner_name && <span>{a.owner_name.replace(/^KARA LİSTE( · )?/, "")}</span>}
          </Stack>
        </Alert>
      ))}

      {parkings.length > 0 && (
        <Grid container spacing={2}>
          {parkings.map((p) => <Grid key={p.id} size={{ xs: 12, sm: 6, md: 4, lg: 3 }}><OccupancyCard p={p} /></Grid>)}
        </Grid>
      )}

      {gates.length === 0 && <Card><CardContent><Typography color="text.secondary">Kapı tanımlı değil (Ayarlar → Kapılar).</Typography></CardContent></Card>}
      {cur && (
        <Grid container spacing={2}>
          <Grid size={{ xs: 12, lg: 8 }}>
            <Card>
              <Stack direction="row" sx={{ alignItems: "center", borderBottom: doors.length > 1 ? 1 : 0, borderColor: "divider", pr: 1 }}>
                {doors.length > 1
                  ? <Tabs value={cur.name} onChange={(_, v) => pick(v)} variant="scrollable" allowScrollButtonsMobile sx={{ flex: 1 }}>
                      {doors.map((d) => <Tab key={d.name} value={d.name} label={doorLabel(d)} sx={{ textTransform: "none" }} />)}
                    </Tabs>
                  : <Typography variant="h6" component="div" sx={{ flex: 1, px: 2, py: 1.5 }}>{doorLabel(cur)}</Typography>}
                {doors.length > 1 && (
                  <FormControlLabel label="Sırayla" title="Kapılar 10 sn'de bir sırayla gösterilir; geçiş olan kapıya kendiliğinden geçer"
                    control={<Switch size="small" checked={rotate} onChange={(e) => { setRotate(e.target.checked); localStorage.setItem("canli:sirayla", e.target.checked ? "1" : "0"); }} />} />
                )}
              </Stack>
              <CardContent>
                <Grid container spacing={1}>
                  {cur.lanes.map((g) => (
                    <Grid key={g.id} size={{ xs: 12, md: cur.lanes.length > 1 ? 6 : 12 }}><CameraView gate={g} label={cur.lanes.length > 1} /></Grid>
                  ))}
                </Grid>
              </CardContent>
            </Card>
          </Grid>

          <Grid size={{ xs: 12, lg: 4 }}>
            <Stack spacing={2} sx={{ height: "100%" }}>
              <Card>
                <CardContent sx={{ "&:last-child": { pb: 2 } }}>
                  <Stack spacing={1}>
                    {relays.map((lanes) => {
                      const label = relays.length > 1 ? lanes.map((g) => g.name).join(", ") : cur.name;
                      return (
                        <Box key={lanes[0].id}>
                          <Button fullWidth size="large" variant="contained" startIcon={<LockOpenIcon />} sx={{ py: 1.5 }}
                            disabled={opening === lanes[0].id} onClick={() => openNow(lanes[0], label)}>
                            {relays.length > 1 ? `Aç: ${label}` : "Bariyeri aç"}
                          </Button>
                          {!lanes[0].relay_online && <Typography variant="caption" color="error">Röleye ulaşılamıyor</Typography>}
                        </Box>
                      );
                    })}
                  </Stack>
                </CardContent>
              </Card>
              <Card sx={{ flex: 1, display: "flex", flexDirection: "column", minHeight: 300 }}>
                <CardHeader title="Son geçişler" slotProps={{ title: { variant: "subtitle1", fontWeight: 600 } }} sx={{ py: 1 }}
                  action={isAdmin && <Button size="small" component={RouterLink} to="/gecmis">Tümü</Button>} />
                <List dense disablePadding sx={{ overflow: "auto", flex: 1, maxHeight: { xs: 420, lg: 520 } }}>
                  {feed.map((e) => {
                    const matched = e.decision !== "suspicious" && e.decision !== "denied";
                    return (
                      <ListItemButton key={e.id} divider onClick={() => setDetail(e.id)} sx={{ gap: 1, alignItems: "flex-start" }}>
                        <Box sx={{ flex: 1, minWidth: 0 }}>
                          <Plate value={matched && e.candidate_plate ? e.candidate_plate : e.read_text} size="sm" />
                          <Typography variant="caption" component="div" color="text.secondary" noWrap>
                            {matched ? <Owner e={e} /> : "eşleşme yok"}
                          </Typography>
                        </Box>
                        <Box sx={{ textAlign: "right", flexShrink: 0 }}>
                          <DecisionChip value={e.decision} />
                          <Typography variant="caption" component="div" color="text.secondary" sx={{ whiteSpace: "nowrap" }}>
                            {fmtShort(e.ts)} · {gateName(e.gate_id)}{DIRECTION_LABEL[e.direction] ? ` · ${DIRECTION_LABEL[e.direction]}` : ""}
                          </Typography>
                        </Box>
                      </ListItemButton>
                    );
                  })}
                  {feed.length === 0 && <Typography color="text.secondary" sx={{ p: 2 }}>Kayıt yok</Typography>}
                </List>
              </Card>
            </Stack>
          </Grid>
        </Grid>
      )}

      <EventDetail id={detail} onClose={() => setDetail(null)} ids={feed.map((e) => e.id)} onNav={setDetail} />
    </Stack>
  );
}

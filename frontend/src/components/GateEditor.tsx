import {
  Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, Divider, FormControlLabel, Grid, InputAdornment,
  MenuItem, Stack, Switch, TextField, Typography, IconButton,
} from "@mui/material";
import VisibilityIcon from "@mui/icons-material/Visibility";
import VisibilityOffIcon from "@mui/icons-material/VisibilityOff";
import { useEffect, useState } from "react";
import { api, type CameraTest, type GateCfg, type Parking } from "../api";
import { useRun } from "../context";
import RoiEditor, { rectRoi } from "./RoiEditor";

export const emptyGate = (): GateCfg => ({
  id: "", name: "", direction: "entry", open_on_exit: false, block_wrong_way: false, enabled: true, door: "", parking: "",
  camera: { sub_url: "", main_url: "", roi: rectRoi(0.15, 0.35, 0.85, 0.95), motion_threshold: 0.012, burst_frames: 12, burst_interval_s: 0.1, min_reads: 3 },
  relay: { url: "mock", token: "", pulse_ms: 700, timeout_s: 2 },
});

/** Türkçe karakterleri sadeleştirip kapı kimliği önerir: "Ana Giriş" → "ana-giris" */
export const slug = (s: string) =>
  s.toLocaleLowerCase("tr").replace(/ı/g, "i").replace(/ğ/g, "g").replace(/ü/g, "u").replace(/ş/g, "s").replace(/ö/g, "o").replace(/ç/g, "c")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 32);

interface Props { open: boolean; initial: GateCfg | null; onClose: () => void; onSaved: () => void }

export default function GateEditor({ open, initial, onClose, onSaved }: Props) {
  const isNew = !initial;
  const [g, setG] = useState<GateCfg>(emptyGate());
  const [image, setImage] = useState<string | null>(null);
  const [camMsg, setCamMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [testing, setTesting] = useState(false);
  const [showToken, setShowToken] = useState(false);
  const [hidRelays, setHidRelays] = useState<{ name: string; channels: number }[] | null>(null);
  const [serialPorts, setSerialPorts] = useState<{ device: string; name: string }[]>([]);
  const [parkings, setParkings] = useState<Parking[]>([]);
  const run = useRun();

  useEffect(() => {
    if (!open) return;
    setG(initial ? structuredClone(initial) : emptyGate());
    setCamMsg(null);
    setImage(null);
    api<{ usb_hid: { name: string; channels: number }[]; serial: { device: string; name: string }[] }>("/api/settings/relay-devices")
      .then((r) => { setHidRelays(r.usb_hid); setSerialPorts(r.serial); }).catch(() => setHidRelays([]));
    api<Parking[]>("/api/parkings").then(setParkings).catch(() => {});
    // Çalışan kapıysa canlı kareyi ROI çerçevesi olmadan al
    if (initial) {
      fetch(`/api/gates/${initial.id}/snapshot.jpg?roi=false&t=${Date.now()}`, { credentials: "same-origin" })
        .then((r) => (r.ok ? r.blob() : null))
        .then((b) => b && setImage(URL.createObjectURL(b)))
        .catch(() => {});
    }
  }, [open, initial]);

  const cam = (p: Partial<GateCfg["camera"]>) => setG((x) => ({ ...x, camera: { ...x.camera, ...p } }));
  const relay = (p: Partial<GateCfg["relay"]>) => setG((x) => ({ ...x, relay: { ...x.relay, ...p } }));

  // Röle tipi adresten çıkarılır: "usb-hid[:kanal]" | "rs232:<port>:<kanal>" | "mock" | http://… (ESP)
  const relayKind = g.relay.url.startsWith("usb-hid") ? "usb" : g.relay.url.startsWith("rs232:") ? "rs232"
    : !g.relay.url || g.relay.url === "mock" ? "mock" : "esp";
  const relayChannel = Number(g.relay.url.split(":")[1] ?? 1) || 1;
  const rs = g.relay.url.match(/^rs232:(.*):(\d)$/);
  const rsPort = rs?.[1] ?? "", rsCh = rs?.[2] ?? "1";
  const setRelayKind = (k: string) => relay({
    url: k === "usb" ? "usb-hid:1" : k === "rs232" ? `rs232:${serialPorts[0]?.device ?? "COM3"}:1` : k === "mock" ? "mock" : "http://",
  });
  const testRelay = () => run(async () => {
    const r = await api<{ ok: boolean; detail: string }>("/api/settings/relay-test", { json: g.relay });
    if (!r.ok) throw new Error(`Röle çalışmadı: ${r.detail}`);
  }, "Röle çekti — bariyer açılmış olmalı");

  // Kamera tipi: ana akış sadece rakamsa ("0", "1") USB kamera
  const usbCam = /^\d+$/.test(g.camera.main_url);

  const testCamera = async () => {
    const url = g.camera.main_url || g.camera.sub_url;
    if (!url) return;
    setTesting(true);
    setCamMsg(null);
    const r = await run(() => api<CameraTest>("/api/settings/camera-test", { json: { url } }));
    setTesting(false);
    if (!r) return;
    if (r.ok) {
      setImage(r.image ?? null);
      setCamMsg({ ok: true, text: `Bağlantı başarılı: ${r.width}×${r.height}` });
    } else setCamMsg({ ok: false, text: r.error ?? "Bağlanılamadı" });
  };

  const save = async () => {
    const body = { ...g, id: g.id || slug(g.name) };
    const ok = await run(
      () => (isNew ? api("/api/settings/gates", { json: body }) : api(`/api/settings/gates/${body.id}`, { method: "PUT", json: body })),
      isNew ? "Kapı eklendi" : "Kapı kaydedildi, görüntü hattı yeniden başlatıldı",
    );
    if (ok) { onSaved(); onClose(); }
  };

  const num = (label: string, value: number, set: (v: number) => void, step: number, help?: string, unit?: string) => (
    <TextField fullWidth size="small" type="number" label={label} value={value} helperText={help}
      onChange={(e) => set(Number(e.target.value))}
      slotProps={{ htmlInput: { step }, input: unit ? { endAdornment: <InputAdornment position="end">{unit}</InputAdornment> } : undefined }} />
  );

  return (
    <Dialog open={open} onClose={onClose} maxWidth="lg" fullWidth>
      <DialogTitle>{isNew ? "Yeni kapı" : `Kapı: ${initial?.name}`}</DialogTitle>
      <DialogContent dividers>
        <Grid container spacing={3}>
          <Grid size={{ xs: 12, md: 5 }}>
            <Stack spacing={2}>
              <Typography variant="subtitle2">Genel</Typography>
              <Grid container spacing={2}>
                <Grid size={7}><TextField fullWidth size="small" label="Ad" value={g.name} onChange={(e) => setG({ ...g, name: e.target.value })} /></Grid>
                <Grid size={5}>
                  <TextField fullWidth size="small" label="Kimlik" value={isNew ? g.id || slug(g.name) : g.id} disabled={!isNew}
                    onChange={(e) => setG({ ...g, id: slug(e.target.value) })} helperText={isNew ? "Sonradan değişmez" : undefined} />
                </Grid>
                <Grid size={7}>
                  <TextField fullWidth size="small" select label="Yön" value={g.direction} onChange={(e) => setG({ ...g, direction: e.target.value as GateCfg["direction"] })}>
                    <MenuItem value="entry">Giriş</MenuItem><MenuItem value="exit">Çıkış</MenuItem><MenuItem value="both">Çift yön (hareketten anlaşılır)</MenuItem>
                  </TextField>
                </Grid>
                <Grid size={5}><FormControlLabel control={<Switch checked={g.enabled} onChange={(e) => setG({ ...g, enabled: e.target.checked })} />} label="Etkin" /></Grid>
                <Grid size={7}>
                  <TextField fullWidth size="small" label="Fiziksel kapı" value={g.door ?? ""} placeholder={g.name}
                    onChange={(e) => setG({ ...g, door: e.target.value })}
                    helperText="Aynı bariyerin kameralarına aynı adı yazın: ana sayfada tek sekmede, tek aç butonuyla görünür" />
                </Grid>
                <Grid size={5}>
                  <TextField fullWidth size="small" select label="Otopark" value={parkings.some((p) => p.id === g.parking) ? g.parking : ""}
                    onChange={(e) => setG({ ...g, parking: e.target.value })} disabled={parkings.length < 2}
                    helperText={parkings.length ? undefined : "Ayarlar → Otoparklar"}>
                    <MenuItem value="">{parkings[0] ? `${parkings[0].name} (ilk)` : "—"}</MenuItem>
                    {parkings.slice(1).map((p) => <MenuItem key={p.id} value={p.id}>{p.name}</MenuItem>)}
                  </TextField>
                </Grid>
                {g.direction !== "entry" && (
                  <Grid size={12}><FormControlLabel control={<Switch checked={g.open_on_exit} onChange={(e) => setG({ ...g, open_on_exit: e.target.checked })} />}
                    label="Çıkışta bariyeri aç (kapalıysa sadece kaydedilir)" /></Grid>
                )}
                {g.direction !== "both" && (
                  <Grid size={12}><FormControlLabel control={<Switch checked={!!g.block_wrong_way} onChange={(e) => setG({ ...g, block_wrong_way: e.target.checked })} />}
                    label="Ters yöndeki araca açma (kameradan uzaklaşan araç sadece kaydedilir)" /></Grid>
                )}
              </Grid>

              <Divider />
              <Typography variant="subtitle2">Kamera</Typography>
              <TextField size="small" select label="Kamera tipi" value={usbCam ? "usb" : "ip"}
                onChange={(e) => cam(e.target.value === "usb" ? { main_url: "0", sub_url: "" } : { main_url: "", sub_url: "" })}>
                <MenuItem value="ip">IP kamera (RTSP)</MenuItem>
                <MenuItem value="usb">USB kamera</MenuItem>
              </TextField>
              {usbCam ? (
                <TextField size="small" select label="USB kamera" value={g.camera.main_url} onChange={(e) => cam({ main_url: e.target.value, sub_url: "" })}
                  helperText="Birden fazla USB kamera varsa sırayla deneyin">
                  {[0, 1, 2, 3].map((i) => <MenuItem key={i} value={String(i)}>USB kamera {i + 1}</MenuItem>)}
                </TextField>
              ) : (<>
                <TextField size="small" label="Ana akış (mainstream) — plaka okuma" value={g.camera.main_url} onChange={(e) => cam({ main_url: e.target.value })}
                  placeholder="rtsp://kullanici:parola@192.168.1.50:554/Streaming/Channels/101" />
                <TextField size="small" label="Alt akış (substream) — hareket algılama" value={g.camera.sub_url} onChange={(e) => cam({ sub_url: e.target.value })}
                  placeholder="…/Channels/102 (boşsa ana akış kullanılır)" helperText="Test için video dosyası yolu da yazılabilir (C:/kayit/giris.mp4)." />
              </>)}
              <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                <Button variant="outlined" size="small" onClick={testCamera} disabled={testing || !(g.camera.main_url || g.camera.sub_url)}>
                  {testing ? "Deneniyor…" : "Kamerayı dene"}
                </Button>
                {camMsg && <Alert severity={camMsg.ok ? "success" : "error"} sx={{ py: 0, flex: 1 }}>{camMsg.text}</Alert>}
              </Stack>
              <Grid container spacing={2}>
                <Grid size={6}>{num("Hareket eşiği", g.camera.motion_threshold, (v) => cam({ motion_threshold: v }), 0.001, "Bölgede değişen piksel oranı")}</Grid>
                <Grid size={6}>{num("Min. okuma", g.camera.min_reads, (v) => cam({ min_reads: v }), 1, "Olay için gereken kare")}</Grid>
                <Grid size={6}>{num("Kare sayısı", g.camera.burst_frames, (v) => cam({ burst_frames: v }), 1, "Tetikte okunacak")}</Grid>
                <Grid size={6}>{num("Kare aralığı", g.camera.burst_interval_s, (v) => cam({ burst_interval_s: v }), 0.01, undefined, "sn")}</Grid>
              </Grid>

              <Divider />
              <Typography variant="subtitle2">Bariyer açma cihazı (röle)</Typography>
              <TextField size="small" select label="Cihaz" value={relayKind} onChange={(e) => setRelayKind(e.target.value)}>
                <MenuItem value="usb">USB röle (HID, sürücüsüz)</MenuItem>
                <MenuItem value="rs232">RS232 röle kutusu (eski MasterPTS kutusu)</MenuItem>
                <MenuItem value="esp">ESP Wi-Fi röle (ağ üzerinden)</MenuItem>
                <MenuItem value="mock">Yok — sahte röle (test)</MenuItem>
              </TextField>
              {relayKind === "usb" && (<>
                {hidRelays && (hidRelays.length
                  ? <Alert severity="success" sx={{ py: 0 }}>Bulundu: {hidRelays.map((d) => `${d.name} (${d.channels} kanal)`).join(", ")}</Alert>
                  : <Alert severity="warning" sx={{ py: 0 }}>Takılı USB röle bulunamadı. Röleyi takıp pencereyi yeniden açın.</Alert>)}
                <TextField size="small" select label="Kanal" value={relayChannel} onChange={(e) => relay({ url: `usb-hid:${e.target.value}` })}
                  helperText="Bariyere bağladığınız rölenin numarası (kart üzerinde K1, K2…)">
                  {Array.from({ length: hidRelays?.[0]?.channels ?? 8 }, (_, i) => <MenuItem key={i + 1} value={i + 1}>Kanal {i + 1}</MenuItem>)}
                </TextField>
              </>)}
              {relayKind === "rs232" && (<>
                {!serialPorts.length && <Alert severity="warning" sx={{ py: 0 }}>Seri port bulunamadı. USB-RS232 adaptörü takıp pencereyi yeniden açın.</Alert>}
                <Stack direction="row" spacing={2}>
                  <TextField size="small" select label="Port" value={rsPort} sx={{ flex: 1 }} onChange={(e) => relay({ url: `rs232:${e.target.value}:${rsCh}` })}>
                    {[...new Set([rsPort, ...serialPorts.map((p) => p.device)])].filter(Boolean).map((d) => (
                      <MenuItem key={d} value={d}>{serialPorts.find((p) => p.device === d)?.name ?? `${d} (takılı değil)`}</MenuItem>))}
                  </TextField>
                  <TextField size="small" select label="Röle" value={rsCh} sx={{ width: 120 }} onChange={(e) => relay({ url: `rs232:${rsPort}:${e.target.value}` })}>
                    {["1", "2", "3"].map((c) => <MenuItem key={c} value={c}>Röle {c}</MenuItem>)}
                  </TextField>
                </Stack>
                <Alert severity="info" sx={{ py: 0 }}>Kutu 9600 baud ile röle numarasını alır; darbe süresini kutu kendisi belirler. MasterPTS'te giriş kamerası Röle 1, çıkış Röle 2 idi.</Alert>
              </>)}
              {relayKind === "esp" && (<>
                <TextField size="small" label="ESP adresi" value={g.relay.url} onChange={(e) => relay({ url: e.target.value })} placeholder="http://192.168.1.60" />
                <TextField size="small" label="Token" type={showToken ? "text" : "password"} value={g.relay.token} onChange={(e) => relay({ token: e.target.value })}
                  helperText="firmware config.h içindeki RELAY_TOKEN ile aynı"
                  slotProps={{ input: { endAdornment: <InputAdornment position="end"><IconButton size="small" onClick={() => setShowToken((s) => !s)}>{showToken ? <VisibilityOffIcon fontSize="small" /> : <VisibilityIcon fontSize="small" />}</IconButton></InputAdornment> } }} />
              </>)}
              <Grid container spacing={2}>
                {relayKind !== "rs232" && <Grid size={6}>{num("Darbe süresi", g.relay.pulse_ms, (v) => relay({ pulse_ms: v }), 50, "100–3000", "ms")}</Grid>}
                {relayKind === "esp" && <Grid size={6}>{num("Zaman aşımı", g.relay.timeout_s, (v) => relay({ timeout_s: v }), 0.5, undefined, "sn")}</Grid>}
              </Grid>
              <Button variant="outlined" size="small" sx={{ alignSelf: "flex-start" }} onClick={testRelay}>Röleyi dene (bariyer açılır)</Button>
            </Stack>
          </Grid>

          <Grid size={{ xs: 12, md: 7 }}>
            <Typography variant="subtitle2" gutterBottom>Hareket bölgesi (ROI)</Typography>
            <RoiEditor image={image} value={g.camera.roi} onChange={(roi) => cam({ roi })} />
            <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
              <Button size="small" onClick={() => cam({ roi: rectRoi(0, 0, 1, 1) })}>Tüm kare</Button>
              <Button size="small" onClick={() => cam({ roi: rectRoi(0.15, 0.35, 0.85, 0.95) })}>Varsayılan</Button>
            </Stack>
            <Alert severity="info" sx={{ mt: 2 }}>
              Kaydedince değişiklik hemen uygulanır: bu kapının kamera bağlantısı ve röle istemcisi servisi yeniden başlatmadan yeniden kurulur.
              Ayarlar <code>data/runtime.json</code> dosyasına yazılır ve <code>config.yaml</code>'daki kapı listesinin yerine geçer.
            </Alert>
          </Grid>
        </Grid>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Vazgeç</Button>
        <Button variant="contained" onClick={save} disabled={!g.name.trim()}>Kaydet</Button>
      </DialogActions>
    </Dialog>
  );
}

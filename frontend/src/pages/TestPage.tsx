import {
  Alert, Button, Card, CardContent, CardHeader, Checkbox, Chip, FormControlLabel, Grid, MenuItem, Slider, Stack,
  TextField, Typography,
} from "@mui/material";
import UploadIcon from "@mui/icons-material/Upload";
import { useEffect, useState } from "react";
import { api, type EventItem, type Gate } from "../api";
import { useRun } from "../context";
import { DecisionChip, Plate, ReadText } from "../components/common";
import EventDetail from "../components/EventDetail";

interface RecognizeResult { ms: number; reads: { text: string; confs: number[]; box: number[] | null; det_conf: number }[]; event?: EventItem }

/** Kamera olmadan test: okuma simülasyonu ve fotoğrafla ALPR */
export default function TestPage() {
  const [gates, setGates] = useState<Gate[]>([]);
  const [gate, setGate] = useState("");
  const [reads, setReads] = useState("34ABC123\n34A8C123\n34ABC1Z3\n34ABC123");
  const [conf, setConf] = useState(0.9);
  const [direction, setDirection] = useState("");
  const [sim, setSim] = useState<EventItem | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [process, setProcess] = useState(false);
  const [rec, setRec] = useState<RecognizeResult | null>(null);
  const [detail, setDetail] = useState<number | null>(null);
  const run = useRun();

  useEffect(() => { api<Gate[]>("/api/gates").then((g) => { setGates(g); if (g[0]) setGate(g[0].id); }).catch(() => {}); }, []);

  const simulate = async () => {
    const list = reads.split(/\n+/).map((s) => s.trim()).filter(Boolean).map((text) => ({ text, conf }));
    const ev = await run(() => api<EventItem>("/api/dev/simulate", { json: { gate_id: gate, reads: list, direction: direction || null } }));
    if (ev) setSim(ev);
  };
  const recognize = async () => {
    if (!file) return;
    const fd = new FormData();
    fd.set("file", file); fd.set("gate_id", gate); fd.set("process", String(process));
    const r = await run(() => api<RecognizeResult>("/api/dev/recognize", { body: fd }));
    if (r) setRec(r);
  };

  return (
    <Grid container spacing={2}>
      <Grid size={12}><Alert severity="info">Bu sayfa kamera ve röle olmadan sistemi denemek içindir. Üretimde config.yaml içinde <b>dev_mode: false</b> yapın.</Alert></Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Card>
          <CardHeader title="Geçiş simülasyonu" subheader="Her satır bir kare okumasıdır; okunamayan karakter için ? yazın" />
          <CardContent sx={{ pt: 0 }}>
            <Stack spacing={2}>
              <Stack direction="row" spacing={2}>
                <TextField select fullWidth size="small" label="Kapı" value={gate} onChange={(e) => setGate(e.target.value)}>
                  {gates.map((g) => <MenuItem key={g.id} value={g.id}>{g.name}</MenuItem>)}
                </TextField>
                <TextField select fullWidth size="small" label="Yön" value={direction} onChange={(e) => setDirection(e.target.value)}>
                  <MenuItem value="">Kapı ayarı</MenuItem><MenuItem value="entry">Giriş</MenuItem><MenuItem value="exit">Çıkış</MenuItem>
                </TextField>
              </Stack>
              <TextField multiline minRows={5} label="Kare okumaları" value={reads} onChange={(e) => setReads(e.target.value.toUpperCase())}
                slotProps={{ htmlInput: { style: { fontFamily: "monospace" } } }} />
              <Typography variant="body2">OCR güveni: {conf.toFixed(2)}</Typography>
              <Slider value={conf} min={0.1} max={1} step={0.05} onChange={(_, v) => setConf(v as number)} />
              <Button variant="contained" onClick={simulate} disabled={!gate}>Simüle et</Button>
              {sim && (
                <Alert severity={sim.decision === "auto_open" ? "success" : sim.decision === "suspicious" ? "warning" : "info"}
                  action={<Button size="small" onClick={() => setDetail(sim.id)}>Gerekçe</Button>}>
                  <Stack direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap" }}>
                    <span>Oylanan <ReadText value={sim.read_text} /> →</span><Plate value={sim.candidate_plate} size="sm" />
                    <DecisionChip value={sim.decision} /><span>puan {sim.score.toFixed(3)}</span>
                  </Stack>
                </Alert>
              )}
            </Stack>
          </CardContent>
        </Card>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Card>
          <CardHeader title="Fotoğrafla ALPR testi" subheader="Bir araç fotoğrafı yükleyin; modelin okumasını ve süresini gösterir" />
          <CardContent sx={{ pt: 0 }}>
            <Stack spacing={2}>
              <Button component="label" variant="outlined" startIcon={<UploadIcon />}>
                {file ? file.name : "Fotoğraf seç"}
                <input hidden type="file" accept="image/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </Button>
              {file && <img src={URL.createObjectURL(file)} style={{ width: "100%", borderRadius: 4 }} />}
              <FormControlLabel control={<Checkbox checked={process} onChange={(e) => setProcess(e.target.checked)} />} label="Karar akışına da gönder (olay oluşturur)" />
              <Button variant="contained" onClick={recognize} disabled={!file}>Tanı</Button>
              {rec && (
                <Stack spacing={1}>
                  <Typography variant="body2" color="text.secondary">{rec.ms} ms</Typography>
                  {rec.reads.length === 0 && <Alert severity="warning">Plaka bulunamadı</Alert>}
                  {rec.reads.map((r, i) => (
                    <Stack key={i} direction="row" spacing={1} sx={{ alignItems: "center" }}>
                      <ReadText value={r.text} />
                      <Chip size="small" label={`güven ${(r.confs.reduce((a, b) => a + b, 0) / Math.max(1, r.confs.length)).toFixed(2)}`} />
                    </Stack>
                  ))}
                  {rec.event && (
                    <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                      <DecisionChip value={rec.event.decision} /><Plate value={rec.event.candidate_plate} size="sm" />
                      <Button size="small" onClick={() => setDetail(rec.event!.id)}>Detay</Button>
                    </Stack>
                  )}
                </Stack>
              )}
            </Stack>
          </CardContent>
        </Card>
      </Grid>
      <EventDetail id={detail} onClose={() => setDetail(null)} />
    </Grid>
  );
}

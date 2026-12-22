import {
  Alert, Backdrop, Box, Button, Card, CardContent, CardHeader, Chip, CircularProgress, Grid, Stack, Table, TableBody, TextField,
  TableCell, TableHead, TableRow, Typography,
} from "@mui/material";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useRun, useToast } from "../context";

interface Status { durum: "calisiyor" | "tamam" | "hata"; islem?: string; mesaj: string; zaman: string; surum?: string }
interface Info { version: string; install: "git" | "zip"; can_rollback: boolean; repo: string; service: boolean; status: Status | null; log: string }
interface Backup { name: string; ts: string; kind: string; size: number; images: boolean }
type Started = { started: boolean; message: string };
interface Check { available: boolean; current: string; latest: string; behind: number | null }

const KIND: Record<string, string> = {
  gunluk: "Günlük", elle: "Elle", guncelleme: "Güncelleme öncesi", migration: "Şema güncellemesi öncesi",
  "geri-yukleme-oncesi": "Geri yükleme öncesi",
};
const ISLEM: Record<string, string> = { guncelleme: "Güncelleme", "geri-al": "Önceki sürüme dönüş", "geri-yukleme": "Yedek geri yükleme" };
const localTime = (t: string) => new Date(t).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" });   // sunucu yerel saati

export default function Maintenance() {
  const run = useRun();
  const toast = useToast();
  const [info, setInfo] = useState<Info | null>(null);
  const [backups, setBackups] = useState<Backup[]>([]);
  const [since, setSince] = useState("");
  const [busy, setBusy] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [showLog, setShowLog] = useState(false);
  const [chk, setChk] = useState<Check | null>(null);
  const [chkErr, setChkErr] = useState("");
  const [checking, setChecking] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  const load = () => Promise.all([
    api<Info>("/api/maintenance/info").then(setInfo),
    api<Backup[]>("/api/maintenance/backups").then(setBackups),
  ]).catch(() => {});
  const check = () => {
    setChecking(true);
    setChkErr("");
    api<Check>("/api/maintenance/update/check").then(setChk, (e) => { setChk(null); setChkErr(e?.message ?? String(e)); })
      .finally(() => setChecking(false));
  };
  useEffect(() => { load(); check(); }, []);

  // İş başladı: servis kapanıp açılana (ya da betik bitene) kadar bekle, sonra yeni arayüzü yükle
  const waitForService = (byStatus: boolean) => {
    setWaiting(true);
    let down = false;
    const tick = async () => {
      try {
        const i = await api<Info>("/api/maintenance/info");
        if (byStatus ? i.status?.durum !== "calisiyor" : down) { location.reload(); return; }
        setInfo(i);
      } catch { down = true; }
      window.setTimeout(tick, 2000);
    };
    window.setTimeout(tick, 3000);
  };

  const start = async (label: string, fn: () => Promise<Started>, byStatus = true) => {
    setBusy(label);
    const r = await run(fn);
    setBusy("");
    if (!r) return;
    if (r.started) waitForService(byStatus); else { toast(r.message, "info"); load(); check(); }
  };

  const updateOnline = () => {
    const how = info?.install === "git" ? "git ile en son sürüm çekilecek" : `GitHub'daki son sürüm (${info?.repo}) indirilecek`;
    if (confirm(`Güncelleme: ${how}. Önce veritabanı yedeklenir, servis birkaç dakika kapalı kalır. Devam edilsin mi?`))
      start("Güncelleme hazırlanıyor (indirme sürebilir)…", () => api<Started>("/api/maintenance/update/online", { method: "POST" }));
  };
  const uploadZip = (f: File | undefined) => {
    if (file.current) file.current.value = "";
    if (!f || !confirm(`"${f.name}" ile güncellensin mi? Önce veritabanı yedeklenir, servis birkaç dakika kapalı kalır.`)) return;
    const fd = new FormData();
    fd.append("file", f);
    start("Paket yükleniyor…", () => api<Started>("/api/maintenance/update/upload", { body: fd }));
  };
  const rollback = () => {
    if (confirm("Bir önceki sürüme dönülsün mü? Servis yeniden başlar."))
      start("Başlatılıyor…", () => api<Started>("/api/maintenance/rollback", { method: "POST" }));
  };
  const restart = () => {
    if (confirm("Servis yeniden başlatılsın mı? Kameralar ve bariyer kontrolü yarım dakika kadar duracak."))
      start("Başlatılıyor…", () => api<Started>("/api/maintenance/restart", { method: "POST" }), false);
  };
  const backupNow = async () => {
    if (await run(() => api("/api/maintenance/backups", { method: "POST" }), "Yedek alındı")) load();
  };
  const restore = (b: Backup) => {
    if (confirm(`${localTime(b.ts)} tarihli yedek geri yüklensin mi?\n\nBu tarihten sonraki TÜM kayıtlar (geçişler, eklenen araç/daire/misafirler, ayar değişiklikleri) kaybolur. Mevcut veritabanının yedeği önce alınır. Servis yeniden başlar.`))
      start("Başlatılıyor…", () => api<Started>(`/api/maintenance/backups/${b.name}/restore`, { method: "POST" }));
  };

  const st = info?.status;
  const noService = info?.service === false;   // run.ps1 ile açılmış: servis gerektiren işler yapılamaz
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 6 }}>
        <Card sx={{ height: "100%" }}>
          <CardHeader title="Sürüm ve güncelleme" />
          <CardContent sx={{ pt: 0 }}>
            <Stack spacing={2}>
              <Typography>Kurulu sürüm: <b>{info?.version ?? "…"}</b> <Chip size="small" label={info?.install === "git" ? "git kurulumu" : "paket kurulumu"} /></Typography>
              {noService && (
                <Alert severity="warning">
                  Uygulama Windows servisi olarak çalışmıyor. Güncelleme, yeniden başlatma ve geri yükleme için servis kurulu olmalı
                  (deploy\windows\install-service.ps1); o zamana kadar guncelle.cmd kullanın. Güncel olup olmadığını yine de kontrol edebilirsiniz.
                </Alert>
              )}
              {checking ? (
                <Alert severity="info" icon={<CircularProgress size={20} />}>GitHub'da yeni sürüm var mı bakılıyor…</Alert>
              ) : chkErr ? (
                <Alert severity="warning">Güncelleme kontrol edilemedi: {chkErr}</Alert>
              ) : chk?.available ? (
                <Alert severity="info">
                  <b>Yeni sürüm var:</b> {chk.current} → {chk.latest}{chk.behind ? ` (${chk.behind} yeni değişiklik)` : ""}. Yüklemek için "Güncelle".
                </Alert>
              ) : chk && <Alert severity="success">Güncel, yeni sürüm yok ({chk.current}).</Alert>}
              {st?.durum === "hata" && (
                <Alert severity="error">{ISLEM[st.islem ?? ""] ?? "Son işlem"} başarısız ({localTime(st.zaman)}): {st.mesaj || "hata"}</Alert>
              )}
              {st?.durum === "tamam" && (
                <Typography variant="body2" color="text.secondary">
                  Son işlem: {ISLEM[st.islem ?? ""] ?? "işlem"}, {localTime(st.zaman)}. {st.mesaj}
                </Typography>
              )}
              <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1 }}>
                <Button variant="contained" onClick={updateOnline} disabled={!!busy || checking || !chk?.available}>Güncelle</Button>
                <Button variant="outlined" onClick={check} disabled={!!busy || checking}>Güncellemeyi kontrol et</Button>
                <Button variant="outlined" onClick={() => file.current?.click()} disabled={!!busy || noService}>Zip yükle</Button>
                <input ref={file} type="file" accept=".zip" hidden onChange={(e) => uploadZip(e.target.files?.[0])} />
                {info?.can_rollback && <Button variant="outlined" color="warning" onClick={rollback} disabled={!!busy || noService}>Önceki sürüme dön</Button>}
                <Button variant="outlined" color="warning" onClick={restart} disabled={!!busy || noService}>Servisi yeniden başlat</Button>
              </Stack>
              <Typography variant="body2" color="text.secondary">
                İnternet yoksa: plaka-guncelleme-*.zip dosyasını başka bir bilgisayarda GitHub'ın Releases sayfasından indirip "Zip yükle" ile verin.
                Güncellemeden önce veritabanı yedeklenir; yeni sürüm açılmazsa eski sürüme ve yedeğe kendiliğinden dönülür.
              </Typography>
              {info?.log && (
                <Box>
                  <Button size="small" onClick={() => setShowLog(!showLog)}>{showLog ? "Günlüğü gizle" : "Son işlemin günlüğü"}</Button>
                  {showLog && <Box component="pre" sx={{ fontSize: 12, maxHeight: 300, overflow: "auto", bgcolor: "action.hover", p: 1, borderRadius: 1, whiteSpace: "pre-wrap" }}>{info.log}</Box>}
                </Box>
              )}
            </Stack>
          </CardContent>
        </Card>
      </Grid>

      <Grid size={{ xs: 12, md: 6 }}>
        <Card sx={{ height: "100%" }}>
          <CardHeader title="Veritabanı yedekleri" subheader="Her gün otomatik alınır; her türden son 14 yedek saklanır (data\backups)"
                      action={<Button onClick={backupNow} disabled={!!busy}>Şimdi yedek al</Button>} />
          <CardContent sx={{ pt: 0 }}>
            <Table size="small">
              <TableHead><TableRow><TableCell>Tarih</TableCell><TableCell>Tür</TableCell><TableCell align="right">Boyut</TableCell><TableCell /></TableRow></TableHead>
              <TableBody>
                {backups.map((b) => (
                  <TableRow key={b.name}>
                    <TableCell>{localTime(b.ts)}</TableCell>
                    <TableCell>{KIND[b.kind] ?? b.kind}{b.images && " + fotoğraflar"}</TableCell>
                    <TableCell align="right">{(b.size / 1048576).toFixed(1)} MB</TableCell>
                    <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                      <Button size="small" href={`/api/maintenance/backups/${b.name}/download`}>İndir</Button>
                      <Button size="small" color="warning" onClick={() => restore(b)} disabled={!!busy || noService}>Geri yükle</Button>
                    </TableCell>
                  </TableRow>
                ))}
                {!backups.length && <TableRow><TableCell colSpan={4}>Henüz yedek yok</TableCell></TableRow>}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </Grid>

      <Grid size={{ xs: 12, md: 6 }}>
        <Card sx={{ height: "100%" }}>
          <CardHeader title="Eğitim verisi" subheader="Plaka kesitleri, olay fotoğrafları, okumalar ve etiketler tek zip (isim, daire, telefon içermez)" />
          <CardContent sx={{ pt: 0 }}>
            <Stack direction="row" spacing={1} sx={{ alignItems: "flex-start" }}>
              <TextField size="small" type="date" label="Bu tarihten sonrası" value={since} onChange={(e) => setSince(e.target.value)}
                slotProps={{ inputLabel: { shrink: true } }} helperText="Boş: hepsi" />
              <Button variant="contained" href={`/api/maintenance/training-export${since ? `?since=${since}` : ""}`}>İndir</Button>
            </Stack>
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              Hazırlanması veri miktarına göre birkaç dakika sürebilir. Etiketsiz olayların fotoğrafları 30 gün sonra silinir.
            </Typography>
          </CardContent>
        </Card>
      </Grid>

      <Backdrop open={!!busy || waiting} sx={{ zIndex: (t) => t.zIndex.modal + 1, flexDirection: "column", gap: 2, color: "#fff" }}>
        <CircularProgress color="inherit" />
        <Typography variant="h6">{busy || "İşlem sürüyor, servis yeniden başlatılıyor…"}</Typography>
        {waiting && <Typography>Sayfa kendiliğinden yenilenecek. Bu birkaç dakika sürebilir.</Typography>}
      </Backdrop>
    </Grid>
  );
}

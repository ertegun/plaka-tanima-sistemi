import {
  Alert, Button, Card, Dialog, DialogActions, DialogContent, DialogTitle, CardContent, CardHeader, Chip, Grid, MenuItem, Slider, Stack, Switch, Table, TableBody,
  TableCell, TableHead, TableRow, TextField, Typography, FormControlLabel,
} from "@mui/material";
import { useEffect, useState } from "react";
import { api, type DecisionCfg, type Gate, type GateCfg, type SystemStatus, type User, type VideoCfg } from "../api";
import GateEditor from "../components/GateEditor";
import { useRun } from "../context";

function Num({ label, value, onChange, step = 0.01, help }: { label: string; value: number | null; onChange: (v: number | null) => void; step?: number; help?: string }) {
  return (
    <TextField fullWidth size="small" type="number" label={label} value={value ?? ""} helperText={help}
      onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))} slotProps={{ htmlInput: { step } }} />
  );
}

export default function Settings() {
  const [cfg, setCfg] = useState<DecisionCfg | null>(null);
  const [video, setVideo] = useState<VideoCfg | null>(null);
  const [st, setSt] = useState<SystemStatus | null>(null);
  const [gates, setGates] = useState<Gate[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [nu, setNu] = useState({ username: "", password: "", role: "guard" });
  const [pw, setPw] = useState<{ user: User; value: string } | null>(null);
  const [gateCfgs, setGateCfgs] = useState<GateCfg[]>([]);
  const [editor, setEditor] = useState<{ open: boolean; gate: GateCfg | null }>({ open: false, gate: null });
  const run = useRun();

  const load = () => Promise.all([
    api<DecisionCfg>("/api/settings/decision").then(setCfg),
    api<VideoCfg>("/api/settings/video").then(setVideo),
    api<SystemStatus>("/api/status").then(setSt),
    api<Gate[]>("/api/gates").then(setGates),
    api<User[]>("/api/users").then(setUsers),
    api<GateCfg[]>("/api/settings/gates").then(setGateCfgs),
  ]);
  useEffect(() => { load().catch(() => {}); }, []);

  const upd = (p: Partial<DecisionCfg>) => setCfg((c) => (c ? { ...c, ...p } : c));
  const save = () => cfg && run(() => api("/api/settings/decision", { method: "PUT", json: cfg }), "Eşikler kaydedildi");
  const toggleVideo = async (enabled: boolean) => {
    if (!video) return;
    const r = await run(() => api<VideoCfg>("/api/settings/video", { method: "PUT", json: { ...video, enabled } }),
      enabled ? "Geçiş videosu açıldı" : "Geçiş videosu kapatıldı");
    if (r) setVideo(r);
  };
  const checkRelay = async (id: string) => {
    const r = await run(() => api<{ online: boolean; status: any }>(`/api/gates/${id}/relay/check`, { method: "POST" }));
    if (r) run(async () => { if (!r.online) throw new Error("Röleye ulaşılamadı: " + JSON.stringify(r.status)); }, "Röle çevrimiçi");
  };
  const removeGate = async (g: Gate) => {
    if (!window.confirm(`"${g.name}" kapısı silinsin mi? Geçmiş olaylar silinmez.`)) return;
    if (await run(() => api(`/api/settings/gates/${g.id}`, { method: "DELETE" }), "Kapı silindi")) load();
  };
  const addUser = async () => {
    if (await run(() => api("/api/users", { json: nu }), "Kullanıcı eklendi")) { setNu({ username: "", password: "", role: "guard" }); load(); }
  };
  const savePw = async () => {
    if (!pw) return;
    const u = pw.user;
    if (await run(() => api(`/api/users/${u.id}`, { method: "PUT", json: { username: u.username, role: u.role, active: u.active, password: pw.value } }), "Parola değişti")) {
      localStorage.removeItem(`parola:${u.username}`);   // giriş ekranında hatırlanan eski parola
      setPw(null);
    }
  };
  const toggleUser = async (u: User) => {
    if (await run(() => api(`/api/users/${u.id}`, { method: "PUT", json: { username: u.username, role: u.role, active: !u.active } }))) load();
  };

  return (
    <Grid container spacing={2}>
      <GateEditor open={editor.open} initial={editor.gate} onClose={() => setEditor({ open: false, gate: null })} onSaved={() => load().catch(() => {})} />
      <Grid size={{ xs: 12, md: 6 }}>
        <Card>
          <CardHeader title="Karar eşikleri" subheader="Değişiklikler hemen uygulanır ve data/runtime.json'a kaydedilir" />
          {cfg && (
            <CardContent sx={{ pt: 0 }}>
              <Typography variant="body2" gutterBottom>Bantlar: reddet &lt; <b>{cfg.t_low.toFixed(2)}</b> ≤ şüpheli &lt; <b>{cfg.t_high.toFixed(2)}</b> ≤ otomatik aç</Typography>
              <Slider value={[cfg.t_low, cfg.t_high]} min={0.3} max={1} step={0.01} valueLabelDisplay="auto" disableSwap
                onChange={(_, v) => { const [lo, hi] = v as number[]; upd({ t_low: lo, t_high: hi }); }} sx={{ mb: 2 }} />
              <Grid container spacing={2}>
                <Grid size={6}><Num label="Misafir açma eşiği" value={cfg.guest_t_high} onChange={(v) => upd({ guest_t_high: v })} /></Grid>
                <Grid size={6}><Num label="Min. aday farkı (R2)" value={cfg.margin_min} onChange={(v) => upd({ margin_min: v ?? 0 })} help="Tek karakter farkı ≈ 0.125" /></Grid>
                <Grid size={6}><Num label="Min. tutan karakter (R1)" step={1} value={cfg.min_matching_chars} onChange={(v) => upd({ min_matching_chars: v ?? 0 })} /></Grid>
                <Grid size={6}><Num label="Bekleme süresi sn (R6)" step={1} value={cfg.cooldown_s} onChange={(v) => upd({ cooldown_s: v ?? 0 })} /></Grid>
                <Grid size={6}><Num label="OCR ağırlığı" step={0.05} value={cfg.weights.ocr} onChange={(v) => upd({ weights: { ...cfg.weights, ocr: v ?? 0 } })} /></Grid>
                <Grid size={6}><Num label="Tutarlılık ağırlığı" step={0.05} value={cfg.weights.consistency} onChange={(v) => upd({ weights: { ...cfg.weights, consistency: v ?? 0 } })} /></Grid>
                <Grid size={6}><FormControlLabel control={<Switch checked={cfg.require_city_code} onChange={(e) => upd({ require_city_code: e.target.checked })} />} label="İl kodu zorunlu" /></Grid>
                <Grid size={6}><FormControlLabel control={<Switch checked={cfg.anti_passback} onChange={(e) => upd({ anti_passback: e.target.checked })} />} label="Anti-passback" /></Grid>
              </Grid>
              {cfg.anti_passback && <Alert severity="warning" sx={{ mt: 1 }}>Anti-passback sadece çıkış da kameralıysa açılmalı; yoksa içeride görünen araçlar tekrar giremez.</Alert>}
              <Button variant="contained" sx={{ mt: 2 }} onClick={save}>Kaydet</Button>
            </CardContent>
          )}
        </Card>
      </Grid>

      <Grid size={{ xs: 12, md: 6 }}>
        <Stack spacing={2}>
          <Card>
            <CardHeader title="Sistem" />
            {st && (
              <CardContent sx={{ pt: 0 }}>
                <Table size="small"><TableBody>
                  {[
                    ["Sürüm", st.version],
                    ["Çalışma süresi", `${Math.round(st.uptime_s / 60)} dk`],
                    ["ALPR", <>{st.alpr} {!st.alpr_available && <Chip size="small" color="error" label="yüklü değil" />}</>],
                    ["Bellek", `${st.rss_mb ?? "?"} MB`],
                    ["CPU", `%${st.cpu_percent ?? "?"}`],
                    ["Görüntü saklama", `${st.retention_days} gün`],
                    ["Test modu", st.dev_mode ? "açık" : "kapalı"],
                  ].map(([k, v], i) => <TableRow key={i}><TableCell sx={{ color: "text.secondary" }}>{k}</TableCell><TableCell>{v}</TableCell></TableRow>)}
                </TableBody></Table>
              </CardContent>
            )}
          </Card>
          <Card>
            <CardHeader title="Geçiş videosu" subheader="Hareketin başından bariyer açılışına kadar düşük çözünürlüklü kısa klip" />
            {video && (
              <CardContent sx={{ pt: 0 }}>
                <FormControlLabel control={<Switch checked={video.enabled} onChange={(e) => toggleVideo(e.target.checked)} />}
                  label={video.enabled ? "Kayıt açık" : "Kayıt kapalı"} />
                <Typography variant="body2" color="text.secondary">
                  {video.width} px, {video.fps} fps, en fazla {video.max_s} sn. Klipler görüntülerle aynı sürede silinir.
                  Kapalıyken de kapıda bekleme süresi (ilk hareketten açılışa) her olaya kaydedilir.
                </Typography>
              </CardContent>
            )}
          </Card>
          <Card>
            <CardHeader title="Kapılar" subheader="Kamera, röle ve hareket bölgesi buradan düzenlenir"
              action={<Button size="small" variant="outlined" onClick={() => setEditor({ open: true, gate: null })}>Yeni kapı</Button>} />
            <CardContent sx={{ pt: 0 }}>
              <Table size="small">
                <TableHead><TableRow><TableCell>Kapı</TableCell><TableCell>Yön</TableCell><TableCell>Kamera</TableCell><TableCell>Röle</TableCell><TableCell /></TableRow></TableHead>
                <TableBody>
                  {gates.map((g) => (
                    <TableRow key={g.id}>
                      <TableCell>{g.name}</TableCell><TableCell>{g.direction}</TableCell>
                      <TableCell><Chip size="small" variant="outlined" color={g.camera_online ? "success" : "error"} label={g.camera_online ? "açık" : "kapalı"} /></TableCell>
                      <TableCell><Typography variant="caption">{g.relay_url}</Typography> <Chip size="small" variant="outlined" color={g.relay_online ? "success" : "error"} label={g.relay_online ? "açık" : "kapalı"} /></TableCell>
                      <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                        <Button size="small" onClick={() => setEditor({ open: true, gate: gateCfgs.find((c) => c.id === g.id) ?? null })}
                          disabled={!gateCfgs.some((c) => c.id === g.id)}>Düzenle</Button>
                        <Button size="small" onClick={() => checkRelay(g.id)}>Röle test</Button>
                        <Button size="small" color="error" onClick={() => removeGate(g)}>Sil</Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </Stack>
      </Grid>

      <Grid size={12}>
        <Card>
          <CardHeader title="Kullanıcılar" />
          <CardContent sx={{ pt: 0 }}>
            <Table size="small">
              <TableHead><TableRow><TableCell>Kullanıcı</TableCell><TableCell>Rol</TableCell><TableCell>Durum</TableCell><TableCell /></TableRow></TableHead>
              <TableBody>
                {users.map((u) => (
                  <TableRow key={u.id}>
                    <TableCell>{u.username}</TableCell><TableCell>{u.role === "admin" ? "Admin" : u.role === "guard" ? "Görevli" : "Sakin"}</TableCell>
                    <TableCell>{u.active ? "aktif" : "pasif"}</TableCell>
                    <TableCell align="right"><Button size="small" onClick={() => setPw({ user: u, value: "" })}>Parola</Button><Button size="small" onClick={() => toggleUser(u)}>{u.active ? "Pasifleştir" : "Aktifleştir"}</Button></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Stack direction="row" spacing={1} sx={{ mt: 2 }}>
              <TextField size="small" label="Kullanıcı adı" value={nu.username} onChange={(e) => setNu({ ...nu, username: e.target.value })} />
              <TextField size="small" type="password" label="Parola (min 4)" value={nu.password} onChange={(e) => setNu({ ...nu, password: e.target.value })} />
              <TextField size="small" select label="Rol" value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value })} sx={{ minWidth: 120 }}>
                <MenuItem value="guard">Görevli</MenuItem><MenuItem value="admin">Admin</MenuItem>
              </TextField>
              <Button variant="outlined" disabled={!nu.username || nu.password.length < 4} onClick={addUser}>Ekle</Button>
            </Stack>
            <Dialog open={!!pw} onClose={() => setPw(null)}>
              <DialogTitle>{pw?.user.username}: yeni parola</DialogTitle>
              <DialogContent>
                <TextField type="password" label="Parola (min 4)" autoFocus fullWidth sx={{ mt: 1 }} value={pw?.value ?? ""}
                           onChange={(e) => pw && setPw({ ...pw, value: e.target.value })} />
              </DialogContent>
              <DialogActions>
                <Button onClick={() => setPw(null)}>Vazgeç</Button>
                <Button variant="contained" disabled={(pw?.value.length ?? 0) < 4} onClick={savePw}>Kaydet</Button>
              </DialogActions>
            </Dialog>
          </CardContent>
        </Card>
      </Grid>
    </Grid>
  );
}

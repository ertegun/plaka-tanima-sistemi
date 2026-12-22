import {
  Alert, Box, Button, Card, CardContent, CardHeader, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, Grid,
  LinearProgress, MenuItem, Paper, Slider, Stack, Switch, Tab, Table, TableBody, TableCell, TableHead, TableRow, Tabs, TextField, Typography,
} from "@mui/material";
import { useEffect, useState, type ReactNode } from "react";
import { api, type DecisionCfg, type Gate, type GateCfg, type Occupancy, type Parking, type SystemStatus, type User } from "../api";
import GateEditor, { slug } from "../components/GateEditor";
import { useRun } from "../context";

function Num({ label, value, onChange, step = 0.01, help }: { label: string; value: number | null; onChange: (v: number | null) => void; step?: number; help?: ReactNode }) {
  return (
    <TextField fullWidth size="small" type="number" label={label} value={value ?? ""} helperText={help}
      onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))} slotProps={{ htmlInput: { step } }} />
  );
}

function Toggle({ title, help, checked, onChange }: { title: string; help: ReactNode; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "flex-start" }}>
      <Switch checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <Box sx={{ pt: 1 }}>
        <Typography variant="body2" sx={{ fontWeight: 500 }}>{title}</Typography>
        <Typography variant="caption" color="text.secondary">{help}</Typography>
      </Box>
    </Stack>
  );
}

function Section({ title, subheader, action, children }: { title: string; subheader?: ReactNode; action?: ReactNode; children: ReactNode }) {
  return (
    <Card variant="outlined">
      <CardHeader title={title} subheader={subheader} action={action} slotProps={{ title: { variant: "subtitle1", fontWeight: 600 }, subheader: { variant: "body2" } }} />
      <CardContent sx={{ pt: 0 }}>{children}</CardContent>
    </Card>
  );
}

function Meter({ value, label }: { value?: number; label: string }) {
  if (value == null) return <>?</>;
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "center", minWidth: 200 }}>
      <LinearProgress variant="determinate" value={Math.min(100, value)} color={value > 85 ? "error" : value > 60 ? "warning" : "primary"} sx={{ flex: 1, height: 8, borderRadius: 1 }} />
      <Typography variant="body2" sx={{ minWidth: 110 }}>{label}</Typography>
    </Stack>
  );
}

const uptime = (s: number) => {
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return [d && `${d} gün`, (d || h) && `${h} sa`, `${m} dk`].filter(Boolean).join(" ");
};

/** Otopark adı ve kapasitesi. Kimlik ilk kayıtta addan üretilir ve sonra değişmez (içerideki araçlar ona bağlı). */
function Parkings() {
  const [rows, setRows] = useState<(Parking & Partial<Occupancy>)[]>([]);
  const run = useRun();
  useEffect(() => { api<Occupancy[]>("/api/parkings").then(setRows).catch(() => {}); }, []);
  const upd = (i: number, p: Partial<Parking>) => setRows((r) => r.map((x, j) => (j === i ? { ...x, ...p } : x)));
  const save = async () => {
    const used = new Set(rows.map((r) => r.id).filter(Boolean));
    const body = rows.map((r) => {
      if (r.id) return { id: r.id, name: r.name, capacity: r.capacity };
      let id = slug(r.name) || "otopark", n = 2;
      while (used.has(id)) id = `${slug(r.name) || "otopark"}-${n++}`;
      used.add(id);
      return { id, name: r.name, capacity: r.capacity };
    });
    const res = await run(() => api<Occupancy[]>("/api/settings/parkings", { method: "PUT", json: body }), "Otoparklar kaydedildi");
    if (res) setRows(res);
  };
  return (
    <Section title="Otoparklar" subheader="Deneysel: içerideki sayısı yalnız plakası okunan giriş/çıkışlardan hesaplanır; çıkış sensörle yapılıyorsa gerçek sayıyı vermez. Kapıları Kapılar sekmesinden bir otoparka bağlayın."
      action={<Button size="small" onClick={() => setRows((r) => [...r, { id: "", name: "", capacity: 0 }])}>Otopark ekle</Button>}>
      <Table size="small">
        <TableHead><TableRow><TableCell>Ad</TableCell><TableCell>Kapasite (araç)</TableCell><TableCell align="right">Şu an içeride</TableCell><TableCell /></TableRow></TableHead>
        <TableBody>
          {rows.map((r, i) => (
            <TableRow key={r.id || `yeni-${i}`}>
              <TableCell><TextField size="small" value={r.name} placeholder="ör. Ana otopark" onChange={(e) => upd(i, { name: e.target.value })} /></TableCell>
              <TableCell><TextField size="small" type="number" value={r.capacity} sx={{ width: 120 }} helperText={r.capacity ? undefined : "0: tanımsız"}
                onChange={(e) => upd(i, { capacity: Math.max(0, Math.round(Number(e.target.value) || 0)) })} /></TableCell>
              <TableCell align="right">{r.inside ?? "—"}</TableCell>
              <TableCell align="right">
                <Button size="small" color="error" onClick={() => setRows((x) => x.filter((_, j) => j !== i))}>Sil</Button>
              </TableCell>
            </TableRow>
          ))}
          {rows.length === 0 && <TableRow><TableCell colSpan={4} sx={{ color: "text.secondary" }}>Otopark tanımlı değil. Ana sayfada doluluk göstermek için ekleyin.</TableCell></TableRow>}
        </TableBody>
      </Table>
      <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 1 }}>
        İçeride sayısı kayıtlı araçların ve tek seferlik misafirlerin giriş/çıkış okumalarından tutulur. Otoparkı seçilmemiş kapılar ilk otoparka sayılır.
        Yanlış kalan araç Araçlar sayfasından içeride/dışarıda olarak düzeltilebilir.
      </Typography>
      <Box sx={{ mt: 2 }}><Button variant="contained" disabled={rows.some((r) => !r.name.trim())} onClick={save}>Kaydet</Button></Box>
    </Section>
  );
}

const TABS = ["Karar kuralları", "Kapılar", "Otoparklar", "Kullanıcılar", "Sistem"];

export default function Settings() {
  const [tab, setTab] = useState(0);
  const [cfg, setCfg] = useState<DecisionCfg | null>(null);
  const [st, setSt] = useState<SystemStatus | null>(null);
  const [gates, setGates] = useState<Gate[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [nu, setNu] = useState({ username: "", password: "", role: "guard" });
  const [pw, setPw] = useState<{ user: User; value: string } | null>(null);
  const [gateCfgs, setGateCfgs] = useState<GateCfg[]>([]);
  const [parkings, setParkings] = useState<Parking[]>([]);
  const [editor, setEditor] = useState<{ open: boolean; gate: GateCfg | null }>({ open: false, gate: null });
  const run = useRun();

  const load = () => Promise.all([
    api<DecisionCfg>("/api/settings/decision").then(setCfg),
    api<Gate[]>("/api/gates").then(setGates),
    api<User[]>("/api/users").then(setUsers),
    api<GateCfg[]>("/api/settings/gates").then(setGateCfgs),
    api<Parking[]>("/api/parkings").then(setParkings),
  ]);
  useEffect(() => { load().catch(() => {}); }, []);
  // Sistem sekmesi açıkken CPU/bellek canlı yenilenir
  useEffect(() => {
    if (tab !== 4) return;
    const f = () => api<SystemStatus>("/api/status").then(setSt).catch(() => {});
    f();
    const t = setInterval(f, 5000);
    return () => clearInterval(t);
  }, [tab]);

  const upd = (p: Partial<DecisionCfg>) => setCfg((c) => (c ? { ...c, ...p } : c));
  const save = () => cfg && run(() => api("/api/settings/decision", { method: "PUT", json: cfg }), "Eşikler kaydedildi");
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
    <Stack spacing={2}>
      <GateEditor open={editor.open} initial={editor.gate} onClose={() => setEditor({ open: false, gate: null })} onSaved={() => load().catch(() => {})} />
      <Paper variant="outlined">
        <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" allowScrollButtonsMobile>
          {TABS.map((t) => <Tab key={t} label={t} />)}
        </Tabs>
      </Paper>

      {tab === 0 && cfg && (
        <Stack spacing={2}>
          <Alert severity="info">
            Her geçişte okunan plaka kayıtlı plakalarla karşılaştırılır ve 0–1 arası bir <b>güven puanı</b> çıkar.
            Puan ve aşağıdaki kurallar kararı belirler. Değişiklikler <b>Kaydet</b>'e basınca hemen uygulanır (data/runtime.json).
          </Alert>
          <Section title="Puan eşikleri" subheader="Puan hangi aralıktaysa o karar verilir">
            <Stack direction="row" spacing={1} sx={{ mb: 1, flexWrap: "wrap", rowGap: 1 }}>
              <Chip size="small" color="error" variant="outlined" label={`Reddet: < ${cfg.t_low.toFixed(2)}`} />
              <Chip size="small" color="warning" variant="outlined" label={`Şüpheli (görevli onaylar): ${cfg.t_low.toFixed(2)} – ${cfg.t_high.toFixed(2)}`} />
              <Chip size="small" color="success" variant="outlined" label={`Otomatik aç: ≥ ${cfg.t_high.toFixed(2)}`} />
            </Stack>
            <Box sx={{ px: 1 }}>
              <Slider value={[cfg.t_low, cfg.t_high]} min={0.3} max={1} step={0.01} valueLabelDisplay="auto" disableSwap
                marks={[{ value: 0.3, label: "0.30" }, { value: 0.55, label: "0.55" }, { value: 0.8, label: "0.80" }, { value: 1, label: "1.00" }]}
                onChange={(_, v) => { const [lo, hi] = v as number[]; upd({ t_low: lo, t_high: hi }); }} />
            </Box>
            <Typography variant="caption" color="text.secondary" component="p" sx={{ mb: 2 }}>
              Sol tutamaç: altındaki okumalar reddedilir. Sağ tutamaç: üstündekiler bariyeri kendiliğinden açar.
              Sağı yükseltmek yanlış açmayı azaltır ama şüpheli kuyruğunu büyütür.
            </Typography>
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Num label="Misafir açma eşiği" value={cfg.guest_t_high} onChange={(v) => upd({ guest_t_high: v })}
                  help="Misafir plakaları için otomatik açma eşiği (genelde daha sıkı tutulur). Boş bırakılırsa yukarıdaki eşik kullanılır." />
              </Grid>
            </Grid>
          </Section>

          <Section title="Ek kurallar" subheader="Puan yüksek olsa bile bu koşullar sağlanmazsa araç otomatik açılmaz, şüpheliye düşer">
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Num label="En az tutan karakter" step={1} value={cfg.min_matching_chars} onChange={(v) => upd({ min_matching_chars: v ?? 0 })}
                  help="Okunan plakada kayıtlı plakayla birebir aynı olması gereken en az karakter sayısı (R1)." />
              </Grid>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Num label="En az aday farkı" value={cfg.margin_min} onChange={(v) => upd({ margin_min: v ?? 0 })}
                  help="Okuma iki kayıtlı plakaya da benziyorsa, aradaki benzerlik farkı bundan azsa karışma riski var sayılır (R2). Tek karakter farkı ≈ 0.125." />
              </Grid>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Num label="Tekrar açma bekleme süresi (sn)" step={1} value={cfg.cooldown_s} onChange={(v) => upd({ cooldown_s: v ?? 0 })}
                  help="Aynı kapı açıldıktan sonra bu süre içinde aynı araç tekrar okunursa yeniden açılmaz, başka araçsa görevliye sorulur (R6)." />
              </Grid>
            </Grid>
            <Divider sx={{ my: 2 }} />
            <Stack spacing={1.5}>
              <Toggle title="İl kodu tutmalı" checked={cfg.require_city_code} onChange={(v) => upd({ require_city_code: v })}
                help="Plakanın baştaki il kodu (34, 06…) kayıtlıdan farklı okunduysa otomatik açılmaz. İl kodu hiç okunamadıysa (parlama, kesik görüntü) bu kural engel olmaz." />
              <Toggle title="Çift giriş engeli (anti-passback)" checked={cfg.anti_passback} onChange={(v) => upd({ anti_passback: v })}
                help="Sistemin içeride bildiği bir araç, önce çıkış yapmadan tekrar giriş kapısından açtıramaz (aynı plakanın kopyalanmasına ve plaka paylaşımına karşı)." />
              {cfg.anti_passback && <Alert severity="warning">Bunu sadece çıkış kapısında da kamera varsa açın. Yoksa çıkışlar görülmez, araçlar hep içeride sanılır ve tekrar giremez.</Alert>}
            </Stack>
          </Section>

          <Section title="Puan ağırlıkları" subheader="Güven puanı bu iki parçanın ağırlıklı ortalamasıdır">
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Num label="Benzerlik ağırlığı" step={0.05} value={cfg.weights.ocr} onChange={(v) => upd({ weights: { ...cfg.weights, ocr: v ?? 0 } })}
                  help="Okunan plakanın kayıtlı plakaya ne kadar benzediği." />
              </Grid>
              <Grid size={{ xs: 12, sm: 6 }}>
                <Num label="Tutarlılık ağırlığı" step={0.05} value={cfg.weights.consistency} onChange={(v) => upd({ weights: { ...cfg.weights, consistency: v ?? 0 } })}
                  help="Geçiş boyunca çekilen karelerde aynı plakanın ne sıklıkla okunduğu." />
              </Grid>
            </Grid>
          </Section>
          <Box><Button variant="contained" onClick={save}>Kaydet</Button></Box>
        </Stack>
      )}

      {tab === 1 && (
        <Section title="Kapılar" subheader="Kamera, röle ve hareket bölgesi buradan düzenlenir"
          action={<Button size="small" variant="contained" onClick={() => setEditor({ open: true, gate: null })}>Yeni kapı</Button>}>
          <Table size="small">
            <TableHead><TableRow><TableCell>Kamera</TableCell><TableCell>Fiziksel kapı</TableCell><TableCell>Otopark</TableCell><TableCell>Yön</TableCell><TableCell>Kamera</TableCell><TableCell>Röle</TableCell><TableCell /></TableRow></TableHead>
            <TableBody>
              {gates.map((g) => (
                <TableRow key={g.id}>
                  <TableCell>{g.name}</TableCell><TableCell>{g.door}</TableCell><TableCell>{(parkings.find((p) => p.id === g.parking) ?? parkings[0])?.name ?? "—"}</TableCell><TableCell>{g.direction === "entry" ? "Giriş" : g.direction === "exit" ? "Çıkış" : "İki yön"}</TableCell>
                  <TableCell><Chip size="small" variant="outlined" color={g.camera_online ? "success" : "error"} label={g.camera_online ? "bağlı" : "bağlı değil"} /></TableCell>
                  <TableCell><Chip size="small" variant="outlined" color={g.relay_online ? "success" : "error"} label={g.relay_online ? "bağlı" : "bağlı değil"} /> <Typography variant="caption" color="text.secondary">{g.relay_url}</Typography></TableCell>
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
        </Section>
      )}

      {tab === 2 && <Parkings />}

      {tab === 3 && (
        <Section title="Kullanıcılar" subheader="Admin her şeyi yönetir; Görevli canlı ekranı izler, şüphelileri onaylar ve elle açar">
          <Table size="small">
            <TableHead><TableRow><TableCell>Kullanıcı</TableCell><TableCell>Rol</TableCell><TableCell>Durum</TableCell><TableCell /></TableRow></TableHead>
            <TableBody>
              {users.map((u) => (
                <TableRow key={u.id}>
                  <TableCell>{u.username}</TableCell><TableCell>{u.role === "admin" ? "Admin" : u.role === "guard" ? "Görevli" : "Sakin"}</TableCell>
                  <TableCell><Chip size="small" variant="outlined" color={u.active ? "success" : "default"} label={u.active ? "aktif" : "pasif"} /></TableCell>
                  <TableCell align="right"><Button size="small" onClick={() => setPw({ user: u, value: "" })}>Parola</Button><Button size="small" onClick={() => toggleUser(u)}>{u.active ? "Pasifleştir" : "Aktifleştir"}</Button></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Typography variant="subtitle2" sx={{ mt: 3, mb: 1 }}>Yeni kullanıcı</Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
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
        </Section>
      )}

      {tab === 4 && (
        <Section title="Sistem" subheader="5 saniyede bir yenilenir">
          {!st ? <LinearProgress /> : (
            <Table size="small"><TableBody>
              {([
                ["Sürüm", st.version],
                ["Çalışma süresi", uptime(st.uptime_s)],
                ["Plaka okuma (ALPR)", <>{st.alpr} {!st.alpr_available && <Chip size="small" color="error" label="yüklü değil" />}</>],
                ["İşlemci (tüm bilgisayar)", <Meter value={st.cpu_percent} label={`%${st.cpu_percent ?? "?"}`} />],
                ["İşlemci (bu uygulama)", <Meter value={st.proc_cpu_percent} label={`%${st.proc_cpu_percent ?? "?"}`} />],
                ["Bellek (tüm bilgisayar)", <Meter value={st.mem_percent} label={st.mem_total_mb ? `%${st.mem_percent} / ${(st.mem_total_mb / 1000).toFixed(1)} GB` : "?"} />],
                ["Bellek (bu uygulama)", `${st.rss_mb ?? "?"} MB`],
                ["Görüntü saklama", `${st.retention_days} gün`],
                ["Test modu", st.dev_mode ? "açık" : "kapalı"],
              ] as [string, ReactNode][]).map(([k, v]) => <TableRow key={k}><TableCell sx={{ color: "text.secondary", width: 220 }}>{k}</TableCell><TableCell>{v}</TableCell></TableRow>)}
            </TableBody></Table>
          )}
        </Section>
      )}
    </Stack>
  );
}

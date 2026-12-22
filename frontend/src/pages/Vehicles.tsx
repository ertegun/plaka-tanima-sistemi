import {
  Autocomplete, Button, Card, CardContent, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, Grid,
  IconButton, MenuItem, Stack, Switch, Table, TableBody, TableCell, TableHead, TableRow, TextField, Tooltip, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import EditIcon from "@mui/icons-material/Edit";
import HistoryIcon from "@mui/icons-material/History";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, fmtTime, type Unit, type Vehicle } from "../api";
import { useAuth, useRun } from "../context";
import { natCmp, Plate, useSort } from "../components/common";

const VTYPES = ["", "otomobil", "suv", "ticari", "motosiklet"];
const PRESENCE: Record<string, { label: string; color: "success" | "default" }> = {
  inside: { label: "İçeride", color: "success" }, outside: { label: "Dışarıda", color: "default" }, unknown: { label: "Bilinmiyor", color: "default" },
};
export const unitLabel = (u: Unit) => `${u.block} ${u.number}`.trim() + (u.owner_name ? ` · ${u.owner_name}` : "");

type Form = Omit<Vehicle, "id"> & { id?: number };
const EMPTY: Form = { plate: "", unit_id: null, make_model: "", color: "", vtype: "", active: true, t_high_override: null, cover_event_id: null, note: "" };

export default function Vehicles() {
  const [list, setList] = useState<Vehicle[]>([]);
  const [units, setUnits] = useState<Unit[]>([]);
  const [q, setQ] = useState("");
  const [form, setForm] = useState<Form | null>(null);
  const { isAdmin } = useAuth();
  const run = useRun();
  const nav = useNavigate();

  const load = () => Promise.all([api<Vehicle[]>("/api/vehicles"), api<Unit[]>("/api/units")]).then(([v, u]) => {
    setList(v); setUnits(u.sort((a, b) => natCmp(`${a.block} ${a.number}`, `${b.block} ${b.number}`)));
  });
  useEffect(() => { load().catch(() => {}); }, []);

  const save = async () => {
    if (!form) return;
    const body = { ...form, t_high_override: form.t_high_override || null };
    const r = await run(() => api(form.id ? `/api/vehicles/${form.id}` : "/api/vehicles", { method: form.id ? "PUT" : "POST", json: body }), "Kaydedildi");
    if (r) { setForm(null); load(); }
  };
  const togglePresence = async (v: Vehicle) => {
    const state = v.presence === "inside" ? "outside" : "inside";
    if (await run(() => api(`/api/vehicles/${v.id}/presence`, { method: "PUT", json: { state } }))) load();
  };
  const remove = async () => {
    if (!form?.id || !confirm("Araç silinsin mi?")) return;
    const r = await run(() => api(`/api/vehicles/${form.id}`, { method: "DELETE" }), "Silindi");
    if (r) { setForm(null); load(); }
  };

  const qu = q.toUpperCase(), qtr = q.toLocaleUpperCase("tr"); // isimde i/İ için Türkçe büyük harf
  const shown = list.filter((v) => !q || v.plate.includes(qu.replace(/\s/g, "")) || (v.unit_label ?? "").toUpperCase().includes(qu)
    || (v.owner_name ?? "").toLocaleUpperCase("tr").includes(qtr));
  const { sorted, head } = useSort(shown, {
    plate: (v) => v.plate, unit: (v) => v.unit_label, owner: (v) => v.owner_name, car: (v) => [v.make_model, v.color, v.vtype].filter(Boolean).join(" "),
    presence: (v) => PRESENCE[v.presence ?? "unknown"].label, seen: (v) => v.last_seen, active: (v) => (v.active ? 0 : 1),
  }, "unit");
  const f = form;
  const upd = (patch: Partial<Form>) => setForm((x) => (x ? { ...x, ...patch } : x));

  return (
    <Card>
      <CardContent>
        <Stack direction="row" spacing={1.5} sx={{ mb: 2, alignItems: "center" }}>
          <Typography variant="h6" sx={{ flex: 1 }}>Araçlar <Typography component="span" color="text.secondary">({list.length})</Typography></Typography>
          <TextField size="small" label="Ara (plaka / daire / sahip)" value={q} onChange={(e) => setQ(e.target.value)} />
          {isAdmin && <Button variant="contained" startIcon={<AddIcon />} onClick={() => setForm({ ...EMPTY })}>Araç ekle</Button>}
        </Stack>
        <Table size="small">
          <TableHead>
            <TableRow>{head("plate", "Plaka")}{head("unit", "Daire")}{head("owner", "Sahip")}{head("car", "Araç")}{head("presence", "Durum")}{head("seen", "Son görülme")}{head("active", "Kayıt")}<TableCell align="right" /></TableRow>
          </TableHead>
          <TableBody>
            {sorted.map((v) => (
              <TableRow key={v.id} hover>
                <TableCell>
                  <Plate value={v.plate} size="sm" />{" "}
                  {v.valid_tr === false && <Tooltip title="Türk plaka formatına uymuyor"><Chip size="small" color="warning" label="format?" /></Tooltip>}
                </TableCell>
                <TableCell>{v.unit_label || "—"}</TableCell>
                <TableCell>{v.owner_name || "—"}</TableCell>
                <TableCell>{[v.make_model, v.color, v.vtype].filter(Boolean).join(" · ")}</TableCell>
                <TableCell>
                  <Tooltip title={isAdmin ? "Tıkla: içeride/dışarıda düzelt (otopark doluluğu)" : ""}>
                    <Chip size="small" variant="outlined" color={PRESENCE[v.presence ?? "unknown"].color} label={PRESENCE[v.presence ?? "unknown"].label}
                      onClick={isAdmin ? () => togglePresence(v) : undefined} />
                  </Tooltip>
                </TableCell>
                <TableCell>{fmtTime(v.last_seen)}</TableCell>
                <TableCell>{v.active ? <Chip size="small" color="success" label="Aktif" /> : <Chip size="small" label="Pasif" />}</TableCell>
                <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                  <Tooltip title="Geçişler"><IconButton size="small" onClick={() => nav(`/gecmis?plate=${v.plate}`)}><HistoryIcon fontSize="small" /></IconButton></Tooltip>
                  {isAdmin && <Tooltip title="Düzenle"><IconButton size="small" onClick={() => setForm({ ...v })}><EditIcon fontSize="small" /></IconButton></Tooltip>}
                </TableCell>
              </TableRow>
            ))}
            {shown.length === 0 && <TableRow><TableCell colSpan={7} sx={{ textAlign: "center", color: "text.secondary", py: 4 }}>Araç yok</TableCell></TableRow>}
          </TableBody>
        </Table>
      </CardContent>

      <Dialog open={!!f} onClose={() => setForm(null)} maxWidth="sm" fullWidth>
        <DialogTitle>{f?.id ? "Araç düzenle" : "Araç ekle"}</DialogTitle>
        {f && (
          <DialogContent>
            <Grid container spacing={2} sx={{ mt: 0.5 }}>
              <Grid size={6}><TextField fullWidth autoFocus required label="Plaka" value={f.plate} onChange={(e) => upd({ plate: e.target.value.toUpperCase() })} helperText="Ör. 34 ABC 123" /></Grid>
              <Grid size={6}>
                <Autocomplete options={units} getOptionLabel={unitLabel} value={units.find((u) => u.id === f.unit_id) ?? null}
                  onChange={(_, u) => upd({ unit_id: u?.id ?? null })} noOptionsText="Daire bulunamadı"
                  renderInput={(p) => <TextField {...p} label="Daire" placeholder="Ara…" />} />
              </Grid>
              <Grid size={6}><TextField fullWidth label="Marka / model" value={f.make_model} onChange={(e) => upd({ make_model: e.target.value })} /></Grid>
              <Grid size={3}><TextField fullWidth label="Renk" value={f.color} onChange={(e) => upd({ color: e.target.value })} /></Grid>
              <Grid size={3}>
                <TextField fullWidth select label="Tip" value={f.vtype} onChange={(e) => upd({ vtype: e.target.value })}>
                  {VTYPES.map((t) => <MenuItem key={t} value={t}>{t || "—"}</MenuItem>)}
                </TextField>
              </Grid>
              <Grid size={6}>
                <TextField fullWidth type="number" label="Özel açma eşiği" value={f.t_high_override ?? ""}
                  onChange={(e) => upd({ t_high_override: e.target.value === "" ? null : Number(e.target.value) })}
                  helperText="Boş = genel eşik. Yükseltirsen bu araç için daha temkinli olur."
                  slotProps={{ htmlInput: { step: 0.01, min: 0.5, max: 1 } }} />
              </Grid>
              <Grid size={6}>
                <FormControlLabel control={<Switch checked={f.active} onChange={(e) => upd({ active: e.target.checked })} />}
                  label={f.active ? "Aktif" : "Pasif"} />
              </Grid>
              <Grid size={12}><TextField fullWidth label="Not" value={f.note} onChange={(e) => upd({ note: e.target.value })} /></Grid>
            </Grid>
          </DialogContent>
        )}
        <DialogActions>
          {f?.id && <Button color="error" onClick={remove} sx={{ mr: "auto" }}>Sil</Button>}
          <Button onClick={() => setForm(null)}>Vazgeç</Button>
          <Button variant="contained" onClick={save} disabled={!f || f.plate.replace(/\s/g, "").length < 5}>Kaydet</Button>
        </DialogActions>
      </Dialog>
    </Card>
  );
}

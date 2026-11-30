import {
  Button, Card, CardContent, CardHeader, Chip, FormControlLabel, Grid, MenuItem, Stack, Switch, Table, TableBody,
  TableCell, TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from "@mui/material";
import { useEffect, useState } from "react";
import { api, fmtTime, type Guest, type Unit } from "../api";
import { useRun } from "../context";
import { Plate } from "../components/common";
import { unitLabel } from "./Vehicles";

const STATUS: Record<string, { label: string; color: "success" | "warning" | "default" | "error" | "info" }> = {
  active: { label: "Aktif", color: "success" }, inside: { label: "İçeride", color: "info" }, used: { label: "Kullanıldı", color: "default" },
  expired: { label: "Süresi doldu", color: "error" }, cancelled: { label: "İptal", color: "default" },
};

export default function Guests() {
  const [list, setList] = useState<Guest[]>([]);
  const [units, setUnits] = useState<Unit[]>([]);
  const [all, setAll] = useState(false);
  const [plate, setPlate] = useState("");
  const [unitId, setUnitId] = useState<number | "">("");
  const [kind, setKind] = useState<"single" | "timed">("single");
  const [hours, setHours] = useState(24);
  const [uses, setUses] = useState<string>("");
  const [note, setNote] = useState("");
  const run = useRun();

  const load = () => api<Guest[]>(`/api/guests?all=${all}`).then(setList);
  useEffect(() => { load().catch(() => {}); }, [all]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api<Unit[]>("/api/units").then(setUnits).catch(() => {}); }, []);
  const unitName = (id: number | null) => { const u = units.find((x) => x.id === id); return u ? unitLabel(u) : "—"; };

  const save = async () => {
    const r = await run(() => api("/api/guests", { json: {
      plate, unit_id: unitId === "" ? null : unitId, kind, hours, note,
      remaining_uses: kind === "timed" && uses ? Number(uses) : null,
    } }), "Misafir kaydedildi");
    if (r) { setPlate(""); setNote(""); setUses(""); load(); }
  };
  const cancel = async (id: number) => { if (await run(() => api(`/api/guests/${id}/cancel`, { method: "POST" }), "İptal edildi")) load(); };

  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 4 }}>
        <Card>
          <CardHeader title="Misafir kaydı" subheader="Tek seferlik: ilk girişte kullanılır, çıkışta kapanır" />
          <CardContent>
            <Stack spacing={2}>
              <TextField label="Plaka" required value={plate} onChange={(e) => setPlate(e.target.value.toUpperCase())} />
              <TextField select label="Daire" value={unitId} onChange={(e) => setUnitId(e.target.value === "" ? "" : Number(e.target.value))}>
                <MenuItem value="">—</MenuItem>
                {units.map((u) => <MenuItem key={u.id} value={u.id}>{unitLabel(u)}</MenuItem>)}
              </TextField>
              <ToggleButtonGroup exclusive fullWidth size="small" value={kind} onChange={(_, v) => v && setKind(v)}>
                <ToggleButton value="single">Tek seferlik</ToggleButton>
                <ToggleButton value="timed">Süreli</ToggleButton>
              </ToggleButtonGroup>
              <TextField type="number" label="Geçerlilik (saat)" value={hours} onChange={(e) => setHours(Number(e.target.value))}
                slotProps={{ htmlInput: { min: 1, step: 1 } }} />
              {kind === "timed" && <TextField type="number" label="Giriş hakkı" helperText="Boş = süre boyunca sınırsız" value={uses}
                onChange={(e) => setUses(e.target.value)} slotProps={{ htmlInput: { min: 1 } }} />}
              <TextField label="Not" value={note} onChange={(e) => setNote(e.target.value)} />
              <Button variant="contained" onClick={save} disabled={plate.replace(/\s/g, "").length < 5 || hours < 1}>Kaydet</Button>
            </Stack>
          </CardContent>
        </Card>
      </Grid>
      <Grid size={{ xs: 12, md: 8 }}>
        <Card>
          <CardHeader title="Misafir kayıtları" action={<FormControlLabel control={<Switch checked={all} onChange={(e) => setAll(e.target.checked)} />} label="Geçmiş dahil" />} />
          <CardContent sx={{ pt: 0 }}>
            <Table size="small">
              <TableHead><TableRow><TableCell>Plaka</TableCell><TableCell>Daire</TableCell><TableCell>Tür</TableCell><TableCell>Bitiş</TableCell><TableCell>Hak</TableCell><TableCell>Durum</TableCell><TableCell /></TableRow></TableHead>
              <TableBody>
                {list.map((g) => (
                  <TableRow key={g.id} hover>
                    <TableCell><Plate value={g.plate} size="sm" /></TableCell>
                    <TableCell>{unitName(g.unit_id)}</TableCell>
                    <TableCell>{g.kind === "single" ? "Tek seferlik" : "Süreli"}</TableCell>
                    <TableCell>{fmtTime(g.valid_to)}</TableCell>
                    <TableCell>{g.remaining_uses ?? "∞"}</TableCell>
                    <TableCell><Chip size="small" color={STATUS[g.status]?.color ?? "default"} label={STATUS[g.status]?.label ?? g.status} /></TableCell>
                    <TableCell align="right">{["active", "inside"].includes(g.status) && <Button size="small" color="error" onClick={() => cancel(g.id)}>İptal</Button>}</TableCell>
                  </TableRow>
                ))}
                {list.length === 0 && <TableRow><TableCell colSpan={7}><Typography color="text.secondary" sx={{ textAlign: "center", py: 3 }}>Kayıt yok</Typography></TableCell></TableRow>}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </Grid>
    </Grid>
  );
}

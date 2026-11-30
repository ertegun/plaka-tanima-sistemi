import {
  Button, Card, CardContent, Dialog, DialogActions, DialogContent, DialogTitle, Grid, IconButton, Stack, Table,
  TableBody, TableCell, TableHead, TableRow, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import EditIcon from "@mui/icons-material/Edit";
import { useEffect, useState } from "react";
import { api, type Unit } from "../api";
import { useAuth, useRun } from "../context";
import { useSort } from "../components/common";

type Form = Omit<Unit, "id" | "vehicle_count"> & { id?: number };
const EMPTY: Form = { block: "", number: "", owner_name: "", phone: "", note: "" };

export default function Units() {
  const [list, setList] = useState<Unit[]>([]);
  const [form, setForm] = useState<Form | null>(null);
  const { isAdmin } = useAuth();
  const run = useRun();

  const load = () => api<Unit[]>("/api/units").then(setList);
  useEffect(() => { load().catch(() => {}); }, []);

  const save = async () => {
    if (!form) return;
    const { id, ...body } = form;
    const r = await run(() => api(id ? `/api/units/${id}` : "/api/units", { method: id ? "PUT" : "POST", json: body }), "Kaydedildi");
    if (r) { setForm(null); load(); }
  };
  const remove = async () => {
    if (!form?.id || !confirm("Daire silinsin mi?")) return;
    const r = await run(() => api(`/api/units/${form.id}`, { method: "DELETE" }), "Silindi");
    if (r) { setForm(null); load(); }
  };
  const { sorted, head } = useSort(list, {
    block: (u) => `${u.block} ${u.number}`.trim(), number: (u) => `${u.number} ${u.block}`,
    owner: (u) => u.owner_name, phone: (u) => u.phone, cars: (u) => u.vehicle_count ?? 0,
  }, "block");
  const upd = (p: Partial<Form>) => setForm((x) => (x ? { ...x, ...p } : x));

  return (
    <Card>
      <CardContent>
        <Stack direction="row" sx={{ mb: 2, alignItems: "center" }}>
          <Typography variant="h6" sx={{ flex: 1 }}>Daireler <Typography component="span" color="text.secondary">({list.length})</Typography></Typography>
          {isAdmin && <Button variant="contained" startIcon={<AddIcon />} onClick={() => setForm({ ...EMPTY })}>Daire ekle</Button>}
        </Stack>
        <Table size="small">
          <TableHead><TableRow>{head("block", "Blok")}{head("number", "No")}{head("owner", "Sahip")}{head("phone", "Telefon")}{head("cars", "Araç")}<TableCell /></TableRow></TableHead>
          <TableBody>
            {sorted.map((u) => (
              <TableRow key={u.id} hover>
                <TableCell>{u.block}</TableCell><TableCell>{u.number}</TableCell><TableCell>{u.owner_name}</TableCell>
                <TableCell>{u.phone}</TableCell><TableCell>{u.vehicle_count}</TableCell>
                <TableCell align="right">{isAdmin && <IconButton size="small" onClick={() => setForm({ ...u })}><EditIcon fontSize="small" /></IconButton>}</TableCell>
              </TableRow>
            ))}
            {list.length === 0 && <TableRow><TableCell colSpan={6} sx={{ textAlign: "center", color: "text.secondary", py: 4 }}>Daire yok</TableCell></TableRow>}
          </TableBody>
        </Table>
      </CardContent>

      <Dialog open={!!form} onClose={() => setForm(null)} maxWidth="sm" fullWidth>
        <DialogTitle>{form?.id ? "Daire düzenle" : "Daire ekle"}</DialogTitle>
        {form && (
          <DialogContent>
            <Grid container spacing={2} sx={{ mt: 0.5 }}>
              <Grid size={4}><TextField fullWidth autoFocus label="Blok" value={form.block} onChange={(e) => upd({ block: e.target.value })} /></Grid>
              <Grid size={4}><TextField fullWidth required label="Daire no" value={form.number} onChange={(e) => upd({ number: e.target.value })} /></Grid>
              <Grid size={4}><TextField fullWidth label="Telefon" value={form.phone} onChange={(e) => upd({ phone: e.target.value })} /></Grid>
              <Grid size={12}><TextField fullWidth label="Sahip / sakin" value={form.owner_name} onChange={(e) => upd({ owner_name: e.target.value })} /></Grid>
              <Grid size={12}><TextField fullWidth label="Not" value={form.note} onChange={(e) => upd({ note: e.target.value })} /></Grid>
            </Grid>
          </DialogContent>
        )}
        <DialogActions>
          {form?.id && <Button color="error" onClick={remove} sx={{ mr: "auto" }}>Sil</Button>}
          <Button onClick={() => setForm(null)}>Vazgeç</Button>
          <Button variant="contained" onClick={save} disabled={!form?.number}>Kaydet</Button>
        </DialogActions>
      </Dialog>
    </Card>
  );
}

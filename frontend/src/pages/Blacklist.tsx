import {
  Button, Card, CardContent, CardHeader, Grid, Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography,
} from "@mui/material";
import { useEffect, useState } from "react";
import { api, fmtTime, type BlacklistItem } from "../api";
import { useRun } from "../context";
import { Plate } from "../components/common";

export default function Blacklist() {
  const [list, setList] = useState<BlacklistItem[]>([]);
  const [plate, setPlate] = useState("");
  const [note, setNote] = useState("");
  const run = useRun();

  const load = () => api<BlacklistItem[]>("/api/blacklist").then(setList);
  useEffect(() => { load().catch(() => {}); }, []);

  const save = async () => {
    if (await run(() => api("/api/blacklist", { json: { plate, note } }), "Kara listeye eklendi")) { setPlate(""); setNote(""); load(); }
  };
  const remove = async (b: BlacklistItem) => {
    if (!window.confirm(`${b.plate} kara listeden çıkarılsın mı?`)) return;
    if (await run(() => api(`/api/blacklist/${b.id}`, { method: "DELETE" }), "Kara listeden çıkarıldı")) load();
  };

  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 4 }}>
        <Card>
          <CardHeader title="Kara listeye ekle" subheader="Bu plakaya kapı hiç açılmaz; görüldüğünde canlı ekranda sesli uyarı çıkar" />
          <CardContent>
            <Stack spacing={2}>
              <TextField label="Plaka" required value={plate} onChange={(e) => setPlate(e.target.value.toUpperCase())} />
              <TextField label="Neden" helperText="Görevliye uyarıda gösterilir" value={note} onChange={(e) => setNote(e.target.value)} />
              <Button variant="contained" color="error" onClick={save} disabled={plate.replace(/\s/g, "").length < 5}>Ekle</Button>
            </Stack>
          </CardContent>
        </Card>
      </Grid>
      <Grid size={{ xs: 12, md: 8 }}>
        <Card>
          <CardHeader title="Kara liste" />
          <CardContent sx={{ pt: 0 }}>
            <Table size="small">
              <TableHead><TableRow><TableCell>Plaka</TableCell><TableCell>Neden</TableCell><TableCell>Eklenme</TableCell><TableCell /></TableRow></TableHead>
              <TableBody>
                {list.map((b) => (
                  <TableRow key={b.id} hover>
                    <TableCell><Plate value={b.plate} size="sm" /></TableCell>
                    <TableCell>{b.note || "—"}</TableCell>
                    <TableCell>{fmtTime(b.created_at)}</TableCell>
                    <TableCell align="right"><Button size="small" onClick={() => remove(b)}>Çıkar</Button></TableCell>
                  </TableRow>
                ))}
                {list.length === 0 && <TableRow><TableCell colSpan={4}><Typography color="text.secondary" sx={{ textAlign: "center", py: 3 }}>Kara listede plaka yok</Typography></TableCell></TableRow>}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </Grid>
    </Grid>
  );
}

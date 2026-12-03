import { Button, Card, CardContent, MenuItem, Stack, TablePagination, TextField, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, DECISION_LABEL, type EventItem, type Gate } from "../api";
import EventDetail from "../components/EventDetail";
import EventTable from "../components/EventTable";

export default function History() {
  const [sp, setSp] = useSearchParams();
  const [gates, setGates] = useState<Gate[]>([]);
  const [data, setData] = useState<{ total: number; items: EventItem[] }>({ total: 0, items: [] });
  const [detail, setDetail] = useState<number | null>(null);
  const [plate, setPlate] = useState(sp.get("plate") ?? "");
  const page = Number(sp.get("page") ?? 0);
  const rows = Number(sp.get("rows") ?? 50);

  useEffect(() => { api<Gate[]>("/api/gates").then(setGates).catch(() => {}); }, []);
  useEffect(() => {
    const qs = new URLSearchParams({ limit: String(rows), offset: String(page * rows) });
    for (const k of ["plate", "decision", "gate_id", "since", "until"]) { const v = sp.get(k); if (v) qs.set(k, v); }
    api<{ total: number; items: EventItem[] }>(`/api/events?${qs}`).then(setData).catch(() => {});
  }, [sp, page, rows]);

  const set = (k: string, v: string) => {
    const n = new URLSearchParams(sp);
    if (v) n.set(k, v); else n.delete(k);
    n.delete("page");
    setSp(n);
  };

  return (
    <Card>
      <CardContent>
        <Stack direction="row" spacing={1.5} sx={{ mb: 2, alignItems: "center", flexWrap: "wrap", rowGap: 1.5 }}>
          <Typography variant="h6" sx={{ flex: 1 }}>Geçmiş <Typography component="span" color="text.secondary">({data.total} kayıt)</Typography></Typography>
          <TextField size="small" label="Plaka" value={plate} onChange={(e) => setPlate(e.target.value.toUpperCase())}
            onKeyDown={(e) => e.key === "Enter" && set("plate", plate)} />
          <TextField size="small" select label="Karar" value={sp.get("decision") ?? ""} onChange={(e) => set("decision", e.target.value)} sx={{ minWidth: 160 }}>
            <MenuItem value="">Tümü</MenuItem>
            {Object.entries(DECISION_LABEL).map(([k, v]) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          </TextField>
          <TextField size="small" select label="Kapı" value={sp.get("gate_id") ?? ""} onChange={(e) => set("gate_id", e.target.value)} sx={{ minWidth: 140 }}>
            <MenuItem value="">Tümü</MenuItem>
            {gates.map((g) => <MenuItem key={g.id} value={g.id}>{g.name}</MenuItem>)}
          </TextField>
          <TextField size="small" type="date" label="Başlangıç" value={sp.get("since")?.slice(0, 10) ?? ""}
            onChange={(e) => set("since", e.target.value ? `${e.target.value}T00:00:00` : "")} slotProps={{ inputLabel: { shrink: true } }} />
          <TextField size="small" type="date" label="Bitiş" value={sp.get("until")?.slice(0, 10) ?? ""}
            onChange={(e) => set("until", e.target.value ? `${e.target.value}T23:59:59` : "")} slotProps={{ inputLabel: { shrink: true } }} />
          <Button onClick={() => set("plate", plate)}>Ara</Button>
          <Button color="inherit" onClick={() => { setPlate(""); setSp(new URLSearchParams()); }}>Temizle</Button>
        </Stack>
        <EventTable items={data.items} onOpen={setDetail} />
        <TablePagination component="div" count={data.total} page={page} rowsPerPage={rows} rowsPerPageOptions={[25, 50, 100, 200]}
          labelRowsPerPage="Sayfa başına" labelDisplayedRows={({ from, to, count }) => `${from}–${to} / ${count}`}
          onPageChange={(_, p) => { const n = new URLSearchParams(sp); n.set("page", String(p)); setSp(n); }}
          onRowsPerPageChange={(e) => { const n = new URLSearchParams(sp); n.set("rows", e.target.value); n.delete("page"); setSp(n); }} />
      </CardContent>
      <EventDetail id={detail} onClose={() => setDetail(null)} ids={data.items.map((e) => e.id)} onNav={setDetail} />
    </Card>
  );
}

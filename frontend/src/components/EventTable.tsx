import { Table, TableBody, TableCell, TableHead, TableRow } from "@mui/material";
import { DIRECTION_LABEL, fmtSecs, fmtTime, type EventItem } from "../api";
import { DecisionChip, Owner, Plate, ReadText, Thumb } from "./common";

// Açılmayan (şüpheli/ret) kayıtta eşleşme önerisi "bu kişiye açıldı" gibi okunuyor; onlarda gizlenir.
const shown = (e: EventItem) => e.decision !== "suspicious" && e.decision !== "denied";

export default function EventTable({ items, onOpen, dense, openedOnly }: { items: EventItem[]; onOpen: (id: number) => void; dense?: boolean; openedOnly?: boolean }) {
  return (
    <Table size={dense ? "small" : "medium"} stickyHeader>
      <TableHead>
        <TableRow>
          <TableCell>Zaman</TableCell>
          <TableCell>Kapı</TableCell>
          <TableCell>Yön</TableCell>
          <TableCell>Okunan</TableCell>
          <TableCell>Eşleşen</TableCell>
          <TableCell>Sahip / daire</TableCell>
          <TableCell align="right">Puan</TableCell>
          <TableCell>Karar</TableCell>
          <TableCell align="right" title="İlk hareketten bariyerin açılmasına">Bekleme</TableCell>
          <TableCell>Plaka görüntüsü</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {items.map((e) => (
          <TableRow key={e.id} hover sx={{ cursor: "pointer" }} onClick={() => onOpen(e.id)}>
            <TableCell sx={{ whiteSpace: "nowrap" }}>{fmtTime(e.ts)}</TableCell>
            <TableCell>{e.gate_id}</TableCell>
            <TableCell>{DIRECTION_LABEL[e.direction] ?? e.direction}</TableCell>
            <TableCell><ReadText value={e.read_text} /></TableCell>
            <TableCell>{(!openedOnly || shown(e)) && <Plate value={e.candidate_plate} size="sm" />}</TableCell>
            <TableCell>{(!openedOnly || shown(e)) && <Owner e={e} />}</TableCell>
            <TableCell align="right">{e.score ? e.score.toFixed(2) : ""}</TableCell>
            <TableCell><DecisionChip value={e.decision} /></TableCell>
            <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>{fmtSecs(e.wait_s)}</TableCell>
            <TableCell><Thumb path={e.crop_path} height={36} /></TableCell>
          </TableRow>
        ))}
        {items.length === 0 && (
          <TableRow><TableCell colSpan={10} sx={{ color: "text.secondary", textAlign: "center", py: 4 }}>Kayıt yok</TableCell></TableRow>
        )}
      </TableBody>
    </Table>
  );
}

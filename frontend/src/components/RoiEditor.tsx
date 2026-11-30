import { Box, Typography } from "@mui/material";
import { useRef, useState, type PointerEvent } from "react";

export type Roi = [number, number, number, number];

const clamp = (v: number) => Math.min(1, Math.max(0, v));
const r3 = (v: number) => Math.round(v * 1000) / 1000;

type Drag =
  | { kind: "draw"; x0: number; y0: number }
  | { kind: "move"; x0: number; y0: number; start: Roi }
  | { kind: "corner"; corner: 0 | 1 | 2 | 3; start: Roi };

/**
 * Kamera görüntüsü üzerinde hareket bölgesi (ROI) çizimi.
 * Boş alanda sürükle → yeni dikdörtgen · içinden sürükle → taşı · köşeden sürükle → boyutlandır.
 */
export default function RoiEditor({ image, value, onChange }: { image?: string | null; value: Roi; onChange: (r: Roi) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [x1, y1, x2, y2] = value;
  const latest = useRef(value);
  latest.current = value;

  const pos = (e: PointerEvent) => {
    const b = box.current!.getBoundingClientRect();
    return { x: clamp((e.clientX - b.left) / b.width), y: clamp((e.clientY - b.top) / b.height) };
  };

  const down = (e: PointerEvent, d: (p: { x: number; y: number }) => Drag) => {
    e.preventDefault();
    e.stopPropagation();
    box.current!.setPointerCapture(e.pointerId);
    setDrag(d(pos(e)));
  };

  const move = (e: PointerEvent) => {
    if (!drag) return;
    const { x, y } = pos(e);
    if (drag.kind === "draw") {
      onChange([r3(Math.min(drag.x0, x)), r3(Math.min(drag.y0, y)), r3(Math.max(drag.x0, x)), r3(Math.max(drag.y0, y))]);
    } else if (drag.kind === "move") {
      const [a, b, c, d] = drag.start;
      const dx = Math.min(Math.max(x - drag.x0, -a), 1 - c);
      const dy = Math.min(Math.max(y - drag.y0, -b), 1 - d);
      onChange([r3(a + dx), r3(b + dy), r3(c + dx), r3(d + dy)]);
    } else {
      const [a, b, c, d] = drag.start;
      // köşeler: 0 sol-üst, 1 sağ-üst, 2 sağ-alt, 3 sol-alt; karşı köşe sabit kalır
      const fx = drag.corner === 0 || drag.corner === 3 ? c : a;
      const fy = drag.corner === 0 || drag.corner === 1 ? d : b;
      onChange([r3(Math.min(fx, x)), r3(Math.min(fy, y)), r3(Math.max(fx, x)), r3(Math.max(fy, y))]);
    }
  };

  const up = () => {
    const wasDraw = drag?.kind === "draw";
    setDrag(null);
    // Yanlışlıkla tıklamayla oluşan çok küçük kutuyu engelle: tüm kareye dön
    const [a, b, c, d] = latest.current;
    if (wasDraw && (c - a < 0.05 || d - b < 0.05)) onChange([0, 0, 1, 1]);
  };

  const corners: [number, number][] = [[x1, y1], [x2, y1], [x2, y2], [x1, y2]];
  const cursors = ["nwse-resize", "nesw-resize", "nwse-resize", "nesw-resize"];

  return (
    <Box>
      <Box ref={box} onPointerDown={(e) => down(e, (p) => ({ kind: "draw", x0: p.x, y0: p.y }))} onPointerMove={move} onPointerUp={up}
        sx={{
          position: "relative", width: "100%", aspectRatio: "16 / 9", bgcolor: "grey.900", borderRadius: 1, overflow: "hidden",
          cursor: "crosshair", touchAction: "none", userSelect: "none",
          backgroundImage: image ? `url(${image})` : undefined, backgroundSize: "100% 100%",
        }}>
        {!image && (
          <Typography variant="body2" sx={{ color: "grey.500", position: "absolute", top: "50%", width: "100%", textAlign: "center", transform: "translateY(-50%)" }}>
            Kamera görüntüsü yok. Bölgeyi yine de çizebilirsiniz; doğru yerleştirmek için önce "Kamerayı dene" ile görüntü alın.
          </Typography>
        )}
        {/* ROI dışını karart */}
        <Box sx={{ position: "absolute", inset: 0, pointerEvents: "none", bgcolor: "rgba(0,0,0,.45)",
          clipPath: `polygon(0 0,100% 0,100% 100%,0 100%,0 0,${x1 * 100}% ${y1 * 100}%,${x1 * 100}% ${y2 * 100}%,${x2 * 100}% ${y2 * 100}%,${x2 * 100}% ${y1 * 100}%,${x1 * 100}% ${y1 * 100}%)` }} />
        <Box onPointerDown={(e) => down(e, (p) => ({ kind: "move", x0: p.x, y0: p.y, start: value }))}
          sx={{ position: "absolute", left: `${x1 * 100}%`, top: `${y1 * 100}%`, width: `${(x2 - x1) * 100}%`, height: `${(y2 - y1) * 100}%`,
            border: "2px solid #ffb300", cursor: "move", boxSizing: "border-box" }} />
        {corners.map(([cx, cy], i) => (
          <Box key={i} onPointerDown={(e) => down(e, () => ({ kind: "corner", corner: i as 0 | 1 | 2 | 3, start: value }))}
            sx={{ position: "absolute", left: `${cx * 100}%`, top: `${cy * 100}%`, width: 14, height: 14, ml: "-7px", mt: "-7px",
              bgcolor: "#ffb300", border: "2px solid #fff", borderRadius: "50%", cursor: cursors[i] }} />
        ))}
      </Box>
      <Typography variant="caption" color="text.secondary">
        Bölge: x {x1.toFixed(2)}–{x2.toFixed(2)}, y {y1.toFixed(2)}–{y2.toFixed(2)} · Boş alanda sürükleyerek yeni bölge çizin, köşelerden boyutlandırın.
        Bölge, aracın durduğu yeri ve plakayı kapsamalı; yaya yolu ve ağaç gibi sürekli hareket eden alanları dışarıda bırakın.
      </Typography>
    </Box>
  );
}

import { Box, Typography } from "@mui/material";
import { useRef, useState, type PointerEvent } from "react";

/** Çokgen köşeleri (oran, 0–1) */
export type Roi = [number, number][];

const clamp = (v: number) => Math.min(1, Math.max(0, v));
const r3 = (v: number) => Math.round(v * 1000) / 1000;
export const rectRoi = (x1: number, y1: number, x2: number, y2: number): Roi => [[x1, y1], [x2, y1], [x2, y2], [x1, y2]];

type Drag =
  | { kind: "draw"; x0: number; y0: number }
  | { kind: "move"; x0: number; y0: number; start: Roi }
  | { kind: "vertex"; i: number };

/**
 * Kamera görüntüsü üzerinde hareket bölgesi (ROI) çizimi — çokgen.
 * Boş alanda sürükle → yeni dikdörtgen · içinden sürükle → taşı · köşeyi sürükle → taşı ·
 * kenar ortasındaki küçük noktayı sürükle → yeni köşe · köşeye çift tıkla / sağ tıkla → sil.
 */
export default function RoiEditor({ image, value, onChange }: { image?: string | null; value: Roi; onChange: (r: Roi) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const latest = useRef(value);
  latest.current = value;
  const lastTap = useRef({ i: -1, t: 0 });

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

  const removeVertex = (i: number) => {
    if (value.length > 3) onChange(value.filter((_, j) => j !== i));
  };

  const vertexDown = (e: PointerEvent, i: number) => {
    const now = Date.now();
    const dbl = lastTap.current.i === i && now - lastTap.current.t < 400;
    lastTap.current = { i, t: now };
    if (e.button === 2 || dbl) {
      e.preventDefault();
      e.stopPropagation();
      removeVertex(i);
      return;
    }
    down(e, () => ({ kind: "vertex", i }));
  };

  const edgeDown = (e: PointerEvent, i: number) => {
    const [a, b] = [value[i], value[(i + 1) % value.length]];
    const p = [...value];
    p.splice(i + 1, 0, [r3((a[0] + b[0]) / 2), r3((a[1] + b[1]) / 2)]);
    onChange(p);
    down(e, () => ({ kind: "vertex", i: i + 1 }));
  };

  const move = (e: PointerEvent) => {
    if (!drag) return;
    const { x, y } = pos(e);
    if (drag.kind === "draw") {
      onChange(rectRoi(r3(Math.min(drag.x0, x)), r3(Math.min(drag.y0, y)), r3(Math.max(drag.x0, x)), r3(Math.max(drag.y0, y))));
    } else if (drag.kind === "move") {
      const xs = drag.start.map((p) => p[0]), ys = drag.start.map((p) => p[1]);
      const dx = Math.min(Math.max(x - drag.x0, -Math.min(...xs)), 1 - Math.max(...xs));
      const dy = Math.min(Math.max(y - drag.y0, -Math.min(...ys)), 1 - Math.max(...ys));
      onChange(drag.start.map(([px, py]) => [r3(px + dx), r3(py + dy)]));
    } else {
      const p = [...latest.current];
      p[drag.i] = [r3(x), r3(y)];
      onChange(p);
    }
  };

  const up = () => {
    const wasDraw = drag?.kind === "draw";
    setDrag(null);
    // Yanlışlıkla tıklamayla oluşan çok küçük kutuyu engelle: tüm kareye dön
    const xs = latest.current.map((p) => p[0]), ys = latest.current.map((p) => p[1]);
    if (wasDraw && (Math.max(...xs) - Math.min(...xs) < 0.05 || Math.max(...ys) - Math.min(...ys) < 0.05)) onChange(rectRoi(0, 0, 1, 1));
  };

  const pts = value.map(([x, y]) => `${x},${y}`).join(" ");
  const dot = { position: "absolute", borderRadius: "50%", transform: "translate(-50%, -50%)" } as const;

  return (
    <Box>
      <Box ref={box} onPointerDown={(e) => down(e, (p) => ({ kind: "draw", x0: p.x, y0: p.y }))} onPointerMove={move} onPointerUp={up}
        onContextMenu={(e) => e.preventDefault()}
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
        <svg viewBox="0 0 1 1" preserveAspectRatio="none" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}>
          {/* ROI dışını karart */}
          <path d={`M0 0H1V1H0Z M${value.map(([x, y]) => `${x} ${y}`).join(" L")}Z`} fill="rgba(0,0,0,.45)" fillRule="evenodd" />
          <polygon points={pts} fill="rgba(34,197,94,.2)" stroke="#22c55e" strokeWidth={2} vectorEffect="non-scaling-stroke"
            style={{ pointerEvents: "all", cursor: "move" }}
            onPointerDown={(e) => down(e, (p) => ({ kind: "move", x0: p.x, y0: p.y, start: value }))} />
        </svg>
        {value.map(([ax, ay], i) => {
          const [bx, by] = value[(i + 1) % value.length];
          return (
            <Box key={`m${i}`} title="Sürükleyerek köşe ekle" onPointerDown={(e) => edgeDown(e, i)}
              sx={{ ...dot, left: `${((ax + bx) / 2) * 100}%`, top: `${((ay + by) / 2) * 100}%`, width: 10, height: 10,
                bgcolor: "rgba(34,197,94,.6)", border: "1px solid #fff", cursor: "copy" }} />
          );
        })}
        {value.map(([x, y], i) => (
          <Box key={`v${i}`} title="Sürükle: taşı · Çift tık / sağ tık: sil" onPointerDown={(e) => vertexDown(e, i)}
            sx={{ ...dot, left: `${x * 100}%`, top: `${y * 100}%`, width: 14, height: 14,
              bgcolor: "#22c55e", border: "2px solid #fff", cursor: "grab" }} />
        ))}
      </Box>
      <Typography variant="caption" color="text.secondary">
        {value.length} köşeli bölge · Boş alanda sürükleyerek yeni dikdörtgen çizin; köşeleri sürükleyin; kenar ortasındaki küçük noktayı
        sürükleyerek köşe ekleyin; köşeye çift tıklayarak (veya sağ tıklayarak) silin.
        Bölge, aracın durduğu yeri ve plakayı kapsamalı; yaya yolu, ağaç, ataç yeri gibi sürekli hareket eden veya araç bekleyen alanları dışarıda bırakın.
      </Typography>
    </Box>
  );
}

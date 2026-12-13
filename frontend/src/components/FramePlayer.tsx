import { Box, IconButton, Slider, Stack, Typography } from "@mui/material";
import PauseIcon from "@mui/icons-material/Pause";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import { useEffect, useState } from "react";
import { imageUrl, type PassFrame } from "../api";

const STEP_MS = 300;      // kareler arası
const HOLD_MS = 1500;     // karar karesinde ve döngü sonunda bekle

/** Kare rengi: karar karesi yeşil, oylanan plakayı okuyan mavi, başka okuyan turuncu, plakasız yok. */
function color(f: PassFrame, readText: string) {
  if (f.best) return "success.main";
  if (!f.text) return null;
  return f.text === readText ? "info.main" : "warning.main";
}

/** Geçişte modele verilen kareleri peş peşe, döngüyle oynatır (video yerine). */
export default function FramePlayer({ frames, readText }: { frames: PassFrame[]; readText: string }) {
  const [i, setI] = useState(0);
  const [playing, setPlaying] = useState(true);
  const f = frames[Math.min(i, frames.length - 1)];

  useEffect(() => { setI(0); setPlaying(true); }, [frames]);
  useEffect(() => {
    if (!playing || frames.length < 2) return;
    const last = i === frames.length - 1;
    const t = setTimeout(() => setI(last ? 0 : i + 1), f.best || last ? HOLD_MS : STEP_MS);
    return () => clearTimeout(t);
  }, [i, playing, frames, f]);

  const c = color(f, readText);
  return (
    <Box>
      <Box onClick={() => setPlaying((p) => !p)}
        sx={{ position: "relative", cursor: "pointer", borderRadius: 1, overflow: "hidden", bgcolor: "black",
          outline: 4, outlineOffset: -4, outlineColor: c ?? "transparent" }}>
        <Box component="img" src={imageUrl(f.path)} alt="" sx={{ width: "100%", display: "block" }} />
        {f.box && c && (
          <Box sx={{ position: "absolute", border: 2, borderColor: c, left: `${f.box[0] * 100}%`, top: `${f.box[1] * 100}%`,
            width: `${(f.box[2] - f.box[0]) * 100}%`, height: `${(f.box[3] - f.box[1]) * 100}%` }} />
        )}
        <Typography variant="body2" sx={{ position: "absolute", left: 0, top: 0, px: 1, py: 0.25, bgcolor: "rgba(0,0,0,.7)",
          color: "#fff", fontFamily: "monospace" }}>
          +{f.t.toFixed(1)} sn · {i + 1}/{frames.length}
          {f.text ? ` · ${f.text} (${f.conf?.toFixed(2)})` : " · plaka yok"}
          {f.best && " · ★ karar karesi"}
        </Typography>
      </Box>
      <Stack direction="row" spacing={1} sx={{ alignItems: "center", px: 1 }}>
        <IconButton size="small" aria-label={playing ? "Durdur" : "Oynat"} onClick={() => setPlaying((p) => !p)}>
          {playing ? <PauseIcon /> : <PlayArrowIcon />}
        </IconButton>
        <Slider size="small" min={0} max={frames.length - 1} value={i} aria-label="Kare"
          onChange={(_, v) => { setPlaying(false); setI(v as number); }}
          marks={frames.flatMap((x, k) => (color(x, readText) ? [{ value: k }] : []))}
          sx={{ "& .MuiSlider-mark": { height: 8, width: 3, bgcolor: "info.main" } }} />
      </Stack>
      <Typography variant="caption" color="text.secondary">
        Çerçeve: <Box component="span" sx={{ color: "success.main" }}>yeşil</Box> karar karesi ·{" "}
        <Box component="span" sx={{ color: "info.main" }}>mavi</Box> aynı plaka okundu ·{" "}
        <Box component="span" sx={{ color: "warning.main" }}>turuncu</Box> farklı okuma · çerçevesiz: plaka bulunamadı
      </Typography>
    </Box>
  );
}

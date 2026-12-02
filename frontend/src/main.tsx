import { StrictMode, useEffect, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { Box, CircularProgress, CssBaseline, ThemeProvider, Typography, createTheme } from "@mui/material";
import { trTR } from "@mui/material/locale";
import App from "./App";
import { AuthProvider, LiveProvider, ToastProvider } from "./context";

const theme = createTheme(
  {
    cssVariables: { colorSchemeSelector: "class" },
    // useColorScheme() ile değiştirilir; seçim tarayıcıda (localStorage) saklanır.
    colorSchemes: {
      light: { palette: { primary: { main: "#1e40af" }, background: { default: "#f4f5f7" } } },
      dark: { palette: { primary: { main: "#60a5fa" }, background: { default: "#0f1115", paper: "#171a21" } } },
    },
    shape: { borderRadius: 8 },
    typography: { fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif' },
    components: {
      MuiCard: { defaultProps: { variant: "outlined" } },
      MuiButton: { defaultProps: { disableElevation: true }, styleOverrides: { root: { textTransform: "none" } } },
      MuiTableCell: { styleOverrides: { head: { fontWeight: 600, color: "var(--mui-palette-text-secondary)", fontSize: 12, textTransform: "uppercase" } } },
    },
  },
  trTR,
);

// Arayüz önbellekten (sw.js) açılıp servis henüz hazır değilse API'ye ulaşana kadar bekleme ekranı
function ServisBekle({ children }: { children: ReactNode }) {
  const [hazir, setHazir] = useState(false);
  useEffect(() => {
    let bitti = false;
    let t: number | undefined;
    const dene = () => fetch("/api/status", { cache: "no-store" }).then(
      () => { if (!bitti) setHazir(true); },   // herhangi bir HTTP yanıtı (401 dahil) = servis ayakta
      () => { if (!bitti) t = window.setTimeout(dene, 2000); },
    );
    dene();
    return () => { bitti = true; clearTimeout(t); };
  }, []);
  if (hazir) return children;
  return (
    <Box sx={{ minHeight: "100vh", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 3 }}>
      <CircularProgress size={56} />
      <Typography variant="h5">Lütfen bekleyin, program açılıyor…</Typography>
    </Box>
  );
}

if (import.meta.env.PROD && "serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider theme={theme} defaultMode="dark">
      <CssBaseline />
      <ServisBekle>
        <ToastProvider>
          <AuthProvider>
            <LiveProvider>
              <App />
            </LiveProvider>
          </AuthProvider>
        </ToastProvider>
      </ServisBekle>
    </ThemeProvider>
  </StrictMode>,
);

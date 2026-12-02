import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { CssBaseline, ThemeProvider, createTheme } from "@mui/material";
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

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider theme={theme} defaultMode="dark">
      <CssBaseline />
      <ToastProvider>
        <AuthProvider>
          <LiveProvider>
            <App />
          </LiveProvider>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>
  </StrictMode>,
);

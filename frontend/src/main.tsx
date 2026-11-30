import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { CssBaseline, ThemeProvider, createTheme } from "@mui/material";
import { trTR } from "@mui/material/locale";
import App from "./App";
import { AuthProvider, LiveProvider, ToastProvider } from "./context";

const theme = createTheme(
  {
    palette: {
      mode: "light",
      primary: { main: "#1e40af" },
      background: { default: "#f4f5f7" },
    },
    shape: { borderRadius: 8 },
    typography: { fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif' },
    components: {
      MuiCard: { defaultProps: { variant: "outlined" } },
      MuiButton: { defaultProps: { disableElevation: true }, styleOverrides: { root: { textTransform: "none" } } },
      MuiTableCell: { styleOverrides: { head: { fontWeight: 600, color: "#6b7280", fontSize: 12, textTransform: "uppercase" } } },
    },
  },
  trTR,
);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider theme={theme}>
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

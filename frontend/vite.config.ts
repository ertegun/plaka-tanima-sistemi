import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Geliştirme: `npm run dev` → http://localhost:5173 (API istekleri backend'e yönlenir)
// Üretim: `npm run build` → dist/ klasörünü backend servis eder
export default defineConfig({
  plugins: [react()],
  base: "/",
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://127.0.0.1:8585", ws: true, changeOrigin: true },
    },
  },
  build: { outDir: "dist", chunkSizeWarningLimit: 1500 },
});

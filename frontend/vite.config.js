import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, /api and /health are proxied to the FastAPI backend,
// so VITE_USE_API=1 works without CORS or a separate URL.
const backend = process.env.BISH_BACKEND || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: backend, changeOrigin: true },
      "/health": { target: backend, changeOrigin: true },
    },
  },
});

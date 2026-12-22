import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const apiTarget = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/health": apiTarget,
      "/models": apiTarget,
      "/inspect": apiTarget,
      "/feedback": apiTarget,
      "/calibrate": apiTarget,
      "/recalibrate": apiTarget,
      "/stats": apiTarget,
      "/logs": apiTarget,
      "/export": apiTarget,
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});

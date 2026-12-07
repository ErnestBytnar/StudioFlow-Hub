import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // motion.html: render page of the graphics engine, loaded by plugin sf.motion (headless Edge).
  build: { rollupOptions: { input: { main: "index.html", motion: "motion.html" } } },
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8765", ws: true } },
  },
  test: { environment: "node" },
});

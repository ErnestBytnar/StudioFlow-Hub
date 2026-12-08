import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { createServer, defineConfig, type Plugin } from "vite";

/** dist/motion-catalog.json: the template catalog for the core and the assistant's AI prompt. */
function motionCatalog(): Plugin {
  return {
    name: "sf-motion-catalog",
    apply: "build",
    async closeBundle() {
      const server = await createServer({
        configFile: false,
        logLevel: "error",
        server: { middlewareMode: true, hmr: false, ws: false },
        appType: "custom",
      });
      try {
        const mod = await server.ssrLoadModule("/src/motion/catalog.ts");
        const out = resolve(import.meta.dirname, "dist", "motion-catalog.json");
        writeFileSync(out, `${JSON.stringify(mod.buildCatalog(), null, 1)}\n`, "utf-8");
      } finally {
        await server.close();
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), motionCatalog()],
  // motion.html: render page of the graphics engine, loaded by plugin sf.motion (headless Edge).
  build: { rollupOptions: { input: { main: "index.html", motion: "motion.html" } } },
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8765", ws: true } },
  },
  test: { environment: "node" },
});

import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/** Vite only bundles a worker it sees as `new Worker(new URL(...))`; alphaTab hides that behind its own names. */
function alphaTabWorker(): Plugin {
  const hidden =
    'new alphaTab.Environment.alphaTabWorker(new alphaTab.Environment.alphaTabUrl("./alphaTab.worker.mjs", import.meta.url)';
  return {
    name: "alphatab-worker",
    enforce: "pre",
    transform(code, id) {
      if (!/alphatab[\\/]dist[\\/]alphaTab\.mjs/.test(id)) return;
      if (!code.includes(hidden))
        this.error("alphaTab changed how it starts its worker; the Player would stay silent");
      return code.replace(hidden, 'new Worker(new URL("./alphaTab.worker.mjs", import.meta.url)');
    },
  };
}

export default defineConfig({
  plugins: [react(), alphaTabWorker()],
  worker: { format: "es" },
  optimizeDeps: { exclude: ["@coderline/alphatab"] },
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
  },
  server: {
    allowedHosts: ["goliath"],
    port: 11011,
    strictPort: true,
    host: "127.0.0.1",
    proxy: {
      "/api": { target: "http://127.0.0.1:11010", changeOrigin: true },
      "/health": { target: "http://127.0.0.1:11010", changeOrigin: true },
      "/ws": { target: "ws://127.0.0.1:11010", ws: true, changeOrigin: true },
    },
  },
});

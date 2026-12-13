import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

function vtuRootHtmlPlugin() {
  const outDir = path.resolve(__dirname, "dist-vtu");
  return {
    name: "vtu-root-html-rewrite",
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        if (req.url === "/" || req.url === "/index.html") {
          req.url = "/vtu.html";
        }
        next();
      });
    },
    closeBundle() {
      const builtHtml = path.join(outDir, "vtu.html");
      const indexHtml = path.join(outDir, "index.html");
      if (fs.existsSync(builtHtml)) {
        fs.copyFileSync(builtHtml, indexHtml);
      }
    },
  };
}

export default defineConfig({
  base: process.env.VITE_VTU_BASE || "/",
  plugins: [react(), vtuRootHtmlPlugin()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      "/health": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist-vtu",
    chunkSizeWarningLimit: 5000,
    rollupOptions: {
      input: path.resolve(__dirname, "vtu.html"),
    },
  },
});

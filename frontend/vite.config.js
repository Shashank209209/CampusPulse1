import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

function backendProxy() {
  return {
    target: "http://127.0.0.1:8000",
    changeOrigin: true,
    configure(proxy) {
      proxy.on("error", (_error, _request, response) => {
        if (response.destroyed || response.writableEnded) return;
        if (!response.headersSent) {
          response.writeHead(502, { "Content-Type": "application/json" });
        }
        response.end(JSON.stringify({
          error: {
            code: "backend_unavailable",
            message: "CampusPulse backend is unavailable.",
          },
        }));
      });
    },
  };
}

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": backendProxy(),
      "/health": backendProxy(),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/plotly.js-dist-min/") || id.includes("node_modules/react-plotly.js/")) {
            return "charts-vendor";
          }
          if (id.includes("node_modules/three/")) {
            return "three-vendor";
          }
        },
      },
    },
  },
});

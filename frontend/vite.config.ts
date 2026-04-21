import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    strictPort: false,
    proxy: {
      "/api/profile": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/profile/, ""),
      },
      "/api/job": {
        target: "http://127.0.0.1:8002",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/job/, ""),
      },
      "/api/application": {
        target: "http://127.0.0.1:8003",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/application/, ""),
      },
      "/api/message": {
        target: "http://127.0.0.1:8004",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api\/message/, ""),
      },
      "/api/ai": {
        target: "http://127.0.0.1:8005",
        changeOrigin: true,
        ws: true,
        rewrite: (path) => path.replace(/^\/api\/ai/, ""),
      },
    },
  },
});

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The demo is a folder of static files that must work under any path.
const demo = process.env.VITE_DEMO === "1";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: demo ? "./" : "/",
  publicDir: demo ? "demo" : false,
  build: { chunkSizeWarningLimit: 900 },
  server: { port: 5173, strictPort: true, proxy: { "/api": "http://127.0.0.1:8010" } },
});

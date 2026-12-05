import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Phones on the lab network reach the dev server directly; it proxies the API so
// desktop and phone use the same origin and the same database.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": process.env.API_PROXY_TARGET ?? "http://localhost:8000",
    },
  },
  preview: {
    proxy: {
      "/api": process.env.API_PROXY_TARGET ?? "http://localhost:8000",
    },
  },
});

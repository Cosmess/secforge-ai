import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Em desenvolvimento, o Vite encaminha /v1 para a API local (ADR-0002).
// Em produção, a API serve o build (web/dist) na mesma origem, sob a mesma CSP.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    proxy: { "/v1": { target: "http://127.0.0.1:3000", changeOrigin: false } },
  },
  build: { sourcemap: false, assetsInlineLimit: 0 },
  test: { environment: "jsdom", globals: true, setupFiles: ["src/test/setup.ts"] },
});

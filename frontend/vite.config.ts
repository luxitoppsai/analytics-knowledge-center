import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// El build queda en app/static, que FastAPI sirve. En desarrollo, /api va al uvicorn local.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../app/static", emptyOutDir: true },
  server: { proxy: { "/api": "http://localhost:8000" } },
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// npm run dev: giao diện ở 5176, API chuyển sang dịch vụ support chạy local (uvicorn ... --port 12120).
export default defineConfig({
    plugins: [react()],
    server: { port: 5176, proxy: { "/api": { target: "http://127.0.0.1:12120", changeOrigin: true } } },
});

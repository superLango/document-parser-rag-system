import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5174,
    proxy: {
      "/v1": "http://127.0.0.1:18100",
      "/api": "http://127.0.0.1:18100",
      "/internal": "http://127.0.0.1:18101"
    }
  }
});

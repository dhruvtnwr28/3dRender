import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// VITE_BASE lets you deploy under a sub-path, e.g. VITE_BASE=/splatscape/ for GitHub Pages.
export default defineConfig({
  base: process.env.VITE_BASE ?? "/",
  plugins: [react()],
  server: { host: true },
  preview: { host: true },
  build: {
    target: "es2022",
    chunkSizeWarningLimit: 2500, // Spark bundles its WASM decoder inline
  },
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath } from "node:url";

// The React homepage builds into the same `dist/` as the Python-generated
// pages (gallery, docs, studies...). `emptyOutDir: false` + a dedicated
// `react-assets` folder keep the Python output intact; only `index.html`
// is overwritten by the Vite build. Tailwind v4 powers Space UI components
// (`@/` = src/); captured sections keep their own scoped CSS.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  base: "./",
  build: {
    outDir: "dist",
    emptyOutDir: false,
    assetsDir: "react-assets",
  },
});

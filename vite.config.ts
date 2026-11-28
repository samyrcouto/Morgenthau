import { defineConfig } from "vitest/config";

export default defineConfig({
  base: "./", // caminhos relativos: funciona no GitHub Pages, no preview e em qualquer subpasta
  build: { target: "es2022", chunkSizeWarningLimit: 2000, assetsInlineLimit: 0 },
  test: { environment: "node" },
});

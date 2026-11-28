import { defineConfig, type UserConfig } from "vite";
import { viteStaticCopy } from "vite-plugin-static-copy";
import { readFileSync } from "node:fs";

// CesiumJS precisa servir Workers, Assets, Widgets e ThirdParty como arquivos estáticos.
// Modo "cdn" (npm run build:cdn): esses arquivos vêm do jsDelivr em vez de dist/ (build menor).
const cesium = "node_modules/cesium/Build/Cesium";
const version = JSON.parse(readFileSync("node_modules/cesium/package.json", "utf8")).version as string;

export default defineConfig(({ mode }) => ({
  base: "./", // caminhos relativos: funciona no GitHub Pages e em qualquer subpasta
  plugins: [
    mode === "cdn"
      ? {
          name: "cesium-cdn",
          transformIndexHtml: (html: string) =>
            html.replace("<script>", `<script>window.CESIUM_BASE_URL = "https://cdn.jsdelivr.net/npm/cesium@${version}/Build/Cesium/";</script>\n  <script>`),
        }
      : viteStaticCopy({
          targets: ["Workers", "Assets", "Widgets", "ThirdParty"].map((d) => ({ src: `${cesium}/${d}`, dest: "cesium" })),
        }),
  ],
  build: { chunkSizeWarningLimit: 6000, target: "es2022" },
  test: { environment: "node" },
}) as UserConfig);

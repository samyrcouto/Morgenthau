import { defineConfig, type UserConfig } from "vite";
import { viteStaticCopy } from "vite-plugin-static-copy";

// CesiumJS precisa servir Workers e Assets como arquivos estáticos.
// Modo "offline" (npm run build:preview): build autocontido, sem nenhum acesso à internet
// (só o subconjunto do Cesium que o globo usa e as imagens Natural Earth II que vêm com ele).
// É o build do preview publicado em páginas que bloqueiam sites externos.
const cesium = "node_modules/cesium/Build/Cesium";
const FULL = ["Workers", "Assets", "Widgets", "ThirdParty"];
const OFFLINE = [
  "Workers",
  "Assets/IAU2006_XYS",
  "Assets/Images",
  "Assets/approximateTerrainHeights.json",
  "Assets/Textures/NaturalEarthII",
  "Assets/Textures/SkyBox",
  "Assets/Textures/moonSmall.jpg",
];

export default defineConfig(({ mode }) => ({
  base: "./", // caminhos relativos: funciona no GitHub Pages e em qualquer subpasta
  plugins: [
    viteStaticCopy({
      targets: (mode === "offline" ? OFFLINE : FULL).map((p) => ({
        src: `${cesium}/${p}`,
        dest: `cesium/${p.includes("/") ? p.slice(0, p.lastIndexOf("/")) : ""}`.replace(/\/$/, ""),
      })),
    }),
  ],
  build: { chunkSizeWarningLimit: 6000, target: "es2022" },
  test: { environment: "node" },
}) as UserConfig);

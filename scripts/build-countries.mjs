// Gera public/data/countries.topo.json a partir do Natural Earth 1:10m (admin 0).
// Uso: npm run data:countries
// Sem simplificação geométrica: só quantização TopoJSON (1e7 ≈ 4 m no equador),
// que preserva a fronteira original do Natural Earth.
import { execFileSync } from "node:child_process";
import { mkdirSync, existsSync, writeFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const cache = join(root, ".cache");
const src = join(cache, "ne_10m_admin_0_countries.geojson");
const out = join(root, "public", "data", "countries.topo.json");
const URL =
  "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_admin_0_countries.geojson";

mkdirSync(cache, { recursive: true });
mkdirSync(dirname(out), { recursive: true });

if (!existsSync(src)) {
  console.log("Baixando", URL);
  const res = await fetch(URL);
  if (!res.ok) throw new Error(`Falha ao baixar (${res.status})`);
  writeFileSync(src, Buffer.from(await res.arrayBuffer()));
}

const fields = "MAPCOLOR7,NAME,NAME_PT,NAME_LONG,ADMIN,SOVEREIGNT,ISO_A2_EH,ISO_A3_EH,ADM0_A3,CONTINENT,REGION_UN,SUBREGION,TYPE";
execFileSync(
  process.execPath,
  [
    join(root, "node_modules", "mapshaper", "bin", "mapshaper"),
    "-i", src, "name=countries",
    "-filter-fields", fields,
    "-o", out, "format=topojson", "quantization=10000000",
  ],
  { stdio: "inherit" },
);
console.log(`OK: ${out} (${(statSync(out).size / 1e6).toFixed(1)} MB)`);

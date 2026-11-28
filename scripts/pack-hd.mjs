// Junta os ladrilhos de alta resolução em blocos de N×N ladrilhos (menos arquivos).
// Uso: node scripts/pack-hd.mjs <pasta do build> [N=2]
import { readdirSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { join } from "node:path";

const dir = join(process.argv[2] ?? "dist-preview", "data", "hd");
const N = Number(process.argv[3] ?? 2);
const packs = new Map();
for (const f of readdirSync(dir)) {
  const m = /^c_(\d+)_(\d+)\.json$/.exec(f);
  if (!m) continue;
  const k = `p_${Math.floor(+m[1] / N)}_${Math.floor(+m[2] / N)}.json`;
  if (!packs.has(k)) packs.set(k, {});
  packs.get(k)[f] = JSON.parse(readFileSync(join(dir, f), "utf8"));
  rmSync(join(dir, f));
}
for (const [k, v] of packs) writeFileSync(join(dir, k), JSON.stringify(v));
console.log(`${packs.size} blocos de ${N}×${N} ladrilhos em ${dir}`);

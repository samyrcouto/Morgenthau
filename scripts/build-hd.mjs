// Gera as fronteiras de alta resolução (geoBoundaries CGAZ ADM0) em ladrilhos de 10°.
// Uso: npm run data:hd
//
// Formato de saída (public/data/hd/):
//   index.json  -> { v, cell, q, groups: [[id, nome, tipo]], cells: { "col_row": nPedaços } }
//   c_COL_ROW.json -> { p: [[esq, dir, x0, y0, dx1, dy1, ...], ...] }
// Cada pedaço é um trecho de arco da topologia (≤ 256 vértices) com o grupo (país ou área
// disputada) de cada lado: "esq"/"dir" em relação ao sentido do arco; -1 = mar/nenhum.
// Coordenadas em inteiros de 1e-6° (≈ 0,11 m), codificadas em deltas.
// Com o dono de cada lado, um raio para leste resolve "em que país estou" usando só o
// ladrilho local — sem baixar o polígono inteiro de países gigantes como Canadá ou Rússia.
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const cache = join(root, ".cache");
const raw = join(cache, "cgaz_adm0.geojson");
const simp = join(cache, "cgaz_simplified.json");
const outDir = join(root, "public", "data", "hd");
const URL = "https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/CGAZ/geoBoundariesCGAZ_ADM0.geojson";
const TOLERANCE_M = Number(process.env.HD_TOLERANCE_M ?? 15); // simplificação (metros)
const CELL = 10, Q = 1e6, PIECE = 256;

mkdirSync(cache, { recursive: true });
if (!existsSync(raw)) {
  console.log("Baixando CGAZ ADM0 (~400 MB)…");
  const r = await fetch(URL);
  if (!r.ok) throw new Error(`Falha ao baixar (${r.status})`);
  writeFileSync(raw, Buffer.from(await r.arrayBuffer()));
}

console.log(`Simplificando (tolerância ${TOLERANCE_M} m, topologia preservada)…`);
execFileSync(process.execPath, [
  "--max-old-space-size=12000", join(root, "node_modules", "mapshaper", "bin", "mapshaper"),
  "-i", raw, "-simplify", `interval=${TOLERANCE_M}`, "keep-shapes",
  "-o", simp, "format=topojson", "no-quantization",
], { stdio: "inherit" });

const topo = JSON.parse(readFileSync(simp, "utf8"));
const obj = Object.values(topo.objects)[0];
const groups = obj.geometries.map((g) => [g.properties.shapeGroup, g.properties.shapeName, g.properties.shapeType]);

// dono de cada lado de cada arco. Convenção do mapshaper: anel externo no sentido horário,
// buraco anti-horário -> o interior fica sempre à DIREITA do sentido em que o anel percorre o arco.
const left = new Int32Array(topo.arcs.length).fill(-1), right = new Int32Array(topo.arcs.length).fill(-1);
let conflicts = 0;
obj.geometries.forEach((g, gi) => {
  const polys = g.type === "Polygon" ? [g.arcs] : g.type === "MultiPolygon" ? g.arcs : [];
  for (const poly of polys) for (const ring of poly) for (const a of ring) {
    const fwd = a >= 0, i = fwd ? a : ~a, side = fwd ? right : left;
    if (side[i] !== -1 && side[i] !== gi) conflicts++;
    side[i] = gi;
  }
});

// verificação da convenção de orientação: o maior anel do Brasil deve ser horário (área com sinal < 0)
{
  const gi = groups.findIndex((g) => g[0] === "BRA");
  const g = obj.geometries[gi];
  const polys = g.type === "Polygon" ? [g.arcs] : g.arcs;
  let best = 0;
  for (const poly of polys) {
    const pts = [];
    for (const a of poly[0]) { const arc = topo.arcs[a >= 0 ? a : ~a]; const seq = a >= 0 ? arc : [...arc].reverse(); pts.push(...seq); }
    let s = 0;
    for (let k = 0; k < pts.length - 1; k++) s += pts[k][0] * pts[k + 1][1] - pts[k + 1][0] * pts[k][1];
    if (Math.abs(s) > Math.abs(best)) best = s;
  }
  if (best >= 0) throw new Error("Orientação inesperada dos anéis (esperado horário para anel externo).");
}
console.log(`Arcos: ${topo.arcs.length} · conflitos de lado: ${conflicts}`);

// fatia arcos em pedaços, distribui nos ladrilhos que cada pedaço toca
const cells = new Map();
let vertices = 0;
topo.arcs.forEach((arc, i) => {
  for (let s = 0; s < arc.length - 1; s += PIECE - 1) {
    const pts = arc.slice(s, Math.min(arc.length, s + PIECE));
    let w = 999, so = 999, e = -999, n = -999;
    for (const [x, y] of pts) { if (x < w) w = x; if (x > e) e = x; if (y < so) so = y; if (y > n) n = y; }
    const enc = [left[i], right[i]];
    let px = 0, py = 0;
    pts.forEach(([x, y], k) => {
      const qx = Math.round(x * Q), qy = Math.round(y * Q);
      if (k === 0) enc.push(qx, qy); else enc.push(qx - px, qy - py);
      px = qx; py = qy;
    });
    vertices += pts.length;
    const c0 = Math.floor((w + 180) / CELL), c1 = Math.min(360 / CELL - 1, Math.floor((e + 180) / CELL));
    const r0 = Math.floor((so + 90) / CELL), r1 = Math.min(180 / CELL - 1, Math.floor((n + 90) / CELL));
    for (let c = Math.max(0, c0); c <= c1; c++) for (let r = Math.max(0, r0); r <= r1; r++) {
      const k = `${c}_${r}`;
      if (!cells.has(k)) cells.set(k, []);
      cells.get(k).push(enc);
    }
  }
});

rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
let bytes = 0;
const index = { v: 1, source: "geoBoundaries CGAZ ADM0 (CC BY 4.0)", toleranceM: TOLERANCE_M, cell: CELL, q: Q, groups, cells: {} };
for (const [k, pieces] of cells) {
  const f = join(outDir, `c_${k}.json`);
  writeFileSync(f, JSON.stringify({ p: pieces }));
  bytes += statSync(f).size;
  index.cells[k] = pieces.length;
}
writeFileSync(join(outDir, "index.json"), JSON.stringify(index));
console.log(`OK: ${cells.size} ladrilhos, ${vertices.toLocaleString("pt-BR")} vértices, ${(bytes / 1e6).toFixed(1)} MB em ${outDir}`);

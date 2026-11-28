import { describe, it, expect, beforeAll } from "vitest";
import { readFile } from "node:fs/promises";
import { HDBorders } from "../src/geo/hd";

let hd: HDBorders;
beforeAll(async () => {
  hd = await HDBorders.open(async (f) => JSON.parse(await readFile(new URL(`../public/data/hd/${f}`, import.meta.url), "utf8")));
});
const id = async (lat: number, lon: number) => {
  const g = await hd.locate(lon, lat);
  return g < 0 ? null : hd.groups[g].id;
};

// Pontos a poucas centenas de metros da fronteira (a versão 1:10m erra vários destes).
const CASES: [string, number, number, string | null][] = [
  ["Foz do Iguaçu (centro)", -25.5469, -54.5882, "BRA"],
  ["Ciudad del Este (centro)", -25.5097, -54.6111, "PRY"],
  ["Puerto Iguazú", -25.5991, -54.5736, "ARG"],
  ["Ponte da Amizade, lado BR", -25.5093, -54.5980, "BRA"],
  ["Santana do Livramento", -30.8908, -55.5328, "BRA"],
  ["Rivera", -30.9053, -55.5508, "URY"],
  ["Estrasburgo", 48.5734, 7.7521, "FRA"],
  ["Kehl", 48.5762, 7.8155, "DEU"],
  ["Basileia", 47.5596, 7.5886, "CHE"],
  ["Saint-Louis (FR, colada em Basileia)", 47.5900, 7.5600, "FRA"],
  ["Vaticano (Praça de São Pedro)", 41.9022, 12.4568, "VAT"],
  ["Roma (Castel Sant'Angelo)", 41.9031, 12.4663, "ITA"],
  ["Mônaco", 43.7384, 7.4246, "MCO"],
  ["El Paso", 31.7619, -106.485, "USA"],
  ["Ciudad Juárez", 31.6904, -106.4245, "MEX"],
  ["Oceano Atlântico", 0, -30, null],
  ["Tóquio", 35.6762, 139.6503, "JPN"],
  ["Labasa, Fiji (oeste de 180°)", -16.4316, 179.3640, "FJI"],
  ["Lakeba, Fiji (leste de 180°)", -18.2108, -178.8051, "FJI"],
  ["Rússia (Chukotka, além de 180°)", 66.0, -175.0, "RUS"],
];

describe("fronteiras de alta resolução (CGAZ)", () => {
  it("índice carregado", () => expect(hd.groups.length).toBeGreaterThan(200));
  for (const [nome, lat, lon, iso] of CASES) it(`${nome} → ${iso ?? "mar"}`, async () => expect(await id(lat, lon)).toBe(iso));
  it("Cisjordânia é área disputada", async () => {
    const g = await hd.locate(35.25, 32.0);
    expect(hd.groups[g].type).toBe("DISP");
  });
});

describe("ligação CGAZ ↔ Natural Earth", async () => {
  const { buildCountryDB } = await import("../src/geo/countries");
  const { linkGroups } = await import("../src/geo/link");
  it("todos os países do CGAZ têm par no NE", async () => {
    const db = buildCountryDB(JSON.parse(await readFile(new URL("../public/data/countries.topo.json", import.meta.url), "utf8")));
    const link = linkGroups(db, hd);
    const orphans = hd.groups.filter((g, i) => g.type !== "DISP" && !link.country[i]).map((g) => g.id);
    expect(orphans).toEqual([]);
    // Porto Rico: CGAZ junta aos EUA, NE separa
    const pr = link.resolve(await hd.locate(-66.5, 18.2), -66.5, 18.2);
    expect(pr.country?.id).toBe("PRI");
    const ks = link.resolve(await hd.locate(21.1655, 42.6629), 21.1655, 42.6629);
    expect(ks.country?.id).toBe("KOS");
  });
});

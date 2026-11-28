import { describe, it, expect, beforeAll } from "vitest";
import { readFileSync } from "node:fs";
import type { Topology } from "topojson-specification";
import { buildCountryDB, inPoly, ringArea, type CountryDB } from "../src/geo/countries";

let db: CountryDB;
beforeAll(() => {
  const topo = JSON.parse(readFileSync(new URL("../public/data/countries.topo.json", import.meta.url), "utf8")) as Topology;
  db = buildCountryDB(topo);
});

describe("ponto-no-polígono básico", () => {
  const sq = [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]];
  it("dentro, fora e no buraco", () => {
    expect(inPoly(sq, 2, 2)).toBe(true);
    expect(inPoly(sq, 5, 5)).toBe(false);
    expect(inPoly(sq, 12, 5)).toBe(false);
  });
  it("área de 1°x1° no equador ≈ 12.364 km²", () => {
    const a = Math.abs(ringArea([[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]])) / 1e6;
    expect(a).toBeGreaterThan(12300);
    expect(a).toBeLessThan(12400);
  });
});

// Pares de cidades vizinhas separadas por fronteiras (poucos km) — testa a exatidão das divisas.
const CASES: [string, number, number, string][] = [
  ["Foz do Iguaçu", -25.5163, -54.5854, "BRA"],
  ["Ciudad del Este", -25.5097, -54.6111, "PRY"],
  ["Posadas", -27.3671, -55.8961, "ARG"],
  ["Encarnación", -27.3306, -55.8664, "PRY"],
  ["Santana do Livramento", -30.8908, -55.5328, "BRA"],
  ["Rivera", -30.9053, -55.5508, "URY"],
  ["El Paso", 31.7619, -106.485, "USA"],
  ["Ciudad Juárez", 31.6904, -106.4245, "MEX"],
  ["Estrasburgo", 48.5734, 7.7521, "FRA"],
  ["Kehl", 48.5762, 7.8155, "DEU"],
  ["Basileia", 47.5596, 7.5886, "CHE"],
  ["Genebra", 46.2044, 6.1432, "CHE"],
  ["Brasília", -15.7939, -47.8828, "BRA"],
  ["Lisboa", 38.7223, -9.1393, "PRT"],
  ["Tóquio", 35.6762, 139.6503, "JPN"],
  ["Vaticano", 41.9029, 12.4534, "VAT"],
  ["Roma", 41.8933, 12.4829, "ITA"],
];

describe("exatidão das fronteiras (Natural Earth 1:10m)", () => {
  it("carrega todos os países", () => {
    expect(db.countries.length).toBeGreaterThan(250);
    expect(db.borders.length).toBeGreaterThan(100);
  });
  for (const [nome, lat, lon, iso] of CASES)
    it(`${nome} → ${iso}`, () => expect(db.find(lon, lat)?.id).toBe(iso));
  it("oceano não pertence a nenhum país", () => expect(db.find(-30, 0)).toBeNull());
  it("busca em português, sem acento", () => {
    expect(db.search("japao")[0]?.id).toBe("JPN");
    expect(db.search("Alemanha")[0]?.id).toBe("DEU");
    expect(db.search("bra")[0]?.id).toBe("BRA");
  });
  it("área calculada do Brasil ≈ 8,5 milhões km²", () => {
    const a = db.byId.get("BRA")!.areaKm2;
    expect(a).toBeGreaterThan(8.3e6);
    expect(a).toBeLessThan(8.7e6);
  });
});

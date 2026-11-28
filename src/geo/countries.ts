// Países: carregamento do TopoJSON, índice espacial e teste ponto-no-polígono.
// Módulo puro (sem Cesium) para poder ser testado em Node.
import { feature, mesh } from "topojson-client";
import type { Topology, GeometryCollection } from "topojson-specification";
import type { Feature, MultiPolygon, Polygon, MultiLineString } from "geojson";
import polylabel from "polylabel";

export type Ring = number[][]; // [[lon, lat], ...]
export type Poly = Ring[]; // anel externo + buracos
export type BBox = [west: number, south: number, east: number, north: number];

export interface CountryProps {
  NAME: string;
  NAME_PT?: string;
  NAME_LONG?: string;
  ADMIN?: string;
  SOVEREIGNT?: string;
  ISO_A2_EH?: string;
  ISO_A3_EH?: string;
  ADM0_A3: string;
  CONTINENT?: string;
  SUBREGION?: string;
  TYPE?: string;
  MAPCOLOR7?: number;
}

export interface Country {
  /** Código estável (ADM0_A3 do Natural Earth). */
  id: string;
  /** ISO 3166-1 alfa-3 quando existe (usado no Banco Mundial). */
  iso3: string | null;
  iso2: string | null;
  name: string;
  props: CountryProps;
  polygons: Poly[];
  polyBoxes: BBox[];
  bbox: BBox;
  /** Caixa do maior polígono (enquadramento da câmera). */
  mainBox: BBox;
  /** Ponto interno para o rótulo (polo de inacessibilidade do maior polígono). */
  label: [number, number];
  /** Área geodésica aproximada em km² (esfera autálica WGS84). */
  areaKm2: number;
  colorIndex: number;
}

export interface CountryDB {
  countries: Country[];
  byId: Map<string, Country>;
  /** Fronteiras terrestres (arcos compartilhados entre dois países). */
  borders: Ring[];
  /** Linhas de costa (arcos de um só país). */
  coasts: Ring[];
  find(lon: number, lat: number): Country | null;
  search(q: string): Country[];
}

const R_AUTHALIC = 6371007.1809; // m — raio da esfera de mesma área do elipsoide WGS84
const RAD = Math.PI / 180;

export function ringBox(r: Ring): BBox {
  let w = 180, s = 90, e = -180, n = -90;
  for (const [x, y] of r) {
    if (x < w) w = x;
    if (x > e) e = x;
    if (y < s) s = y;
    if (y > n) n = y;
  }
  return [w, s, e, n];
}

export function inBox(b: BBox, x: number, y: number): boolean {
  return x >= b[0] && x <= b[2] && y >= b[1] && y <= b[3];
}

/** Ray casting (par-ímpar) em coordenadas lon/lat. */
export function inRing(r: Ring, x: number, y: number): boolean {
  let c = false;
  for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
    const [xi, yi] = r[i], [xj, yj] = r[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}

export function inPoly(p: Poly, x: number, y: number): boolean {
  if (!inRing(p[0], x, y)) return false;
  for (let k = 1; k < p.length; k++) if (inRing(p[k], x, y)) return false;
  return true;
}

/** Área esférica de um anel (m²), sinal depende do sentido. */
export function ringArea(r: Ring): number {
  let a = 0;
  for (let i = 0; i < r.length - 1; i++) {
    const [x1, y1] = r[i], [x2, y2] = r[i + 1];
    a += (x2 - x1) * RAD * (2 + Math.sin(y1 * RAD) + Math.sin(y2 * RAD));
  }
  return (a * R_AUTHALIC * R_AUTHALIC) / 2;
}

export function polyArea(p: Poly): number {
  let a = Math.abs(ringArea(p[0]));
  for (let k = 1; k < p.length; k++) a -= Math.abs(ringArea(p[k]));
  return a;
}

function polysOf(f: Feature<Polygon | MultiPolygon>): Poly[] {
  const g = f.geometry;
  if (!g) return [];
  return g.type === "Polygon" ? [g.coordinates] : g.coordinates;
}

const valid = (v?: string) => (v && v !== "-99" ? v : null);
const norm = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

export function buildCountryDB(topo: Topology): CountryDB {
  const obj = topo.objects.countries as GeometryCollection<CountryProps>;
  const fc = feature(topo, obj) as unknown as { features: Feature<Polygon | MultiPolygon, CountryProps>[] };

  const countries: Country[] = fc.features.map((f) => {
    const props = f.properties;
    const polygons = polysOf(f);
    const polyBoxes = polygons.map((p) => ringBox(p[0]));
    const bbox: BBox = [180, 90, -180, -90];
    for (const b of polyBoxes) {
      bbox[0] = Math.min(bbox[0], b[0]);
      bbox[1] = Math.min(bbox[1], b[1]);
      bbox[2] = Math.max(bbox[2], b[2]);
      bbox[3] = Math.max(bbox[3], b[3]);
    }
    let areaKm2 = 0, best = 0, bestA = -1;
    polygons.forEach((p, i) => {
      const a = polyArea(p);
      areaKm2 += a / 1e6;
      if (a > bestA) { bestA = a; best = i; }
    });
    const main = polygons[best];
    const pl = main ? polylabel(main, 0.01) : [0, 0];
    return {
      id: props.ADM0_A3,
      iso3: valid(props.ISO_A3_EH) ?? null,
      iso2: valid(props.ISO_A2_EH) ?? null,
      name: props.NAME_PT || props.NAME || props.ADMIN || props.ADM0_A3,
      props,
      polygons,
      polyBoxes,
      bbox,
      mainBox: polyBoxes[best] ?? bbox,
      label: [pl[0], pl[1]],
      areaKm2,
      colorIndex: props.MAPCOLOR7 ?? 1,
    };
  });

  // índice em grade de 5° x 5° para o teste ponto-no-polígono
  const CELL = 5, COLS = 360 / CELL, grid = new Map<number, Country[]>();
  for (const c of countries) {
    for (const b of c.polyBoxes) {
      for (let gx = Math.floor((b[0] + 180) / CELL); gx <= Math.min(COLS - 1, Math.floor((b[2] + 180) / CELL)); gx++)
        for (let gy = Math.floor((b[1] + 90) / CELL); gy <= Math.min(180 / CELL - 1, Math.floor((b[3] + 90) / CELL)); gy++) {
          const k = gy * COLS + gx, l = grid.get(k);
          if (!l) grid.set(k, [c]);
          else if (l[l.length - 1] !== c) l.push(c);
        }
    }
  }

  const borders = (mesh(topo, obj, (a, b) => a !== b) as MultiLineString).coordinates;
  const coasts = (mesh(topo, obj, (a, b) => a === b) as MultiLineString).coordinates;
  const byId = new Map(countries.map((c) => [c.id, c]));
  const names = countries.map((c) => ({ c, keys: [c.name, c.props.NAME, c.props.NAME_LONG, c.props.ADMIN, c.iso3, c.id].filter(Boolean).map((s) => norm(String(s))) }));

  return {
    countries,
    byId,
    borders,
    coasts,
    find(lon, lat) {
      const gx = Math.min(COLS - 1, Math.floor((lon + 180) / CELL)), gy = Math.min(180 / CELL - 1, Math.floor((lat + 90) / CELL));
      for (const c of grid.get(gy * COLS + gx) ?? [])
        for (let i = 0; i < c.polygons.length; i++)
          if (inBox(c.polyBoxes[i], lon, lat) && inPoly(c.polygons[i], lon, lat)) return c;
      return null;
    },
    search(q) {
      const n = norm(q);
      if (!n) return [];
      const exact = names.filter((x) => x.keys.includes(n)).map((x) => x.c);
      const pre = names.filter((x) => !exact.includes(x.c) && x.keys.some((k) => k.startsWith(n))).map((x) => x.c);
      const sub = names.filter((x) => !exact.includes(x.c) && !pre.includes(x.c) && x.keys.some((k) => k.includes(n))).map((x) => x.c);
      return [...exact, ...pre, ...sub];
    },
  };
}

// Camada vetorial rasterizada sob demanda: fronteiras, mapa político, país selecionado e grade.
// Cada ladrilho é desenhado a partir dos vetores originais com coordenadas relativas ao ladrilho
// (precisão dupla em JS), então a linha continua nítida e exata em qualquer zoom, acompanha o
// relevo e nunca "briga" em profundidade com o globo.
//  - Zoom distante: Natural Earth 1:10m (leve, carregado de uma vez).
//  - Zoom próximo (ladrilho ≤ HD_SPAN graus): geoBoundaries CGAZ em alta resolução, com
//    preenchimento exato por varredura de linhas (cada linha de pixels sabe o país de cada trecho).
import * as Cesium from "cesium";
import type { BBox, Country, CountryDB, Ring } from "../geo/countries";
import type { HDBorders, HDPiece } from "../geo/hd";

export interface OverlayOptions {
  borders: boolean;
  coasts: boolean;
  political: boolean;
  graticule: boolean;
  selected: Country | null;
}

/** Ligação entre os grupos CGAZ e os países do Natural Earth. */
export interface GroupLink {
  hd: HDBorders;
  /** grupo CGAZ -> país NE (ou null p/ área disputada sem par). */
  country: (Country | null)[];
  /** país NE -> grupo CGAZ (−1 se o NE detalha um território que o CGAZ junta ao país soberano). */
  groupOf(c: Country): number;
}

// paleta para MAPCOLOR7 do Natural Earth (vizinhos nunca têm a mesma cor)
const POLITICAL = ["#000000", "#e0b15b", "#7fb069", "#d1785c", "#6f9fd8", "#b48ad1", "#d6c45c", "#5fb8b0"];
const DISPUTED = "rgba(160,160,160,.55)";
const SIZE = 256;
export const HD_SPAN = 2.9; // graus: ladrilhos nível ≥ 6 usam alta resolução

interface Line { r: Ring; b: BBox }
const toLines = (rs: Ring[]): Line[] =>
  rs.map((r) => {
    let w = 180, s = 90, e = -180, n = -90;
    for (const [x, y] of r) { if (x < w) w = x; if (x > e) e = x; if (y < s) s = y; if (y > n) n = y; }
    return { r, b: [w, s, e, n] as BBox };
  });

const hit = (b: BBox, w: number, s: number, e: number, n: number) => b[2] >= w && b[0] <= e && b[3] >= s && b[1] <= n;

export class VectorOverlayProvider {
  readonly tilingScheme = new Cesium.GeographicTilingScheme();
  readonly rectangle = this.tilingScheme.rectangle;
  readonly tileWidth = SIZE;
  readonly tileHeight = SIZE;
  readonly minimumLevel = 0;
  readonly maximumLevel = 22;
  readonly tileDiscardPolicy = undefined;
  readonly errorEvent = new Cesium.Event();
  readonly credit = new Cesium.Credit("Fronteiras: Natural Earth 1:10m e geoBoundaries CGAZ");
  readonly proxy = undefined;
  readonly hasAlphaChannel = true;
  readonly ready = true;
  readonly readyPromise = Promise.resolve(true);

  constructor(private db: CountryDB, private lines: { borders: Line[]; coasts: Line[] }, private o: OverlayOptions, private link: GroupLink | null) {}

  getTileCredits() { return []; }
  pickFeatures() { return undefined; }

  requestImage(x: number, y: number, level: number): Promise<HTMLCanvasElement> {
    const r = this.tilingScheme.tileXYToRectangle(x, y, level);
    const w = Cesium.Math.toDegrees(r.west), e = Cesium.Math.toDegrees(r.east);
    const s = Cesium.Math.toDegrees(r.south), n = Cesium.Math.toDegrees(r.north);
    const cv = document.createElement("canvas");
    cv.width = cv.height = SIZE;
    const ctx = cv.getContext("2d")!;
    const t = { ctx, w, s, e, n, k: SIZE / (e - w) }; // px por grau (ladrilhos geográficos são quadrados)

    let hdDone = false;
    if (this.link && e - w <= HD_SPAN) {
      const { pieces, complete } = this.link.hd.piecesIn(w, s, e, n);
      if (complete) { this.drawHD(t, pieces); hdDone = true; }
    }
    if (!hdDone) this.drawNE(t);
    if (this.o.graticule) this.graticule(t);
    return Promise.resolve(cv);
  }

  // ---------- Natural Earth 1:10m ----------
  private drawNE(t: Tile) {
    const { ctx, w, s, e, n } = t, o = this.o;
    const ring = (rg: Ring, close: boolean) => path(t, rg, close);
    const country = (c: Country) => {
      ctx.beginPath();
      c.polygons.forEach((p, i) => { if (hit(c.polyBoxes[i], w, s, e, n)) p.forEach((rg) => ring(rg, true)); });
    };
    const strokeLines = (ls: Line[], style: string, width: number) => {
      ctx.beginPath();
      for (const l of ls) if (hit(l.b, w, s, e, n)) ring(l.r, false);
      ctx.strokeStyle = style; ctx.lineWidth = width; ctx.lineJoin = "round"; ctx.stroke();
    };
    const inTile = (c: Country) => hit(c.bbox, w, s, e, n);
    if (o.political) for (const c of this.db.countries) if (inTile(c)) { country(c); ctx.fillStyle = POLITICAL[c.colorIndex % 8] + "8c"; ctx.fill("evenodd"); }
    if (o.selected && inTile(o.selected)) { country(o.selected); ctx.fillStyle = "rgba(255,210,74,.28)"; ctx.fill("evenodd"); }
    if (o.coasts) strokeLines(this.lines.coasts, "rgba(255,255,255,.35)", 1);
    if (o.borders) { strokeLines(this.lines.borders, "rgba(0,0,0,.45)", 2.6); strokeLines(this.lines.borders, "rgba(255,255,255,.9)", 1.2); }
    if (o.selected && inTile(o.selected)) { country(o.selected); ctx.strokeStyle = "#ffd24a"; ctx.lineWidth = 2.4; ctx.stroke(); }
  }

  // ---------- alta resolução (CGAZ) ----------
  private drawHD(t: Tile, pieces: HDPiece[]) {
    const { ctx } = t, o = this.o, link = this.link!, groups = link.hd.groups;
    const sel = o.selected ? link.groupOf(o.selected) : -1;
    if (o.selected && sel < 0) { this.drawNE(t); return; } // território que o CGAZ não separa: usa NE
    if (o.political || sel >= 0) this.scanFill(t, pieces, sel);

    const stroke = (pred: (p: HDPiece) => boolean, style: string, width: number, dash: number[] = []) => {
      ctx.beginPath();
      for (const p of pieces) if (pred(p)) pathXY(t, p.xy);
      ctx.setLineDash(dash); ctx.strokeStyle = style; ctx.lineWidth = width; ctx.lineJoin = "round"; ctx.stroke(); ctx.setLineDash([]);
    };
    const land = (p: HDPiece) => p.left >= 0 && p.right >= 0 && p.left !== p.right;
    const disp = (p: HDPiece) => groups[p.left]?.type === "DISP" || groups[p.right]?.type === "DISP";
    if (o.coasts) stroke((p) => p.left < 0 || p.right < 0, "rgba(255,255,255,.4)", 1);
    if (o.borders) {
      stroke((p) => land(p) && !disp(p), "rgba(0,0,0,.45)", 2.8);
      stroke((p) => land(p) && !disp(p), "rgba(255,255,255,.95)", 1.3);
      stroke((p) => land(p) && disp(p), "rgba(0,0,0,.4)", 2.6);
      stroke((p) => land(p) && disp(p), "rgba(255,170,60,.95)", 1.3, [6, 4]);
    }
    if (sel >= 0) stroke((p) => p.left === sel || p.right === sel, "#ffd24a", 2.6);
  }

  /** Preenchimento exato: para cada linha de pixels, cruzamentos ordenados dizem o dono de cada trecho. */
  private scanFill(t: Tile, pieces: HDPiece[], sel: number) {
    const { ctx, w, e, n, k } = t, link = this.link!, groups = link.hd.groups, o = this.o;
    const color = (g: number): string | null => {
      if (g === sel) return o.political ? "rgba(255,210,74,.55)" : "rgba(255,210,74,.28)";
      if (!o.political || g < 0) return null;
      if (groups[g].type === "DISP") return DISPUTED;
      const c = link.country[g];
      return c ? POLITICAL[c.colorIndex % 8] + "8c" : DISPUTED;
    };
    const xs: number[] = [], own: number[] = [];
    for (let row = 0; row < SIZE; row++) {
      const lat = n - (row + 0.5) / k;
      xs.length = own.length = 0;
      for (const p of pieces) {
        if (p.n < lat || p.s > lat || p.e < w || p.w > e) continue;
        const xy = p.xy;
        for (let i = 0; i < xy.length - 2; i += 2) {
          const ay = xy[i + 1], by = xy[i + 3];
          if ((ay > lat) === (by > lat)) continue;
          const x = xy[i] + ((lat - ay) * (xy[i + 2] - xy[i])) / (by - ay);
          if (x < w || x > e) continue;
          xs.push(x);
          // dono a OESTE do cruzamento (subindo: esquerda; descendo: direita) e a LESTE (o outro)
          own.push(by > ay ? p.left : p.right, by > ay ? p.right : p.left);
        }
      }
      let spans: [number, number, number][]; // [x0, x1, grupo]
      if (!xs.length) {
        const g = this.ownerAt((w + e) / 2, lat);
        if (g === undefined) continue;
        spans = [[w, e, g]];
      } else {
        const ord = xs.map((_, i) => i).sort((a, b) => xs[a] - xs[b]);
        spans = [[w, xs[ord[0]], own[2 * ord[0]]]];
        for (let j = 0; j < ord.length; j++) spans.push([xs[ord[j]], j + 1 < ord.length ? xs[ord[j + 1]] : e, own[2 * ord[j] + 1]]);
      }
      for (const [x0, x1, g] of spans) {
        const c = color(g);
        if (!c || x1 <= x0) continue;
        ctx.fillStyle = c;
        ctx.fillRect((x0 - w) * k, row, (x1 - x0) * k, 1);
      }
    }
  }

  /** Dono de uma linha sem cruzamentos: usa o que já está carregado em alta resolução ou o NE. */
  private ownerAt(lon: number, lat: number): number | undefined {
    const link = this.link!;
    const g = link.hd.locateLoaded(lon, lat, false);
    if (g !== undefined) return g;
    const c = this.db.find(lon, lat);
    return c ? link.groupOf(c) : -1;
  }

  private graticule(t: Tile) {
    const { ctx, w, s, e, n, k } = t, span = e - w;
    const step = span > 40 ? 15 : span > 8 ? 5 : span > 2 ? 1 : span > 0.4 ? 0.25 : span > 0.08 ? 0.05 : 0.01;
    const line = (x0: number, y0: number, x1: number, y1: number) => { ctx.moveTo((x0 - w) * k, (n - y0) * k); ctx.lineTo((x1 - w) * k, (n - y1) * k); };
    ctx.beginPath();
    for (let lon = Math.ceil(w / step) * step; lon <= e; lon += step) line(lon, s, lon, n);
    for (let lat = Math.ceil(s / step) * step; lat <= n; lat += step) line(w, lat, e, lat);
    ctx.strokeStyle = "rgba(255,255,255,.28)"; ctx.lineWidth = 1; ctx.stroke();
    // equador, trópicos e círculos polares (obliquidade J2000 ≈ 23,4393°)
    const special: [number, string][] = [[0, "rgba(255,255,255,.75)"], [23.4393, "rgba(255,190,80,.75)"], [-23.4393, "rgba(255,190,80,.75)"], [66.5607, "rgba(120,210,230,.75)"], [-66.5607, "rgba(120,210,230,.75)"]];
    for (const [lat, col] of special) if (lat >= s && lat <= n) { ctx.beginPath(); line(w, lat, e, lat); ctx.strokeStyle = col; ctx.lineWidth = 1.5; ctx.stroke(); }
    if (w <= 0 && e >= 0) { ctx.beginPath(); line(0, s, 0, n); ctx.strokeStyle = "rgba(255,255,255,.6)"; ctx.lineWidth = 1.5; ctx.stroke(); }
  }
}

interface Tile { ctx: CanvasRenderingContext2D; w: number; s: number; e: number; n: number; k: number }
function path(t: Tile, rg: Ring, close: boolean) {
  const { ctx, w, n, k } = t;
  for (let i = 0; i < rg.length; i++) {
    const X = (rg[i][0] - w) * k, Y = (n - rg[i][1]) * k;
    if (i) ctx.lineTo(X, Y); else ctx.moveTo(X, Y);
  }
  if (close) ctx.closePath();
}
function pathXY(t: Tile, xy: Float64Array) {
  const { ctx, w, n, k } = t;
  ctx.moveTo((xy[0] - w) * k, (n - xy[1]) * k);
  for (let i = 2; i < xy.length; i += 2) ctx.lineTo((xy[i] - w) * k, (n - xy[i + 1]) * k);
}

/** Mantém uma ImageryLayer com as opções atuais; recria o provedor quando algo muda. */
export class VectorOverlay {
  private layer: Cesium.ImageryLayer | null = null;
  private link: GroupLink | null = null;
  private lines: { borders: Line[]; coasts: Line[] };
  private pending = 0;
  readonly opts: OverlayOptions = { borders: true, coasts: false, political: false, graticule: false, selected: null };

  constructor(private viewer: Cesium.Viewer, private db: CountryDB) {
    this.lines = { borders: toLines(db.borders), coasts: toLines(db.coasts) };
    this.refresh();
  }

  /** Liga a alta resolução; cada ladrilho novo que chega redesenha a camada. */
  setHD(link: GroupLink) {
    this.link = link;
    link.hd.onLoad = () => { clearTimeout(this.pending); this.pending = window.setTimeout(() => this.refresh(), 250); };
    this.refresh();
  }

  set(patch: Partial<OverlayOptions>) {
    let changed = false;
    for (const k of Object.keys(patch) as (keyof OverlayOptions)[])
      if (this.opts[k] !== patch[k]) { (this.opts as unknown as Record<string, unknown>)[k] = patch[k]; changed = true; }
    if (changed) this.refresh();
  }

  private refresh() {
    const layers = this.viewer.imageryLayers;
    const provider = new VectorOverlayProvider(this.db, this.lines, { ...this.opts }, this.link) as unknown as Cesium.ImageryProvider;
    const next = new Cesium.ImageryLayer(provider, {});
    layers.add(next);
    // remove a camada antiga um pouco depois, para não piscar enquanto a nova carrega
    const old = this.layer;
    this.layer = next;
    if (old) setTimeout(() => layers.remove(old, true), 400);
  }
}

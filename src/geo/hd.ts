// Fronteiras de alta resolução (geoBoundaries CGAZ), carregadas por ladrilho de 10° sob demanda.
// Veja scripts/build-hd.mjs para o formato.
export interface HDGroup { id: string; name: string; type: string } // type: "ADM0" ou "DISP" (disputada)
export interface HDPiece {
  left: number; right: number; // índice do grupo de cada lado (-1 = mar)
  xy: Float64Array; // lon, lat, lon, lat… em graus
  w: number; s: number; e: number; n: number;
}
interface Index { v: number; cell: number; q: number; groups: [string, string, string][]; cells: Record<string, number>; toleranceM: number; source: string }

export type Loader = (path: string) => Promise<unknown>;

export class HDBorders {
  readonly groups: HDGroup[];
  readonly cell: number;
  readonly toleranceM: number;
  private q: number;
  private exists: Set<string>;
  private cache = new Map<string, Promise<HDPiece[]>>();
  private ready = new Map<string, HDPiece[]>();
  /** Chamado quando um ladrilho termina de carregar (para redesenhar). */
  onLoad: (() => void) | null = null;

  private constructor(idx: Index, private load: Loader) {
    this.groups = idx.groups.map(([id, name, type]) => ({ id, name, type }));
    this.cell = idx.cell;
    this.q = idx.q;
    this.toleranceM = idx.toleranceM;
    this.exists = new Set(Object.keys(idx.cells));
  }

  static async open(load: Loader): Promise<HDBorders> {
    return new HDBorders((await load("index.json")) as Index, load);
  }

  private key(col: number, row: number) { return `${col}_${row}`; }
  private colOf(lon: number) { return Math.max(0, Math.min(360 / this.cell - 1, Math.floor((lon + 180) / this.cell))); }
  private rowOf(lat: number) { return Math.max(0, Math.min(180 / this.cell - 1, Math.floor((lat + 90) / this.cell))); }

  private decode(raw: { p: number[][] }): HDPiece[] {
    const q = this.q;
    return raw.p.map((enc) => {
      const n = (enc.length - 2) / 2, xy = new Float64Array(n * 2);
      let x = 0, y = 0, w = 999, s = 999, e = -999, nn = -999;
      for (let k = 0; k < n; k++) {
        x += enc[2 + 2 * k]; y += enc[3 + 2 * k];
        const lon = x / q, lat = y / q;
        xy[2 * k] = lon; xy[2 * k + 1] = lat;
        if (lon < w) w = lon; if (lon > e) e = lon; if (lat < s) s = lat; if (lat > nn) nn = lat;
      }
      return { left: enc[0], right: enc[1], xy, w, s, e, n: nn };
    });
  }

  /** Carrega (uma vez) o ladrilho. Ladrilho inexistente = só oceano. */
  cellAt(col: number, row: number): Promise<HDPiece[]> {
    const k = this.key(col, row);
    if (!this.exists.has(k)) return Promise.resolve([]);
    let p = this.cache.get(k);
    if (!p) {
      p = this.load(`c_${k}.json`).then((raw) => {
        const pieces = this.decode(raw as { p: number[][] });
        this.ready.set(k, pieces);
        this.onLoad?.();
        return pieces;
      }).catch((err) => { this.cache.delete(k); throw err; });
      this.cache.set(k, p);
    }
    return p;
  }

  /** Pedaços já carregados que tocam o retângulo; dispara o carregamento do que falta. */
  piecesIn(w: number, s: number, e: number, n: number): { pieces: HDPiece[]; complete: boolean } {
    const out: HDPiece[] = [];
    let complete = true;
    for (let c = this.colOf(w); c <= this.colOf(e - 1e-9); c++)
      for (let r = this.rowOf(s); r <= this.rowOf(n - 1e-9); r++) {
        const k = this.key(c, r);
        if (!this.exists.has(k)) continue;
        const got = this.ready.get(k);
        if (got) { for (const p of got) if (p.e >= w && p.w <= e && p.n >= s && p.s <= n) out.push(p); }
        else { complete = false; this.cellAt(c, r).catch(() => undefined); }
      }
    return { pieces: out, complete };
  }

  /** Primeiro cruzamento do raio horizontal (latitude lat) entre x0 e x1; -2 se não houver. */
  private crossing(pieces: HDPiece[], lat: number, x0: number, x1: number): number {
    let best = Infinity, owner = -2;
    for (const p of pieces) {
      if (p.n < lat || p.s > lat || p.e < x0 || p.w >= x1) continue;
      const xy = p.xy;
      for (let k = 0; k < xy.length - 2; k += 2) {
        const ay = xy[k + 1], by = xy[k + 3];
        if ((ay > lat) === (by > lat)) continue;
        const x = xy[k] + ((lat - ay) * (xy[k + 2] - xy[k])) / (by - ay);
        // pedaços podem estar em mais de um ladrilho: só conta o cruzamento dentro deste
        if (x < x0 || x >= x1 || x >= best) continue;
        best = x;
        // anel com interior à direita: arco subindo -> ponto (a oeste) à esquerda; descendo -> à direita
        owner = by > ay ? p.left : p.right;
      }
    }
    return owner;
  }

  private span(c: number, steps: number, lon: number): [number, number] {
    const last = c === 360 / this.cell - 1;
    return [steps === 0 ? lon : -180 + c * this.cell, -180 + (c + 1) * this.cell + (last ? 1e-9 : 0)];
  }

  /**
   * Em que grupo (país/área disputada) está o ponto? Raio para leste: o primeiro arco
   * cruzado diz de que lado o ponto está. -1 = mar. Exato na resolução dos dados.
   */
  async locate(lon: number, lat: number): Promise<number> {
    const row = this.rowOf(lat), cols = 360 / this.cell;
    for (let c = this.colOf(lon), steps = 0; steps <= cols; steps++, c = (c + 1) % cols) {
      const [x0, x1] = this.span(c, steps, lon);
      const owner = this.crossing(await this.cellAt(c, row), lat, x0, x1);
      if (owner !== -2) return owner;
    }
    return -1;
  }

  /** Versão síncrona com o que já está carregado (tooltip); undefined se faltar ladrilho. */
  locateLoaded(lon: number, lat: number, fetchMissing = true): number | undefined {
    const row = this.rowOf(lat), cols = 360 / this.cell;
    for (let c = this.colOf(lon), steps = 0; steps <= cols; steps++, c = (c + 1) % cols) {
      const k = this.key(c, row);
      if (this.exists.has(k) && !this.ready.has(k)) { if (fetchMissing) this.cellAt(c, row).catch(() => undefined); return undefined; }
      const [x0, x1] = this.span(c, steps, lon);
      const owner = this.crossing(this.ready.get(k) ?? [], lat, x0, x1);
      if (owner !== -2) return owner;
    }
    return -1;
  }
}

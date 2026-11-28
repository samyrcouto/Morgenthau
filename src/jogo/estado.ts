// Estado do território: quem é dono de cada província. É a peça central do jogo (fronteiras = consequência).
import * as THREE from "three";
import type { Mundo } from "../dados/mundo";

type Ouvinte = (prov: number, antigo: string, novo: string) => void;

/** Cores políticas: 9 matizes de base (MAPCOLOR9 do Natural Earth, vizinhos não repetem) com variação por país. */
const BASE = [[0.80, 0.55, 0.35], [0.45, 0.62, 0.42], [0.42, 0.55, 0.75], [0.78, 0.70, 0.40], [0.62, 0.45, 0.62],
  [0.40, 0.65, 0.65], [0.75, 0.45, 0.45], [0.58, 0.58, 0.45], [0.50, 0.48, 0.70]];

export class Territorio {
  /** dono[prov] = índice do país (Mundo.paisIndice). */
  readonly dono: Uint16Array;
  readonly texDono: THREE.DataTexture;
  readonly texCor: THREE.DataTexture;
  private ouvintes: Ouvinte[] = [];

  constructor(private mundo: Mundo) {
    const N = mundo.provincias.length, linhas = Math.max(1, Math.ceil(N / 256));
    this.dono = new Uint16Array(N);
    const rg = new Uint8Array(256 * linhas * 2);
    mundo.provincias.forEach((p, i) => {
      const idx = p ? mundo.paisIndice.get(p.pais) ?? 0 : 0;
      this.dono[i] = idx;
      rg[2 * i] = idx >> 8; rg[2 * i + 1] = idx & 255;
    });
    this.texDono = new THREE.DataTexture(rg, 256, linhas, THREE.RGFormat, THREE.UnsignedByteType);
    this.texDono.needsUpdate = true;

    const P = mundo.paisDoIndice.length, cl = Math.max(1, Math.ceil(P / 256)), cor = new Uint8Array(256 * cl * 4);
    mundo.paisDoIndice.forEach((k, i) => {
      if (!k) return;
      const pais = mundo.paises[k], b = BASE[((pais.cor ?? i) + 8) % 9];
      const var_ = ((i * 2654435761) >>> 0) / 4294967296 - 0.5; // variação determinística por país
      for (let c = 0; c < 3; c++) cor[i * 4 + c] = Math.round(255 * Math.min(1, Math.max(0, b[c] * (1 + var_ * 0.25))));
      cor[i * 4 + 3] = 255;
    });
    this.texCor = new THREE.DataTexture(cor, 256, cl, THREE.RGBAFormat, THREE.UnsignedByteType);
    this.texCor.needsUpdate = true;
  }

  paisDe(prov: number): string | null { return this.mundo.paisDoIndice[this.dono[prov]] ?? null; }

  /** Transfere a posse de uma província (base para conquista e diplomacia na fase M2). */
  transferir(prov: number, pais: string) {
    const idx = this.mundo.paisIndice.get(pais);
    if (!idx || prov <= 0 || prov >= this.dono.length) throw new Error(`transferência inválida: ${prov} → ${pais}`);
    const antigo = this.paisDe(prov) ?? "";
    this.dono[prov] = idx;
    const d = this.texDono.image.data as Uint8Array;
    d[2 * prov] = idx >> 8; d[2 * prov + 1] = idx & 255;
    this.texDono.needsUpdate = true;
    this.ouvintes.forEach((f) => f(prov, antigo, pais));
  }

  /** Províncias atualmente possuídas por um país. */
  provinciasDe(pais: string): number[] {
    const idx = this.mundo.paisIndice.get(pais), out: number[] = [];
    if (!idx) return out;
    for (let i = 1; i < this.dono.length; i++) if (this.dono[i] === idx) out.push(i);
    return out;
  }

  aoMudarDono(f: Ouvinte) { this.ouvintes.push(f); }
}

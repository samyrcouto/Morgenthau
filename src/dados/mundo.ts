// Dados do mundo: carrega public/assets, guarda cópias na CPU (para a API e o clique)
// e cria as texturas da GPU (para os shaders). Formatos em docs/DADOS.md.
import * as THREE from "three";
import { baixar, canal, camadasDoAtlas, decodificar, preencherVazios, type Imagem } from "./carregar";
import { pixelDe } from "../core/geo";

export interface Provincia { id: string; n: string; pais: string; tipo?: string; iso?: string; area_km2?: number; rotulo: [number, number]; bbox?: [number, number, number, number] }
export interface PaisTerritorio { n: string; n_en?: string; tipo_en?: string; iso2?: string | null; iso3?: string | null; soberano?: string; tipo?: string; cor?: number; rotulo: [number, number]; bbox?: [number, number, number, number]; area_km2?: number; provincias: number[] }
export interface Fonte { nome: string; curto?: string; descricao?: string; org?: string; url?: string; licenca?: string; citacao?: string; acesso?: string }
export interface Fontes { fontes: Record<string, Fonte>; arquivos: Record<string, { fontes: string[]; processo?: string }> }
/** Valor com fonte. `ref` = URL da referência original; `oficial` = publicado por órgão do próprio país; `org` = órgão citado. */
export interface Campo { v: number; ano?: string; f: string; ref?: string; oficial?: boolean; org?: string }
export interface Texto { v: string; f: string; ref?: string; oficial?: boolean; org?: string; idioma?: string; ano?: string }
export interface DadosPais { campos?: Record<string, Campo>; texto?: Record<string, Texto> }
export interface Indicador { nome: string; unidade?: string; fonte?: string }
export interface Rotulo { n: string; tipo: string; tipo_en?: string; lon: number; lat: number; r?: number }
export interface Cidade { n: string; pais: string; pop: number; cap: number; lon: number; lat: number; r?: number }
export interface Rio { n?: string; r: number; c: [number, number][] }

export interface Mensal { w: number; h: number; dados: Uint8Array }

/** Um item da lista de carregamento (mostrado na tela de abertura). */
interface Item { caminho: string; nome: string; obrigatorio?: boolean }

const ITENS = {
  altitude: { caminho: "assets/relevo/altitude.png", nome: "Relevo e batimetria (ETOPO 2022)", obrigatorio: true },
  cobertura: { caminho: "assets/vegetacao/cobertura.png", nome: "Cobertura do solo (MODIS)" },
  ndvi: { caminho: "assets/vegetacao/ndvi_mensal.png", nome: "Verdor da vegetação mês a mês (MODIS NDVI)" },
  neve: { caminho: "assets/vegetacao/neve_mensal.png", nome: "Neve mês a mês (MODIS)" },
  temp: { caminho: "assets/clima/temperatura_mensal.png", nome: "Temperatura mês a mês (NASA GLDAS)" },
  chuva: { caminho: "assets/clima/chuva_mensal.png", nome: "Chuva mês a mês (NASA GLDAS)" },
  koppen: { caminho: "assets/clima/koppen.png", nome: "Zonas climáticas de Köppen" },
  sst: { caminho: "assets/oceano/temperatura_mensal.png", nome: "Temperatura do mar (MODIS)" },
  gelo: { caminho: "assets/oceano/gelo_mensal.png", nome: "Gelo marinho (GHRSST)" },
  nuvens: { caminho: "assets/atmosfera/nuvens_mensal.png", nome: "Nuvens mês a mês (MODIS)" },
  luzes: { caminho: "assets/noite/luzes.png", nome: "Luzes noturnas (NASA Black Marble)" },
  provincias: { caminho: "assets/territorio/provincias.png", nome: "Províncias (Natural Earth)" },
  provJson: { caminho: "assets/territorio/provincias.json", nome: "Tabela de províncias" },
  paisesJson: { caminho: "assets/territorio/paises.json", nome: "Países" },
  dados: { caminho: "assets/dados/paises_dados.json", nome: "Dados dos países (Banco Mundial, PNUD, CIA)" },
  indicadores: { caminho: "assets/dados/indicadores.json", nome: "Indicadores" },
  fontes: { caminho: "assets/fontes.json", nome: "Fontes" },
  cidades: { caminho: "assets/vetores/cidades.json", nome: "Cidades" },
  regioes: { caminho: "assets/vetores/regioes.json", nome: "Nomes de mares, serras e desertos" },
  rios: { caminho: "assets/vetores/rios.json", nome: "Rios" },
} satisfies Record<string, Item>;
type Chave = keyof typeof ITENS;

export type AvisoCarregamento = (estado: { item: string; feitos: number; total: number; bytes: number; avisos: string[] }) => void;

export class Mundo {
  // ---- CPU ----
  alturaW = 0; alturaH = 0; altura = new Float32Array(0); agua = new Uint8Array(0);
  coberturaW = 0; coberturaH = 0; cobertura: Uint8Array | null = null;
  ndvi: Mensal | null = null; neve: Mensal | null = null; temp: Mensal | null = null; chuva: Mensal | null = null;
  sst: Mensal | null = null; gelo: Mensal | null = null; nuvens: Mensal | null = null;
  koppen: Uint8Array | null = null; koppenW = 0; koppenH = 0;
  provW = 0; provH = 0; prov = new Uint16Array(0);
  provincias: (Provincia | null)[] = [];
  paises: Record<string, PaisTerritorio> = {};
  dados: Record<string, DadosPais> = {};
  indicadores: Record<string, Indicador> = {};
  fontes: Fontes = { fontes: {}, arquivos: {} };
  cidades: Cidade[] = [];
  regioes: Rotulo[] = [];
  rios: Rio[] = [];
  avisos: string[] = [];
  /** Índice numérico de cada país (para as texturas de dono e cor). */
  paisIndice = new Map<string, number>();
  paisDoIndice: string[] = [];

  // ---- GPU ----
  tex: Record<string, THREE.Texture> = {};

  async carregar(aviso: AvisoCarregamento) {
    const chaves = Object.keys(ITENS) as Chave[];
    let feitos = 0, bytes = 0;
    const brutos: Partial<Record<Chave, Blob>> = {};
    const prog: Record<string, number> = {};
    // baixa em paralelo (4 por vez)
    const fila = [...chaves];
    const trabalhar = async () => {
      for (let k = fila.shift(); k; k = fila.shift()) {
        const it: Item = ITENS[k];
        try {
          brutos[k] = await baixar(it.caminho, (n) => {
            bytes += n - (prog[k] ?? 0); prog[k] = n;
            aviso({ item: it.nome, feitos, total: chaves.length, bytes, avisos: this.avisos });
          });
        } catch (e) {
          if (it.obrigatorio) throw e;
          this.avisos.push(`${it.nome}: indisponível`);
        }
        feitos++;
        aviso({ item: it.nome, feitos, total: chaves.length, bytes, avisos: this.avisos });
      }
    };
    await Promise.all([trabalhar(), trabalhar(), trabalhar(), trabalhar()]);
    aviso({ item: "Preparando o planeta…", feitos, total: chaves.length, bytes, avisos: this.avisos });
    await this.montar(brutos);
  }

  private async montar(b: Partial<Record<Chave, Blob>>) {
    const img = async (k: Chave): Promise<Imagem | null> => (b[k] ? decodificar(b[k]!) : null);
    const json = async <T,>(k: Chave, padrao: T): Promise<T> => (b[k] ? (JSON.parse(await b[k]!.text()) as T) : padrao);

    // relevo: h = (R*256 + G) * 0,5 − 12000 ; B = máscara de água
    const alt = (await img("altitude"))!;
    this.alturaW = alt.w; this.alturaH = alt.h;
    const n = alt.w * alt.h, h = new Float32Array(n), ag = new Uint8Array(n), half = new Uint16Array(n * 2);
    for (let i = 0, j = 0; i < n; i++, j += 4) {
      h[i] = (alt.rgba[j] * 256 + alt.rgba[j + 1]) * 0.5 - 12000;
      ag[i] = alt.rgba[j + 2];
      half[2 * i] = THREE.DataUtils.toHalfFloat(h[i] / 1000); // km
      half[2 * i + 1] = THREE.DataUtils.toHalfFloat(ag[i] / 255);
    }
    this.altura = h; this.agua = ag;
    this.tex.altura = dataTex(half, alt.w, alt.h, THREE.RGFormat, THREE.HalfFloatType, true);

    const cob = await img("cobertura");
    if (cob) { this.cobertura = canal(cob, 0); this.coberturaW = cob.w; this.coberturaH = cob.h; }
    this.tex.cobertura = cob ? dataTex(this.cobertura!, cob.w, cob.h, THREE.RedFormat, THREE.UnsignedByteType, false) : vazia();

    const mensal = async (k: Chave, preencher: boolean): Promise<Mensal | null> => {
      const im = await img(k);
      if (!im) return null;
      const m = camadasDoAtlas(im);
      if (preencher) for (let l = 0; l < 12; l++) preencherVazios(m.dados, m.w, m.h, 255, l * m.w * m.h);
      return m;
    };
    this.ndvi = await mensal("ndvi", true);
    this.neve = await mensal("neve", true);
    this.temp = await mensal("temp", true);
    this.chuva = await mensal("chuva", true);
    this.sst = await mensal("sst", true);
    this.gelo = await mensal("gelo", true);
    this.nuvens = await mensal("nuvens", true);
    const kop = await img("koppen");
    if (kop) { this.koppen = canal(kop, 0); this.koppenW = kop.w; this.koppenH = kop.h; }

    this.tex.ndvi = this.ndvi ? arrayTex(this.ndvi) : vaziaArray();
    // A: neve, temperatura do mar, gelo marinho, nuvens — B: temperatura, chuva, köppen
    const W = 1440, H = 720;
    this.tex.mensalA = arrayTexRGBA(W, H, [this.neve, this.sst, this.gelo, this.nuvens], null);
    this.tex.mensalB = arrayTexRGBA(W, H, [this.temp, this.chuva, null, null], this.koppen ? { w: this.koppenW, h: this.koppenH, dados: this.koppen } : null);

    const luz = await img("luzes");
    this.tex.luzes = luz ? dataTex(canal(luz, 0), luz.w, luz.h, THREE.RedFormat, THREE.UnsignedByteType, true) : vazia();

    // território
    const pv = (await img("provincias")) ?? { w: 512, h: 256, rgba: new Uint8ClampedArray(512 * 256 * 4) };
    this.provW = pv.w; this.provH = pv.h;
    const np = pv.w * pv.h, ids = new Uint16Array(np), rg = new Uint8Array(np * 2);
    for (let i = 0, j = 0; i < np; i++, j += 4) { ids[i] = pv.rgba[j] * 256 + pv.rgba[j + 1]; rg[2 * i] = pv.rgba[j]; rg[2 * i + 1] = pv.rgba[j + 1]; }
    this.prov = ids;
    this.tex.provincias = dataTex(rg, pv.w, pv.h, THREE.RGFormat, THREE.UnsignedByteType, false);

    this.provincias = await json("provJson", [] as (Provincia | null)[]);
    this.paises = await json("paisesJson", {} as Record<string, PaisTerritorio>);
    this.dados = await json("dados", {} as Record<string, DadosPais>);
    this.indicadores = await json("indicadores", {} as Record<string, Indicador>);
    this.fontes = await json("fontes", { fontes: {}, arquivos: {} } as Fontes);
    this.cidades = (await json("cidades", { cidades: [] as Cidade[] })).cidades;
    this.regioes = (await json("regioes", { rotulos: [] as Rotulo[] })).rotulos;
    this.rios = (await json("rios", { linhas: [] as Rio[] })).linhas;
    Object.keys(this.paises).sort().forEach((k, i) => { this.paisIndice.set(k, i + 1); this.paisDoIndice[i + 1] = k; });
  }

  // ---------- amostragem na CPU (API, clique, tooltip) ----------
  alturaEm(lon: number, lat: number): number { const [x, y] = pixelDe(lon, lat, this.alturaW, this.alturaH); return this.altura[y * this.alturaW + x]; }
  aguaEm(lon: number, lat: number): "oceano" | "lago" | "terra" {
    const [x, y] = pixelDe(lon, lat, this.alturaW, this.alturaH), v = this.agua[y * this.alturaW + x];
    return v > 191 ? "terra" : v > 64 ? "lago" : "oceano";
  }
  provinciaEm(lon: number, lat: number): number { const [x, y] = pixelDe(lon, lat, this.provW, this.provH); return this.prov[y * this.provW + x]; }
  coberturaEm(lon: number, lat: number): number | null {
    if (!this.cobertura) return null;
    const [x, y] = pixelDe(lon, lat, this.coberturaW, this.coberturaH), v = this.cobertura[y * this.coberturaW + x];
    return v === 255 ? null : v;
  }
  koppenEm(lon: number, lat: number): number | null {
    if (!this.koppen) return null;
    const [x, y] = pixelDe(lon, lat, this.koppenW, this.koppenH), v = this.koppen[y * this.koppenW + x];
    return v === 0 || v === 255 ? null : v;
  }
  /** Valor bruto (byte) de uma camada mensal, interpolado entre dois meses. */
  mensalEm(m: Mensal | null, lon: number, lat: number, a: number, b: number, t: number): number | null {
    if (!m) return null;
    const [x, y] = pixelDe(lon, lat, m.w, m.h), i = y * m.w + x;
    return m.dados[a * m.w * m.h + i] * (1 - t) + m.dados[b * m.w * m.h + i] * t;
  }
}

// ---------- texturas ----------
function dataTex(d: ArrayBufferView, w: number, h: number, formato: THREE.PixelFormat, tipo: THREE.TextureDataType, linear: boolean): THREE.DataTexture {
  const t = new THREE.DataTexture(d as unknown as BufferSource, w, h, formato, tipo);
  t.magFilter = t.minFilter = linear ? THREE.LinearFilter : THREE.NearestFilter;
  t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.ClampToEdgeWrapping;
  t.generateMipmaps = false; t.flipY = false; t.unpackAlignment = 1;
  t.needsUpdate = true;
  return t;
}
function vazia() { return dataTex(new Uint8Array([0]), 1, 1, THREE.RedFormat, THREE.UnsignedByteType, false); }
function vaziaArray() { const t = new THREE.DataArrayTexture(new Uint8Array(12), 1, 1, 12); t.format = THREE.RedFormat; t.needsUpdate = true; return t; }

function arrayTex(m: Mensal): THREE.DataArrayTexture {
  const t = new THREE.DataArrayTexture(m.dados, m.w, m.h, 12);
  t.format = THREE.RedFormat; t.type = THREE.UnsignedByteType;
  t.magFilter = t.minFilter = THREE.LinearFilter; t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.ClampToEdgeWrapping;
  t.generateMipmaps = false; t.unpackAlignment = 1; t.needsUpdate = true;
  return t;
}

/** Junta até 4 camadas mensais (e uma camada fixa no canal B) numa textura RGBA de 12 camadas W×H (reamostra por vizinho). */
function arrayTexRGBA(W: number, H: number, ms: (Mensal | null)[], fixaB: Mensal | null): THREE.DataArrayTexture {
  const out = new Uint8Array(12 * W * H * 4);
  const amostra = (m: Mensal, camada: number) => {
    const sx = m.w / W, sy = m.h / H, base = camada * m.w * m.h;
    return (x: number, y: number) => m.dados[base + Math.floor(y * sy) * m.w + Math.floor(x * sx)];
  };
  for (let l = 0; l < 12; l++) {
    const fs = ms.map((m) => (m ? amostra(m, l) : null));
    const fb = fixaB ? amostra(fixaB, 0) : null;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const o = ((l * H + y) * W + x) * 4;
      for (let c = 0; c < 4; c++) out[o + c] = fs[c] ? fs[c]!(x, y) : 0;
      if (fb) out[o + 2] = fb(x, y);
    }
  }
  const t = new THREE.DataArrayTexture(out, W, H, 12);
  t.format = THREE.RGBAFormat; t.type = THREE.UnsignedByteType;
  t.magFilter = t.minFilter = THREE.LinearFilter; t.wrapS = THREE.RepeatWrapping; t.wrapT = THREE.ClampToEdgeWrapping;
  t.generateMipmaps = false; t.unpackAlignment = 1; t.needsUpdate = true;
  return t;
}

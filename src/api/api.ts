// GameAPI: acesso tipado a tudo o que o jogo sabe sobre o mundo, sempre com a fonte de cada dado.
// Disponível no console do navegador como `morgenthau.api`.
import type { Mundo, Fonte, Campo } from "../dados/mundo";
import type { Territorio } from "../jogo/estado";
import { mesesVizinhos } from "../core/tempo";

export const NOMES_IGBP = ["Água", "Floresta perene de coníferas", "Floresta tropical perene", "Floresta decídua de coníferas",
  "Floresta decídua de folhosas", "Floresta mista", "Arbustos densos", "Arbustos abertos", "Savana arborizada", "Savana",
  "Campos", "Áreas úmidas", "Agricultura", "Área urbana", "Mosaico agrícola", "Neve e gelo", "Árido / sem vegetação", "Água"];

export const KOPPEN = ["", "Af", "Am", "Aw", "BWh", "BWk", "BSh", "BSk", "Csa", "Csb", "Csc", "Cwa", "Cwb", "Cwc", "Cfa", "Cfb", "Cfc",
  "Dsa", "Dsb", "Dsc", "Dsd", "Dwa", "Dwb", "Dwc", "Dwd", "Dfa", "Dfb", "Dfc", "Dfd", "ET", "EF"];
export const NOMES_KOPPEN: Record<string, string> = {
  Af: "Equatorial úmido", Am: "Monção tropical", Aw: "Tropical de savana", BWh: "Desértico quente", BWk: "Desértico frio",
  BSh: "Semiárido quente", BSk: "Semiárido frio", Csa: "Mediterrâneo de verão quente", Csb: "Mediterrâneo de verão ameno", Csc: "Mediterrâneo de verão frio",
  Cwa: "Subtropical de inverno seco", Cwb: "Tropical de altitude", Cwc: "Subpolar oceânico de inverno seco", Cfa: "Subtropical úmido",
  Cfb: "Oceânico", Cfc: "Subpolar oceânico", Dsa: "Continental de verão seco e quente", Dsb: "Continental de verão seco", Dsc: "Subártico de verão seco",
  Dsd: "Subártico de verão seco e inverno extremo", Dwa: "Continental de inverno seco e verão quente", Dwb: "Continental de inverno seco",
  Dwc: "Subártico de inverno seco", Dwd: "Subártico de inverno seco extremo", Dfa: "Continental úmido de verão quente", Dfb: "Continental úmido",
  Dfc: "Subártico", Dfd: "Subártico de inverno extremo", ET: "Tundra", EF: "Gelo perpétuo",
};

export interface Valor<T> { v: T; ano?: string; fonte: Fonte & { id: string }; ref?: string; oficial?: boolean; org?: string; idioma?: string }
export interface Ambiente {
  lon: number; lat: number;
  superficie: "oceano" | "lago" | "terra";
  altitude_m: number;
  cobertura: string | null;
  koppen: { codigo: string; nome: string } | null;
  temperatura_ar_C: number | null;
  chuva_mm_mes: number | null;
  ndvi: number | null;
  neve_pct: number | null;
  temperatura_mar_C: number | null;
  gelo_marinho_pct: number | null;
  nuvens_pct: number | null;
  fontes: string[];
}

export class GameAPI {
  constructor(private mundo: Mundo, private territorio: Territorio, private agora: () => number) {}

  fonte(id: string): (Fonte & { id: string }) | null { const f = this.mundo.fontes.fontes[id]; return f ? { id, ...f } : null; }
  fontes() { return this.mundo.fontes; }

  paises() { return Object.entries(this.mundo.paises).map(([id, p]) => ({ id, nome: p.n, iso3: p.iso3 ?? null })); }
  pais(id: string) {
    const p = this.mundo.paises[id];
    if (!p) return null;
    return { id, ...p, provinciasAtuais: this.territorio.provinciasDe(id), dados: this.mundo.dados[p.iso3 ?? id] ?? this.mundo.dados[id] ?? null };
  }

  /** Indicador numérico de um país com ano e fonte (ex.: "SP.POP.TOTL"). */
  indicador(pais: string, codigo: string): Valor<number> | null {
    const iso = this.mundo.paises[pais]?.iso3 ?? pais;
    const c: Campo | undefined = (this.mundo.dados[pais] ?? this.mundo.dados[iso])?.campos?.[codigo];
    const f = c ? this.fonte(c.f) : null;
    return c && f ? { v: c.v, ano: c.ano, fonte: f, ref: c.ref, oficial: c.oficial, org: c.org } : null;
  }
  texto(pais: string, codigo: string): Valor<string> | null {
    const iso = this.mundo.paises[pais]?.iso3 ?? pais;
    const c = (this.mundo.dados[pais] ?? this.mundo.dados[iso])?.texto?.[codigo];
    const f = c ? this.fonte(c.f) : null;
    return c && f ? { v: c.v, ano: c.ano, fonte: f, ref: c.ref, oficial: c.oficial, org: c.org, idioma: c.idioma } : null;
  }

  provincia(i: number) { const p = this.mundo.provincias[i]; return p ? { indice: i, ...p, dono: this.territorio.paisDe(i) } : null; }
  provinciaEm(lon: number, lat: number) { return this.provincia(this.mundo.provinciaEm(lon, lat)); }
  paisEm(lon: number, lat: number) { const i = this.mundo.provinciaEm(lon, lat); return i ? this.territorio.paisDe(i) : null; }
  transferir(provincia: number, pais: string) { this.territorio.transferir(provincia, pais); }

  /** Tudo o que os dados reais dizem sobre um ponto da Terra na data atual do jogo. */
  ambienteEm(lon: number, lat: number, ms = this.agora()): Ambiente {
    const m = this.mundo, { a, b, t } = mesesVizinhos(ms);
    const sup = m.aguaEm(lon, lat), terra = sup === "terra";
    const v = (x: number | null, f: (b: number) => number) => (x === null ? null : Math.round(f(x) * 10) / 10);
    const cob = m.coberturaEm(lon, lat), kop = m.koppenEm(lon, lat);
    return {
      lon, lat, superficie: sup,
      altitude_m: Math.round(m.alturaEm(lon, lat)),
      cobertura: terra && cob !== null ? NOMES_IGBP[cob] : null,
      koppen: terra && kop ? { codigo: KOPPEN[kop], nome: NOMES_KOPPEN[KOPPEN[kop]] } : null,
      temperatura_ar_C: terra ? v(m.mensalEm(m.temp, lon, lat, a, b, t), (x) => x / 2 - 60) : null,
      chuva_mm_mes: terra ? v(m.mensalEm(m.chuva, lon, lat, a, b, t), (x) => (x / 5) ** 2) : null,
      ndvi: terra ? v(m.mensalEm(m.ndvi, lon, lat, a, b, t), (x) => Math.min(1, x / 250)) : null,
      neve_pct: terra ? v(m.mensalEm(m.neve, lon, lat, a, b, t), (x) => Math.min(100, x)) : null,
      temperatura_mar_C: sup === "oceano" ? v(m.mensalEm(m.sst, lon, lat, a, b, t), (x) => x / 6 - 2) : null,
      gelo_marinho_pct: sup === "oceano" ? v(m.mensalEm(m.gelo, lon, lat, a, b, t), (x) => Math.min(100, x)) : null,
      nuvens_pct: v(m.mensalEm(m.nuvens, lon, lat, a, b, t), (x) => (x / 250) * 100),
      fontes: ["relevo/altitude.png", "vegetacao/cobertura.png", "clima/koppen.png", "clima/temperatura_mensal.png", "clima/chuva_mensal.png",
        "vegetacao/ndvi_mensal.png", "vegetacao/neve_mensal.png", "oceano/temperatura_mensal.png", "oceano/gelo_mensal.png", "atmosfera/nuvens_mensal.png"]
        .flatMap((arq) => m.fontes.arquivos[arq]?.fontes ?? []).filter((x, i, l) => l.indexOf(x) === i),
    };
  }

  /** Dados ao vivo do Banco Mundial (só com internet). Não altera o pacote do jogo. */
  async aoVivoBancoMundial(iso3: string, codigo: string): Promise<{ v: number; ano: string } | null> {
    try {
      const r = await fetch(`https://api.worldbank.org/v2/country/${iso3}/indicator/${codigo}?format=json&mrnev=1`);
      const j = await r.json();
      const x = j?.[1]?.[0];
      return x && x.value != null ? { v: +x.value, ano: String(x.date) } : null;
    } catch { return null; }
  }
}

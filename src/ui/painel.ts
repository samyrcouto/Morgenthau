// Painel do país selecionado: abas de dados com fonte e ano em cada número, e o ambiente real do ponto clicado.
import type { GameAPI, Ambiente, Valor } from "../api/api";
import type { Mundo } from "../dados/mundo";
import { formatarData } from "../core/tempo";

const $ = (id: string) => document.getElementById(id)!;
export const esc = (s: string) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const fmt = (v: number, d = 0) => v.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });

export function bandeira(iso2?: string | null) {
  return iso2 && /^[A-Z]{2}$/.test(iso2) ? String.fromCodePoint(...[...iso2].map((c) => 127397 + c.charCodeAt(0))) : "🏳️";
}

/** Formata um indicador de acordo com o tipo de grandeza. */
export function formatar(codigo: string, v: number): string {
  const abs = Math.abs(v);
  const dinheiro = (x: number) => abs >= 1e12 ? `US$ ${fmt(x / 1e12, 2)} tri` : abs >= 1e9 ? `US$ ${fmt(x / 1e9, 1)} bi` : abs >= 1e6 ? `US$ ${fmt(x / 1e6, 1)} mi` : `US$ ${fmt(x)}`;
  switch (codigo) {
    case "SP.POP.TOTL": case "POP_OFICIAL": return abs >= 1e6 ? `${fmt(v / 1e6, 1)} mi` : `${fmt(v / 1e3, 1)} mil`;
    case "NY.GDP.MKTP.CD": case "MS.MIL.XPND.CD": return dinheiro(v);
    case "NY.GDP.PCAP.CD": return `US$ ${fmt(v)}`;
    case "MS.MIL.TOTL.P1": return abs >= 1e3 ? `${fmt(v / 1e3, 0)} mil` : fmt(v);
    case "SP.DYN.LE00.IN": return `${fmt(v, 1)} anos`;
    case "SP.DYN.TFRT.IN": return `${fmt(v, 2)} filhos/mulher`;
    case "EN.POP.DNST": return `${fmt(v, 1)} hab/km²`;
    case "AG.SRF.TOTL.K2": return `${fmt(v)} km²`;
    case "SI.POV.GINI": return fmt(v, 1);
    case "HDI": return fmt(v, 3);
    default:
      if (/CO2/.test(codigo)) return `${fmt(v, 2)} t/hab`;
      if (/\.(ZS|ZG)$/.test(codigo)) return `${fmt(v, 1)}%`;
      return fmt(v, abs < 10 ? 2 : 0);
  }
}

const NOMES_TEXTO: Record<string, string> = {
  capital: "Capital", regiao: "Região", renda: "Nível de renda", governo: "Forma de governo", idiomas: "Idiomas oficiais",
  chefe_estado: "Chefe de Estado", chefe_de_estado: "Chefe de Estado", chefe_governo: "Chefe de governo", moeda: "Moeda",
  fundacao: "Fundação / independência", independencia: "Independência",
};

type Aba = "geral" | "economia" | "sociedade" | "militar" | "territorio" | "fontes";
const ABAS: [Aba, string][] = [["geral", "Geral"], ["economia", "Economia"], ["sociedade", "Sociedade"], ["militar", "Militar"], ["territorio", "Território"], ["fontes", "Fontes"]];
const GRUPOS: Record<string, string[]> = {
  economia: ["NY.GDP.MKTP.CD", "NY.GDP.PCAP.CD", "NY.GDP.MKTP.KD.ZG", "FP.CPI.TOTL.ZG", "SL.UEM.TOTL.ZS", "NE.EXP.GNFS.ZS", "NE.IMP.GNFS.ZS", "SI.POV.GINI"],
  sociedade: ["POP_OFICIAL", "SP.POP.TOTL", "HDI", "SP.DYN.LE00.IN", "SP.DYN.TFRT.IN", "SP.URB.TOTL.IN.ZS", "EN.POP.DNST", "IT.NET.USER.ZS", "EG.ELC.ACCS.ZS"],
  militar: ["MS.MIL.XPND.GD.ZS", "MS.MIL.XPND.CD", "MS.MIL.TOTL.P1"],
  territorio: ["AG.SRF.TOTL.K2", "AG.LND.FRST.ZS", "AG.LND.ARBL.ZS", "EG.ELC.RNEW.ZS"],
};

export class Painel {
  private pais: string | null = null;
  private prov = 0;
  private ponto: { lon: number; lat: number } | null = null;
  private aba: Aba = "geral";
  private usadas = new Set<string>();
  aoFechar: (() => void) | null = null;

  constructor(private api: GameAPI, private mundo: Mundo, private agora: () => number) {
    $("pFechar").onclick = () => this.fechar();
    $("pAbas").innerHTML = ABAS.map(([k, n]) => `<button data-a="${k}">${n}</button>`).join("");
    $("pAbas").addEventListener("click", (e) => {
      const b = (e.target as HTMLElement).closest("button");
      if (b) { this.aba = b.dataset.a as Aba; this.render(); }
    });
  }

  abrir(pais: string, prov: number, ponto: { lon: number; lat: number } | null) {
    this.pais = pais; this.prov = prov; this.ponto = ponto;
    $("painel").hidden = false;
    this.render();
  }
  fechar() { $("painel").hidden = true; this.pais = null; this.aoFechar?.(); }
  get aberto() { return !$("painel").hidden; }
  /** Redesenha (ex.: quando o mês do jogo muda e o ambiente do ponto muda). */
  atualizar() { if (this.aberto && this.aba === "territorio") this.render(); }

  /** Linha de fonte: órgão oficial do país (com link) quando houver; senão a fonte compiladora. */
  private origem(x: Valor<unknown>): string {
    const quem = x.org ?? x.fonte.curto ?? x.fonte.org ?? x.fonte.nome;
    const dom = x.ref ? (() => { try { return new URL(x.ref).hostname.replace(/^www\./, ""); } catch { return ""; } })() : "";
    const link = x.ref ? ` · <a href="${esc(x.ref)}" target="_blank" rel="noopener">${esc(dom || "referência")}</a>` : "";
    const via = x.org && x.org !== x.fonte.nome ? ` · via ${esc(x.fonte.nome.split(/[(,]/)[0].trim())}` : "";
    return `${x.oficial ? '<span class="oficial">oficial</span> ' : ""}${esc(quem)}${x.ano ? " · " + esc(x.ano) : ""}${link}${via}`;
  }

  private linha(codigo: string): string {
    const nome = this.mundo.indicadores[codigo]?.nome ?? codigo;
    const x = this.api.indicador(this.pais!, codigo);
    if (!x) return `<div class="dado semdado"><span>${esc(nome)}</span><b>sem dado</b></div>`;
    this.usadas.add(x.fonte.id);
    return `<div class="dado"><span>${esc(nome)}</span><b>${formatar(codigo, x.v)}</b><em>${this.origem(x)}</em></div>`;
  }
  private texto(codigo: string): string {
    const x = this.api.texto(this.pais!, codigo);
    if (!x) return "";
    this.usadas.add(x.fonte.id);
    const rotulo = this.mundo.indicadores[codigo]?.nome ?? NOMES_TEXTO[codigo] ?? codigo.replace(/_/g, " ");
    return `<div class="dado"><span>${esc(rotulo)}</span><b${x.idioma && x.idioma !== "pt" ? ` lang="${esc(x.idioma)}"` : ""}>${esc(x.v)}</b><em>${this.origem(x)}</em></div>`;
  }
  /** Cartão de destaque: usa o primeiro código com dado (ex.: população oficial do país antes da estimativa harmonizada). */
  private destaque(codigos: string | string[], rotulo: string): string {
    const lista = Array.isArray(codigos) ? codigos : [codigos];
    for (const c of lista) {
      const x = this.api.indicador(this.pais!, c);
      if (!x) continue;
      this.usadas.add(x.fonte.id);
      const dica = `${x.oficial ? "Fonte oficial do país" : x.org ?? x.fonte.curto ?? x.fonte.org ?? x.fonte.nome}${x.ano ? " · " + x.ano : ""}`;
      return `<div title="${esc(dica)}"><small>${rotulo}${x.oficial ? ' <span class="oficial">oficial</span>' : ""}</small><b>${formatar(c, x.v)}</b></div>`;
    }
    return `<div><small>${rotulo}</small><b>—</b></div>`;
  }

  private render() {
    if (!this.pais) return;
    const p = this.api.pais(this.pais);
    if (!p) return;
    this.usadas.clear();
    $("pBandeira").textContent = bandeira(p.iso2);
    $("pNome").textContent = p.n;
    const prov = this.api.provincia(this.prov);
    const TIPOS: Record<string, string> = { "Sovereign country": "País soberano", Country: "País", Dependency: "Dependência", Disputed: "Território disputado", Indeterminate: "Status indeterminado", Lease: "Território arrendado", "Sovereignty": "País" };
    // "de X" só para dependências e arrendamentos (nunca para territórios disputados ou países soberanos)
    const tipoEn = p.tipo_en ?? p.tipo;
    const dependente = tipoEn === "Dependency" || tipoEn === "Lease";
    const sob = dependente && p.soberano && p.soberano !== this.pais ? (this.mundo.paises[p.soberano]?.n ?? p.soberano) : "";
    $("pSub").textContent = [TIPOS[p.tipo ?? ""] ?? p.tipo, sob ? `de ${sob}` : "", prov ? `província: ${prov.n}` : ""].filter(Boolean).join(" · ");
    document.querySelectorAll<HTMLButtonElement>("#pAbas button").forEach((b) => b.classList.toggle("on", b.dataset.a === this.aba));

    let h = "";
    if (this.aba === "geral") {
      h += `<div class="destaques">${this.destaque(["POP_OFICIAL", "SP.POP.TOTL"], "População")}${this.destaque("NY.GDP.MKTP.CD", "PIB")}${this.destaque("HDI", "IDH")}</div>`;
      const textos = Object.keys(p.dados?.texto ?? {});
      const ordem = ["capital", "governo", "chefe_estado", "chefe_de_estado", "chefe_governo", "idiomas", "moeda", "fundacao", "independencia", "regiao", "renda"];
      for (const k of [...ordem.filter((k) => textos.includes(k)), ...textos.filter((k) => !ordem.includes(k))]) h += this.texto(k);
      h += this.linha("AG.SRF.TOTL.K2");
      h += `<div class="dado"><span>Províncias controladas</span><b>${p.provinciasAtuais.length}</b></div>`;
    } else if (this.aba === "fontes") {
      // fontes de tudo o que este país mostra
      for (const g of Object.values(GRUPOS)) for (const c of g) { const x = this.api.indicador(this.pais, c); if (x) this.usadas.add(x.fonte.id); }
      for (const k of Object.keys(p.dados?.texto ?? {})) { const x = this.api.texto(this.pais, k); if (x) this.usadas.add(x.fonte.id); }
      for (const a of ["territorio/provincias.png", "territorio/paises.json"]) this.mundo.fontes.arquivos[a]?.fontes.forEach((f) => this.usadas.add(f));
      h += `<div class="fontes">${listaFontes(this.api, [...this.usadas])}</div>`;
    } else {
      for (const c of GRUPOS[this.aba]) h += this.linha(c);
      if (this.aba === "territorio") {
        if (prov) {
          h += `<h3>Província selecionada</h3>`;
          h += `<div class="dado"><span>Nome</span><b>${esc(prov.n)}</b></div>`;
          if (prov.tipo) h += `<div class="dado"><span>Tipo</span><b>${esc(prov.tipo)}</b></div>`;
          if (prov.area_km2) h += `<div class="dado"><span>Área (calculada)</span><b>${fmt(prov.area_km2)} km²</b></div>`;
        }
        if (this.ponto) h += ambienteHTML(this.api.ambienteEm(this.ponto.lon, this.ponto.lat), this.agora());
      }
    }
    $("pConteudo").innerHTML = h;
  }
}

export function ambienteHTML(a: Ambiente, ms: number): string {
  const l = (k: string, v: string | null) => (v === null ? "" : `<div class="dado"><span>${k}</span><b>${v}</b></div>`);
  const sup = { oceano: "Oceano", lago: "Lago", terra: "Terra" }[a.superficie];
  return `<h3>Ponto clicado · ${formatarData(ms)}</h3>` +
    l("Coordenadas", `${fmt(Math.abs(a.lat), 2)}° ${a.lat >= 0 ? "N" : "S"}, ${fmt(Math.abs(a.lon), 2)}° ${a.lon >= 0 ? "L" : "O"}`) +
    l("Superfície", sup) +
    l(a.superficie === "terra" ? "Altitude" : "Profundidade", `${fmt(Math.abs(a.altitude_m))} m`) +
    l("Cobertura do solo", a.cobertura) +
    l("Clima (Köppen)", a.koppen ? `${a.koppen.codigo} · ${a.koppen.nome}` : null) +
    l("Temperatura do ar (mês)", a.temperatura_ar_C === null ? null : `${fmt(a.temperatura_ar_C, 1)} °C`) +
    l("Chuva (mês)", a.chuva_mm_mes === null ? null : `${fmt(a.chuva_mm_mes)} mm`) +
    l("Verdor (NDVI)", a.ndvi === null ? null : fmt(a.ndvi, 2)) +
    l("Neve", a.neve_pct === null ? null : `${fmt(a.neve_pct)}%`) +
    l("Temperatura do mar", a.temperatura_mar_C === null ? null : `${fmt(a.temperatura_mar_C, 1)} °C`) +
    l("Gelo marinho", a.gelo_marinho_pct === null ? null : `${fmt(a.gelo_marinho_pct)}%`) +
    l("Nuvens (média do mês)", a.nuvens_pct === null ? null : `${fmt(a.nuvens_pct)}%`);
}

export function listaFontes(api: GameAPI, ids: string[]): string {
  return ids.map((id) => api.fonte(id)).filter((f): f is NonNullable<typeof f> => !!f).map((f) =>
    `<div class="f"><b>${esc(f.curto ?? f.nome)}</b>${f.org ? ` · ${esc(f.org)}` : ""}${f.descricao ? `<div>${esc(f.descricao)}</div>` : ""}` +
    `${f.curto ? `<div>Título original: <i>${esc(f.nome)}</i></div>` : ""}<div>${f.licenca ? esc(f.licenca) : ""}${f.acesso ? ` · acesso ${esc(f.acesso)}` : ""}</div>` +
    `${f.citacao ? `<div>${esc(f.citacao)}</div>` : ""}${f.url ? `<div><a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.url)}</a></div>` : ""}</div>`).join("") || `<div class="f">Sem fontes registradas.</div>`;
}

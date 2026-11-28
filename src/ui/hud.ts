// HUD do jogo: calendário e velocidade, barra de modos de mapa, legenda, opções, ajuda e dica sob o mouse.
import { MODOS, type Modo } from "../jogo/modos";
import { NOMES_VELOCIDADE, VELOCIDADES, estacao, formatarData, formatarHora, type Relogio } from "../core/tempo";
import type { GameAPI } from "../api/api";
import type { Mundo } from "../dados/mundo";
import { esc, listaFontes } from "./painel";
import { NOMES_KOPPEN } from "../api/api";

const $ = (id: string) => document.getElementById(id)!;

export interface Opcoes { exagero: number; nuvens: boolean; fronteiras: boolean; provincias: boolean; rotulos: boolean; cidades: boolean; rios: boolean; qualidade: number }

export class Hud {
  modo = 0;
  aoMudarModo: ((m: number) => void) | null = null;
  aoMudarOpcoes: ((o: Opcoes) => void) | null = null;
  readonly opcoes: Opcoes;

  constructor(private relogio: Relogio, private api: GameAPI, private mundo: Mundo, qualidade: number) {
    this.opcoes = { exagero: 25, nuvens: true, fronteiras: true, provincias: true, rotulos: true, cidades: true, rios: true, qualidade };

    // velocidade
    $("velocidades").innerHTML = VELOCIDADES.slice(1).map((_, i) => `<button data-v="${i + 1}" title="${NOMES_VELOCIDADE[i + 1]}"></button>`).join("");
    $("velocidades").addEventListener("click", (e) => {
      const b = (e.target as HTMLElement).closest("button");
      if (b) { this.relogio.mudar(+b.dataset.v!); this.atualizarRelogio(); }
    });
    $("bPausa").onclick = () => { this.relogio.pausar(); this.atualizarRelogio(); };

    // modos de mapa
    $("modos").innerHTML = MODOS.map((m) => `<button data-m="${m.id}" title="${esc(m.descricao)}"><i>${m.icone}</i><span>${m.nome}</span><small>${m.tecla}</small></button>`).join("");
    $("modos").addEventListener("click", (e) => {
      const b = (e.target as HTMLElement).closest("button");
      if (b) this.mudarModo(+b.dataset.m!);
    });

    // opções
    $("bOpcoes").onclick = () => { $("opcoes").hidden = !$("opcoes").hidden; $("bOpcoes").classList.toggle("ativo", !$("opcoes").hidden); };
    const ex = $("oExagero") as HTMLInputElement;
    ex.oninput = () => { this.opcoes.exagero = +ex.value; $("oExageroV").textContent = `${ex.value}×`; this.aoMudarOpcoes?.(this.opcoes); };
    for (const k of ["nuvens", "fronteiras", "provincias", "rotulos", "cidades", "rios"] as const) {
      const id = "o" + k[0].toUpperCase() + k.slice(1), el = $(id) as HTMLInputElement;
      el.onchange = () => { this.opcoes[k] = el.checked; this.aoMudarOpcoes?.(this.opcoes); };
    }
    const q = $("oQualidade");
    const marcarQ = () => q.querySelectorAll<HTMLButtonElement>("button").forEach((b) => b.classList.toggle("on", +b.dataset.q! === this.opcoes.qualidade));
    q.addEventListener("click", (e) => {
      const b = (e.target as HTMLElement).closest("button");
      if (b) { this.opcoes.qualidade = +b.dataset.q!; marcarQ(); this.aoMudarOpcoes?.(this.opcoes); }
    });
    marcarQ();

    // ajuda
    $("bAjuda").onclick = () => this.ajuda();

    addEventListener("keydown", (e) => {
      if (e.target instanceof HTMLInputElement) return;
      if (e.key === " ") { e.preventDefault(); this.relogio.pausar(); this.atualizarRelogio(); }
      else if (e.key === "+" || e.key === "=") { this.relogio.mudar(this.relogio.velocidade + 1); this.atualizarRelogio(); }
      else if (e.key === "-" || e.key === "_") { this.relogio.mudar(this.relogio.velocidade - 1); this.atualizarRelogio(); }
      else if (/^[1-8]$/.test(e.key)) this.mudarModo(+e.key - 1);
      else if (e.key === "h" || e.key === "H" || e.key === "F1") { e.preventDefault(); this.ajuda(); }
    });
    this.mudarModo(0);
    this.atualizarRelogio();
  }

  private ajuda() {
    const d = $("ajuda") as HTMLDialogElement;
    $("ajudaFontes").innerHTML = listaFontes(this.api, Object.keys(this.mundo.fontes.fontes));
    if (!d.open) d.showModal();
  }

  mudarModo(m: number) {
    this.modo = m;
    document.querySelectorAll<HTMLButtonElement>("#modos button").forEach((b) => b.classList.toggle("on", +b.dataset.m! === m));
    this.legenda(MODOS[m]);
    this.aoMudarModo?.(m);
  }

  private legenda(m: Modo) {
    $("lModo").textContent = m.nome;
    $("lDesc").textContent = m.descricao;
    const L = m.legenda;
    let h = "";
    if (L.tipo === "rampa") h = `<div class="rampa" style="background:linear-gradient(90deg,${L.cores.join(",")})"></div><div class="rampa-rot">${L.rotulos.map((r) => `<span>${r}</span>`).join("")}</div><div class="rampa-rot"><span>${esc(L.unidade)}</span></div>`;
    else if (L.tipo === "classes") h = `<div class="classes">${L.itens.map(([c, n]) => `<div><i style="background:${c}"></i>${esc(n)}</div>`).join("")}</div>`;
    else if (L.tipo === "grupos") h = `<div class="grupos">${L.grupos.map((g) => `<div class="g"><small>${esc(g.titulo)}</small><div>${g.itens.map(([c, k]) => `<span title="${esc(NOMES_KOPPEN[k] ?? k)}"><i style="background:${c}"></i>${esc(k)}</span>`).join("")}</div></div>`).join("")}</div>${L.nota ? `<p class="desc">${esc(L.nota)}</p>` : ""}`;
    else h = `<p class="desc">${esc(L.texto)}</p>`;
    $("lLegenda").innerHTML = h;
    const ids = [...new Set(m.arquivos.flatMap((a) => this.mundo.fontes.arquivos[a]?.fontes ?? []))];
    // nome curto (até o primeiro parêntese, vírgula ou dois-pontos); a citação completa fica na ajuda (H)
    const curto = (i: string) => this.api.fonte(i)?.curto ?? (this.api.fonte(i)?.nome ?? i).split(/[(,]/)[0].trim();
    $("lFonte").innerHTML = ids.length ? `Fontes: ${ids.map((i) => esc(curto(i))).join(" · ")} <span style="opacity:.7">· detalhes em <kbd>H</kbd></span>` : "";
  }

  atualizarRelogio() {
    const r = this.relogio;
    $("data").textContent = formatarData(r.ms);
    $("hora").textContent = `${formatarHora(r.ms)} · ${NOMES_VELOCIDADE[r.velocidade]}`;
    $("bPausa").textContent = r.velocidade === 0 ? "▶" : "⏸";
    $("bPausa").classList.toggle("ativo", r.velocidade === 0);
    document.querySelectorAll<HTMLButtonElement>("#velocidades button").forEach((b) => b.classList.toggle("on", +b.dataset.v! <= r.velocidade));
    $("estacoes").innerHTML = `<span>Norte: ${estacao(r.ms, false)}</span><span>Sul: ${estacao(r.ms, true)}</span>`;
  }

  dica(x: number, y: number, html: string | null) {
    const d = $("dica");
    if (!html) { d.style.display = "none"; return; }
    d.innerHTML = html;
    d.style.display = "block";
    const w = d.offsetWidth, h = d.offsetHeight;
    d.style.transform = `translate(${Math.min(x + 16, innerWidth - w - 8)}px, ${Math.min(y + 14, innerHeight - h - 8)}px)`;
  }
}

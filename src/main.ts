import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/barlow-condensed/500.css";
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/barlow-condensed/700.css";
import "./ui/estilo.css";
import * as THREE from "three";
import { Mundo } from "./dados/mundo";
import { Territorio } from "./jogo/estado";
import { GameAPI } from "./api/api";
import { Cena } from "./render/cena";
import { CameraJogo } from "./render/camera";
import { Rotulos } from "./render/rotulos";
import { Rios } from "./render/rios";
import { Hud } from "./ui/hud";
import { Painel, esc } from "./ui/painel";
import { Relogio, mesesVizinhos, pontoSubsolar } from "./core/tempo";
import { lonLatParaVetor } from "./core/geo";

const $ = (id: string) => document.getElementById(id)!;

function qualidadeInicial(): number {
  try { const q = localStorage.getItem("morgenthau.qualidade"); if (q !== null) return +q; } catch { /* sem armazenamento */ }
  return innerWidth < 820 || (navigator.hardwareConcurrency ?? 8) <= 4 ? 0 : 1;
}

async function iniciar() {
  const mundo = new Mundo();
  await mundo.carregar(({ item, feitos, total, bytes, avisos }) => {
    ($("cBarra") as HTMLElement).style.width = `${Math.round((feitos / total) * 100)}%`;
    $("cItem").textContent = `${item} · ${(bytes / 1e6).toFixed(1)} MB`;
    $("cAvisos").textContent = avisos.join(" · ");
  });

  const relogio = new Relogio(Date.UTC(new Date().getUTCFullYear(), new Date().getUTCMonth(), new Date().getUTCDate(), 12));
  const territorio = new Territorio(mundo);
  const api = new GameAPI(mundo, territorio, () => relogio.ms);
  let qualidade = qualidadeInicial();

  const el = $("jogo");
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  const pr = () => Math.min(devicePixelRatio || 1, [1, 1.5, 2][qualidade]);
  renderer.setPixelRatio(pr());
  renderer.setSize(el.clientWidth, el.clientHeight);
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace; // os shaders já trabalham em cores de exibição
  el.appendChild(renderer.domElement);

  const cena = new Cena(mundo, territorio, qualidade);
  const cam = new CameraJogo(renderer.domElement);
  const sub0 = pontoSubsolar(relogio.ms);
  cam.lon = sub0.lon; cam.lat = Math.max(-25, Math.min(35, sub0.lat + 15)); // começa no lado iluminado
  // em tela estreita (celular em pé) afasta a câmera para o globo caber na largura
  cam.definirAltitude(Math.min(6, 2.2 / Math.min(1, el.clientWidth / el.clientHeight / 0.9)));
  cam.redimensionar(el.clientWidth, el.clientHeight);
  const rotulos = new Rotulos($("rotulos"), mundo);
  const rios = new Rios(mundo, cena.exagero);
  cena.cena.add(rios.grupo);
  const hud = new Hud(relogio, api, mundo, qualidade);
  const painel = new Painel(api, mundo, () => relogio.ms);
  const u = cena.superficie.uniforms;

  // nuvens só no modo Físico: nos mapas político e temáticos elas escondem a informação
  const aplicarNuvens = () => {
    const on = hud.opcoes.nuvens && hud.modo === 0;
    u.uNuvensOn.value = on ? 1 : 0; cena.malhaNuvens.visible = on;
  };
  hud.aoMudarModo = (m) => { u.uModo.value = m; aplicarNuvens(); };
  hud.aoMudarOpcoes = (o) => {
    if (o.exagero !== cena.exagero) { cena.exagero = o.exagero; rios.recalcular(o.exagero); }
    aplicarNuvens();
    u.uFronteiras.value = o.fronteiras ? 1 : 0; u.uProvLinhas.value = o.provincias ? 1 : 0;
    rotulos.ligados = o.rotulos; rotulos.cidadesLigadas = o.cidades;
    if (o.qualidade !== qualidade) {
      qualidade = o.qualidade;
      try { localStorage.setItem("morgenthau.qualidade", String(qualidade)); } catch { /* ignora */ }
      renderer.setPixelRatio(pr());
    }
  };
  cena.exagero = hud.opcoes.exagero;

  // ---------- seleção e dica ----------
  const nomePais = (k: string | null) => (k ? mundo.paises[k]?.n ?? k : "");
  cam.aoClicar = (x, y) => {
    const p = cam.pontoNaTela(x, y);
    if (!p) return;
    const prov = mundo.provinciaEm(p.lon, p.lat), pais = prov ? territorio.paisDe(prov) : null;
    if (!pais) { painel.fechar(); return; }
    u.uSelProv.value = prov; u.uSelPais.value = mundo.paisIndice.get(pais) ?? 0;
    painel.abrir(pais, prov, p);
  };
  painel.aoFechar = () => { u.uSelProv.value = 0; u.uSelPais.value = 0; };
  let ultimaDica = 0;
  cam.aoMover = (x, y) => {
    const agora = performance.now();
    if (agora - ultimaDica < 40) return;
    ultimaDica = agora;
    const p = cam.pontoNaTela(x, y);
    if (!p) { hud.dica(0, 0, null); u.uHoverPais.value = 0; return; }
    const prov = mundo.provinciaEm(p.lon, p.lat), pais = prov ? territorio.paisDe(prov) : null;
    u.uHoverPais.value = pais ? mundo.paisIndice.get(pais) ?? 0 : 0;
    const a = api.ambienteEm(p.lon, p.lat);
    const info = a.superficie === "terra"
      ? [`${a.altitude_m.toLocaleString("pt-BR")} m`, a.temperatura_ar_C !== null ? `${a.temperatura_ar_C.toLocaleString("pt-BR")} °C` : "", a.koppen ? `${a.koppen.codigo} · ${a.koppen.nome}` : ""]
      : [`profundidade ${Math.abs(a.altitude_m).toLocaleString("pt-BR")} m`, a.temperatura_mar_C !== null ? `mar ${a.temperatura_mar_C.toLocaleString("pt-BR")} °C` : ""];
    const titulo = pais ? `<b>${esc(nomePais(pais))}</b><div>${esc(mundo.provincias[prov]?.n ?? "")}</div>` : `<b>${a.superficie === "lago" ? "Lago" : "Oceano"}</b>`;
    hud.dica(x, y, `${titulo}<div>${info.filter(Boolean).join(" · ")}</div>`);
  };
  renderer.domElement.addEventListener("pointerleave", () => hud.dica(0, 0, null));
  addEventListener("keydown", (e) => { if (e.key === "Escape") painel.fechar(); });

  addEventListener("resize", () => {
    renderer.setSize(el.clientWidth, el.clientHeight);
    cam.redimensionar(el.clientWidth, el.clientHeight);
  });

  // console: morgenthau.api.ambienteEm(-47.9, -15.8) etc.
  Object.assign(window, { morgenthau: { api, mundo, territorio, relogio, cam, cena } });

  // ---------- laço principal ----------
  let antes = performance.now(), ultimoDia = -1, ultimoRelogio = 0;
  const sol = new THREE.Vector3();
  const quadro = (agora: number) => {
    const dt = Math.min(0.1, (agora - antes) / 1000);
    antes = agora;
    relogio.avancar(dt);
    cam.atualizar(dt);
    const s = pontoSubsolar(relogio.ms);
    sol.set(...lonLatParaVetor(s.lon, s.lat));
    cena.atualizar(sol, mesesVizinhos(relogio.ms), relogio.ms / 86400000, agora / 1000, cam.camera, cam.alt);
    rios.atualizar(cam.alt, hud.opcoes.rios && hud.modo !== 7); // no modo Oceano, rio azul sobre terra cinza parecia mar
    renderer.render(cena.cena, cam.camera);
    rotulos.atualizar(cam.camera, cam.alt, el.clientWidth, el.clientHeight);
    if (agora - ultimoRelogio > 250) { ultimoRelogio = agora; hud.atualizarRelogio(); }
    const dia = Math.floor(relogio.ms / 86400000);
    if (dia !== ultimoDia) { ultimoDia = dia; painel.atualizar(); }
    requestAnimationFrame(quadro);
  };
  requestAnimationFrame(quadro);

  const c = $("carregando");
  c.style.opacity = "0";
  setTimeout(() => c.remove(), 900);
}

iniciar().catch((e) => {
  console.error(e);
  $("cItem").textContent = "Não foi possível iniciar o jogo.";
  $("cAvisos").textContent = String(e instanceof Error ? e.message : e);
});

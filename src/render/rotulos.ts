// Rótulos do mapa (países, capitais, mares, serras e desertos) em DOM, com culling e anticolisão.
import * as THREE from "three";
import type { Mundo } from "../dados/mundo";
import { lonLatParaVetor } from "../core/geo";

interface R {
  el: HTMLElement; p: THREE.Vector3; tipo: string;
  max: number; min: number; prioridade: number; tamanho: (alt: number) => number;
  w: number; h: number; visivel: boolean;
}

export class Rotulos {
  private lista: R[] = [];
  private v = new THREE.Vector3();
  ligados = true;
  cidadesLigadas = true;

  constructor(raiz: HTMLElement, mundo: Mundo) {
    const add = (texto: string, lon: number, lat: number, tipo: string, max: number, min: number, prioridade: number, tamanho: (alt: number) => number) => {
      const el = document.createElement("div");
      el.className = `rot rot-${tipo}`;
      el.textContent = texto;
      raiz.appendChild(el);
      this.lista.push({ el, p: new THREE.Vector3(...lonLatParaVetor(lon, lat)), tipo, max, min, prioridade, tamanho, w: 0, h: 0, visivel: false });
    };
    for (const [, p] of Object.entries(mundo.paises)) {
      const a = Math.sqrt(Math.max(p.area_km2 ?? 1000, 1));
      add(p.n, p.rotulo[0], p.rotulo[1], "pais", Math.min(4.5, Math.max(0.12, a / 900)), 0, a,
        (alt) => Math.max(10, Math.min(24, (a / alt) * 0.012)));
    }
    for (const r of mundo.regioes) {
      const marinho = /ocean|sea|gulf|bay|strait|channel|sound|lagoon|inlet|fjord/i.test(r.tipo_en ?? r.tipo);
      const rank = r.r ?? 5;
      const max = marinho ? (rank <= 1 ? 6 : rank <= 3 ? 1.4 : 0.45) : rank <= 2 ? 1.2 : rank <= 4 ? 0.5 : 0.18;
      add(r.n, r.lon, r.lat, marinho ? "mar" : "regiao", max, 0, 800 - rank * 100, () => (marinho && rank <= 1 ? 15 : 12));
    }
    for (const c of mundo.cidades) {
      if (c.cap === 1) add(c.n, c.lon, c.lat, "capital", 0.75, 0, 400 + Math.log10(c.pop + 10) * 50, () => 12);
      else if (c.pop > 5_000_000) add(c.n, c.lon, c.lat, "cidade", 0.3, 0, Math.log10(c.pop + 10) * 50, () => 11);
      else if (c.pop > 1_000_000 || c.cap === 2) add(c.n, c.lon, c.lat, "cidade", c.pop > 1_000_000 ? 0.1 : 0.045, 0, Math.log10(c.pop + 10) * 50, () => 11);
    }
    this.lista.sort((a, b) => b.prioridade - a.prioridade);
  }

  atualizar(camera: THREE.PerspectiveCamera, alt: number, largura: number, altura: number) {
    const ocupados: [number, number, number, number][] = [];
    const cam = camera.position;
    for (const r of this.lista) {
      let mostra = this.ligados && alt <= r.max && alt >= r.min && (this.cidadesLigadas || (r.tipo !== "capital" && r.tipo !== "cidade"));
      if (mostra) {
        // atrás do planeta?
        this.v.copy(cam).sub(r.p);
        mostra = this.v.dot(r.p) > 0.02 * this.v.length();
      }
      let x = 0, y = 0, fs = 0;
      if (mostra) {
        this.v.copy(r.p).project(camera);
        mostra = this.v.z < 1 && Math.abs(this.v.x) < 1.05 && Math.abs(this.v.y) < 1.05;
        x = (this.v.x * 0.5 + 0.5) * largura; y = (-this.v.y * 0.5 + 0.5) * altura;
        fs = r.tamanho(alt);
      }
      if (mostra) {
        // tamanho aproximado do texto para a anticolisão
        const w = (r.el.textContent!.length * fs * (r.tipo === "pais" ? 0.72 : 0.55)) + 8, h = fs * 1.3;
        const caixa: [number, number, number, number] = [x - w / 2, y - h / 2, x + w / 2, y + h / 2];
        if (ocupados.some((o) => caixa[0] < o[2] && caixa[2] > o[0] && caixa[1] < o[3] && caixa[3] > o[1])) mostra = false;
        else ocupados.push(caixa);
      }
      if (mostra !== r.visivel) { r.el.style.display = mostra ? "block" : "none"; r.visivel = mostra; }
      if (mostra) {
        r.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-50%)`;
        r.el.style.fontSize = `${fs.toFixed(1)}px`;
      }
    }
  }
}

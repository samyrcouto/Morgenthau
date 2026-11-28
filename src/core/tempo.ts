// Calendário do jogo e posição real do Sol (puro, testável).
import { RAD } from "./geo";

export const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];

/** Velocidades do jogo: quanto tempo do jogo passa por segundo real. Índice 0 = pausa. */
export const VELOCIDADES = [0, 3600, 6 * 3600, 86400, 5 * 86400, 30 * 86400];
export const NOMES_VELOCIDADE = ["Pausado", "1 hora/s", "6 horas/s", "1 dia/s", "5 dias/s", "1 mês/s"];

export class Relogio {
  /** Milissegundos UTC desde a época Unix. */
  ms: number;
  velocidade = 1;
  private ultima = 1;
  constructor(inicio = Date.now()) { this.ms = inicio; }
  avancar(segundosReais: number) {
    this.ms += Math.min(segundosReais, 0.25) * VELOCIDADES[this.velocidade] * 1000;
  }
  pausar() {
    if (this.velocidade === 0) this.velocidade = this.ultima;
    else { this.ultima = this.velocidade; this.velocidade = 0; }
  }
  mudar(v: number) {
    this.velocidade = Math.max(0, Math.min(VELOCIDADES.length - 1, v));
    if (this.velocidade > 0) this.ultima = this.velocidade;
  }
  get data() { return new Date(this.ms); }
}

/** Dia do ano fracionário (0 = 1º de janeiro 00:00 UTC). */
export function diaDoAno(ms: number): number {
  const d = new Date(ms), ini = Date.UTC(d.getUTCFullYear(), 0, 1);
  return (ms - ini) / 86400000;
}

/**
 * Mês contínuo para interpolar dados mensais: 0 = meio de janeiro, 1 = meio de fevereiro...
 * Retorna os dois meses vizinhos e o peso do segundo.
 */
export function mesesVizinhos(ms: number): { a: number; b: number; t: number } {
  const d = new Date(ms), y = d.getUTCFullYear(), m = d.getUTCMonth();
  const meio = (mm: number) => { const ini = Date.UTC(y, mm, 1), fim = Date.UTC(y, mm + 1, 1); return (ini + fim) / 2; };
  let a = m, b: number, t: number;
  if (ms >= meio(m)) { b = m + 1; t = (ms - meio(m)) / (meio(m + 1) - meio(m)); }
  else { b = m; a = m - 1; t = (ms - meio(m - 1)) / (meio(m) - meio(m - 1)); }
  return { a: (a + 12) % 12, b: (b + 12) % 12, t: Math.max(0, Math.min(1, t)) };
}

/**
 * Ponto subsolar (onde o Sol está a pino) pelas fórmulas da NOAA (declinação e equação do tempo).
 * Erro típico < 0,1° — suficiente para dia/noite e estações.
 */
export function pontoSubsolar(ms: number): { lat: number; lon: number } {
  const d = new Date(ms);
  const ano = d.getUTCFullYear(), bissexto = (ano % 4 === 0 && ano % 100 !== 0) || ano % 400 === 0;
  const horas = d.getUTCHours() + d.getUTCMinutes() / 60 + d.getUTCSeconds() / 3600;
  const g = ((2 * Math.PI) / (bissexto ? 366 : 365)) * (Math.floor(diaDoAno(ms)) + (horas - 12) / 24);
  const eqTempo = 229.18 * (0.000075 + 0.001868 * Math.cos(g) - 0.032077 * Math.sin(g) - 0.014615 * Math.cos(2 * g) - 0.040849 * Math.sin(2 * g)); // minutos
  const decl = 0.006918 - 0.399912 * Math.cos(g) + 0.070257 * Math.sin(g) - 0.006758 * Math.cos(2 * g) + 0.000907 * Math.sin(2 * g) - 0.002697 * Math.cos(3 * g) + 0.00148 * Math.sin(3 * g);
  let lon = -15 * (horas - 12 + eqTempo / 60);
  lon = ((lon + 540) % 360) - 180;
  return { lat: decl / RAD, lon };
}

/** Estação astronômica no hemisfério indicado. */
export function estacao(ms: number, sul: boolean): string {
  const dia = diaDoAno(ms); // equinócios/solstícios aproximados: 79, 172, 265, 355
  const norte = dia < 79 || dia >= 355 ? "inverno" : dia < 172 ? "primavera" : dia < 265 ? "verão" : "outono";
  if (!sul) return norte;
  return { inverno: "verão", primavera: "outono", "verão": "inverno", outono: "primavera" }[norte]!;
}

export function formatarData(ms: number): string {
  const d = new Date(ms);
  return `${d.getUTCDate()} de ${MESES[d.getUTCMonth()]} de ${d.getUTCFullYear()}`;
}
export function formatarHora(ms: number): string {
  const d = new Date(ms);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} UTC`;
}

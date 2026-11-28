import { describe, it, expect } from "vitest";
import { pontoSubsolar, mesesVizinhos, estacao, Relogio } from "../src/core/tempo";
import { lonLatParaVetor, vetorParaLonLat, pixelDe, distanciaKm } from "../src/core/geo";

describe("Sol", () => {
  it("solstício de junho: declinação ≈ +23,44°", () => {
    expect(pontoSubsolar(Date.UTC(2026, 5, 21, 12)).lat).toBeCloseTo(23.44, 0);
  });
  it("solstício de dezembro: declinação ≈ −23,44°", () => {
    expect(pontoSubsolar(Date.UTC(2026, 11, 21, 12)).lat).toBeCloseTo(-23.44, 0);
  });
  it("equinócio de março: declinação ≈ 0°", () => {
    expect(Math.abs(pontoSubsolar(Date.UTC(2026, 2, 20, 12)).lat)).toBeLessThan(0.6);
  });
  it("meio-dia UTC: Sol perto de Greenwich (±4° pela equação do tempo)", () => {
    expect(Math.abs(pontoSubsolar(Date.UTC(2026, 3, 15, 12)).lon)).toBeLessThan(4.5);
  });
  it("18:00 UTC: Sol sobre ~90° O", () => {
    expect(pontoSubsolar(Date.UTC(2026, 3, 15, 18)).lon).toBeCloseTo(-90, -1);
  });
});

describe("calendário", () => {
  it("meio de janeiro = mês 0 puro", () => {
    const m = mesesVizinhos(Date.UTC(2026, 0, 16, 12));
    expect(m.a === 0 && m.t < 0.05 || m.b === 0 && m.t > 0.95).toBe(true);
  });
  it("1º de março interpola fevereiro → março", () => {
    const m = mesesVizinhos(Date.UTC(2026, 2, 1));
    expect([m.a, m.b]).toEqual([1, 2]);
    expect(m.t).toBeGreaterThan(0.3);
    expect(m.t).toBeLessThan(0.7);
  });
  it("virada do ano interpola dezembro → janeiro", () => {
    const m = mesesVizinhos(Date.UTC(2026, 11, 31));
    expect([m.a, m.b]).toEqual([11, 0]);
  });
  it("estações invertidas no hemisfério sul", () => {
    expect(estacao(Date.UTC(2026, 6, 15), false)).toBe("verão");
    expect(estacao(Date.UTC(2026, 6, 15), true)).toBe("inverno");
  });
  it("pausa e retomada mantêm a velocidade anterior", () => {
    const r = new Relogio(0); r.mudar(3); r.pausar(); expect(r.velocidade).toBe(0); r.pausar(); expect(r.velocidade).toBe(3);
  });
});

describe("geografia", () => {
  it("ida e volta lon/lat ↔ vetor", () => {
    const p = vetorParaLonLat(lonLatParaVetor(-47.88, -15.79));
    expect(p.lon).toBeCloseTo(-47.88, 6);
    expect(p.lat).toBeCloseTo(-15.79, 6);
  });
  it("pixel da grade segue o contrato (linha 0 = norte, coluna 0 = −180°)", () => {
    expect(pixelDe(-179.99, 89.99, 360, 180)).toEqual([0, 0]);
    expect(pixelDe(179.99, -89.99, 360, 180)).toEqual([359, 179]);
  });
  it("São Paulo → Rio ≈ 360 km", () => {
    expect(distanciaKm(-46.63, -23.55, -43.17, -22.91)).toBeGreaterThan(340);
    expect(distanciaKm(-46.63, -23.55, -43.17, -22.91)).toBeLessThan(370);
  });
});

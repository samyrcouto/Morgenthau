import { describe, it, expect } from "vitest";
import { preencherVazios } from "../src/dados/carregar";

describe("preenchimento de vazios", () => {
  it("preenche buracos com a média dos vizinhos e mantém os valores válidos", () => {
    const w = 8, h = 4, a = new Uint8Array(w * h).fill(100);
    a[10] = 255; a[11] = 255; a[0] = 50;
    preencherVazios(a, w, h);
    expect(a[0]).toBe(50);
    expect(a[10]).toBeGreaterThan(60);
    expect(a[10]).toBeLessThan(110);
    expect([...a].includes(255)).toBe(false);
  });
  it("respeita o deslocamento de camada", () => {
    const a = new Uint8Array(32).fill(7);
    a[16 + 3] = 255;
    preencherVazios(a, 4, 4, 255, 16);
    expect(a[19]).toBe(7);
  });
});

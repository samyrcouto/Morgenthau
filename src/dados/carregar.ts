// Download e decodificação dos arquivos de public/assets (formatos em docs/DADOS.md).

export interface Imagem { w: number; h: number; rgba: Uint8ClampedArray }

export type Progresso = (carregado: number, total: number) => void;

/** Baixa um arquivo relativo à página, informando o progresso em bytes. */
export async function baixar(caminho: string, progresso?: Progresso): Promise<Blob> {
  const r = await fetch(new URL(caminho, document.baseURI));
  if (!r.ok) throw new Error(`${caminho}: HTTP ${r.status}`);
  // servidores de desenvolvimento devolvem a página HTML para arquivos inexistentes
  if (!caminho.endsWith(".html") && (r.headers.get("content-type") ?? "").includes("text/html")) throw new Error(`${caminho}: não encontrado`);
  const total = Number(r.headers.get("content-length") || 0);
  if (!r.body || !progresso) return r.blob();
  const leitor = r.body.getReader(), partes: Uint8Array[] = [];
  let n = 0;
  for (;;) {
    const { done, value } = await leitor.read();
    if (done) break;
    partes.push(value);
    n += value.length;
    progresso(n, total || n);
  }
  return new Blob(partes as BlobPart[]);
}

export async function baixarJSON<T>(caminho: string, progresso?: Progresso): Promise<T> {
  return JSON.parse(await (await baixar(caminho, progresso)).text()) as T;
}

/** Decodifica PNG preservando os bytes exatos (sem gama, sem pré-multiplicação de alfa). */
export async function decodificar(blob: Blob): Promise<Imagem> {
  const bmp = await createImageBitmap(blob, { premultiplyAlpha: "none", colorSpaceConversion: "none" });
  const cv = new OffscreenCanvas(bmp.width, bmp.height);
  const ctx = cv.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(bmp, 0, 0);
  const { data } = ctx.getImageData(0, 0, bmp.width, bmp.height);
  bmp.close();
  return { w: cv.width, h: cv.height, rgba: data };
}

/** Extrai um canal (0=R, 1=G, 2=B) como Uint8Array. */
export function canal(img: Imagem, c: number): Uint8Array {
  const n = img.w * img.h, out = new Uint8Array(n), src = img.rgba;
  for (let i = 0, j = c; i < n; i++, j += 4) out[i] = src[j];
  return out;
}

/** Separa um atlas mensal 4×3 (canal R) em 12 camadas contíguas de w×h. */
export function camadasDoAtlas(img: Imagem): { w: number; h: number; dados: Uint8Array } {
  const w = img.w / 4, h = img.h / 3, out = new Uint8Array(12 * w * h), src = img.rgba;
  for (let m = 0; m < 12; m++) {
    const ox = (m % 4) * w, oy = Math.floor(m / 4) * h, base = m * w * h;
    for (let y = 0; y < h; y++) {
      let j = ((oy + y) * img.w + ox) * 4;
      const o = base + y * w;
      for (let x = 0; x < w; x++, j += 4) out[o + x] = src[j];
    }
  }
  return { w, h, dados: out };
}

/**
 * Preenche os pixels "sem dado" (valor `vazio`) com a média dos vizinhos válidos, em pirâmide
 * (puxa/empurra). Usado em campos contínuos (temperatura, chuva, SST…) para a filtragem bilinear
 * da GPU não misturar o 255 do "sem dado" com valores reais perto do litoral.
 */
export function preencherVazios(a: Uint8Array, w: number, h: number, vazio = 255, offset = 0): void {
  const niveis: { w: number; h: number; s: Float32Array; c: Float32Array }[] = [];
  let lw = w, lh = h;
  const s0 = new Float32Array(w * h), c0 = new Float32Array(w * h);
  let algum = false;
  for (let i = 0; i < w * h; i++) {
    const v = a[offset + i];
    if (v !== vazio) { s0[i] = v; c0[i] = 1; } else algum = true;
  }
  if (!algum) return;
  niveis.push({ w, h, s: s0, c: c0 });
  while (lw > 1 || lh > 1) {
    const nw = Math.max(1, lw >> 1), nh = Math.max(1, lh >> 1), prev = niveis[niveis.length - 1];
    const s = new Float32Array(nw * nh), c = new Float32Array(nw * nh);
    for (let y = 0; y < lh; y++) {
      const ny = Math.min(nh - 1, y >> 1);
      for (let x = 0; x < lw; x++) {
        const nx = Math.min(nw - 1, x >> 1), i = y * lw + x, k = ny * nw + nx;
        s[k] += prev.s[i]; c[k] += prev.c[i];
      }
    }
    niveis.push({ w: nw, h: nh, s, c });
    lw = nw; lh = nh;
  }
  // desce: cada nível herda do mais grosso onde não tem dado
  for (let l = niveis.length - 2; l >= 0; l--) {
    const N = niveis[l], G = niveis[l + 1];
    for (let y = 0; y < N.h; y++) {
      const gy = Math.min(G.h - 1, y >> 1);
      for (let x = 0; x < N.w; x++) {
        const i = y * N.w + x;
        if (N.c[i] === 0) {
          const k = gy * G.w + Math.min(G.w - 1, x >> 1);
          if (G.c[k] > 0) { N.s[i] = G.s[k] / G.c[k]; N.c[i] = 1; }
        } else if (N.c[i] !== 1) { N.s[i] /= N.c[i]; N.c[i] = 1; }
      }
    }
  }
  for (let i = 0; i < w * h; i++) if (a[offset + i] === vazio) a[offset + i] = Math.min(254, Math.round(s0[i]));
}

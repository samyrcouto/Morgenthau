// Convenções geográficas do jogo (puro, sem Three.js nem DOM).
// Planeta de raio 1, polo norte em +Y. lon 0 em +X, lon +90 em −Z.
export const RAIO_KM = 6371.0088; // raio médio da Terra (IUGG)
export const RAD = Math.PI / 180;

export type Vec3 = [number, number, number];

export function lonLatParaVetor(lon: number, lat: number): Vec3 {
  const l = lon * RAD, p = lat * RAD, c = Math.cos(p);
  return [c * Math.cos(l), Math.sin(p), -c * Math.sin(l)];
}

export function vetorParaLonLat(v: Vec3): { lon: number; lat: number } {
  const n = Math.hypot(v[0], v[1], v[2]) || 1;
  return { lon: Math.atan2(-v[2], v[0]) / RAD, lat: Math.asin(Math.max(-1, Math.min(1, v[1] / n))) / RAD };
}

/** Pixel (x, y) da grade equiretangular W×H que contém o ponto (contrato em docs/DADOS.md). */
export function pixelDe(lon: number, lat: number, W: number, H: number): [number, number] {
  let x = Math.floor(((lon + 180) / 360) * W);
  let y = Math.floor(((90 - lat) / 180) * H);
  x = ((x % W) + W) % W;
  y = Math.max(0, Math.min(H - 1, y));
  return [x, y];
}

/** Distância de grande círculo em km (haversine, esfera média). */
export function distanciaKm(lon1: number, lat1: number, lon2: number, lat2: number): number {
  const dp = (lat2 - lat1) * RAD, dl = (lon2 - lon1) * RAD;
  const a = Math.sin(dp / 2) ** 2 + Math.cos(lat1 * RAD) * Math.cos(lat2 * RAD) * Math.sin(dl / 2) ** 2;
  return 2 * RAIO_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

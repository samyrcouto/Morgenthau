// Grandezas astronômicas derivadas das efemérides do Cesium (Simon 1994 + IAU 2006).
import * as Cesium from "cesium";

const scratch = new Cesium.Matrix3();

function toFixed(time: Cesium.JulianDate, v: Cesium.Cartesian3): Cesium.Cartesian3 {
  const m = Cesium.Transforms.computeIcrfToFixedMatrix(time, scratch) ?? Cesium.Transforms.computeTemeToPseudoFixedMatrix(time, scratch);
  return Cesium.Matrix3.multiplyByVector(m, v, new Cesium.Cartesian3());
}

export interface AstroState {
  subsolar: { lat: number; lon: number };
  sublunar: { lat: number; lon: number };
  moonDistanceKm: number;
  moonIllum: number; // 0..1
  moonPhase: string;
  sunDistanceKm: number;
}

function sub(v: Cesium.Cartesian3) {
  // ponto subastral: latitude geodésica do ponto do elipsoide cuja normal aponta para o astro
  const c = Cesium.Ellipsoid.WGS84.cartesianToCartographic(Cesium.Cartesian3.multiplyByScalar(Cesium.Cartesian3.normalize(v, new Cesium.Cartesian3()), 6.4e6, new Cesium.Cartesian3()));
  return { lat: Cesium.Math.toDegrees(c?.latitude ?? 0), lon: Cesium.Math.toDegrees(c?.longitude ?? 0) };
}

function phaseName(elong: number, waxing: boolean): string {
  if (elong < 7) return "🌑 Lua nova";
  if (elong > 173) return "🌕 Lua cheia";
  if (Math.abs(elong - 90) < 7) return waxing ? "🌓 Quarto crescente" : "🌗 Quarto minguante";
  if (elong < 90) return waxing ? "🌒 Crescente" : "🌘 Minguante";
  return waxing ? "🌔 Gibosa crescente" : "🌖 Gibosa minguante";
}

export function astro(time: Cesium.JulianDate): AstroState {
  const sunI = Cesium.Simon1994PlanetaryPositions.computeSunPositionInEarthInertialFrame(time);
  const moonI = Cesium.Simon1994PlanetaryPositions.computeMoonPositionInEarthInertialFrame(time);
  const sunF = toFixed(time, sunI), moonF = toFixed(time, moonI);
  const s = Cesium.Cartesian3.normalize(sunI, new Cesium.Cartesian3());
  const m = Cesium.Cartesian3.normalize(moonI, new Cesium.Cartesian3());
  const cosE = Cesium.Cartesian3.dot(s, m);
  const elong = Cesium.Math.toDegrees(Math.acos(Cesium.Math.clamp(cosE, -1, 1)));
  // crescente quando a Lua está a leste do Sol (produto vetorial alinhado ao polo norte da eclíptica ≈ +Z)
  const waxing = Cesium.Cartesian3.cross(s, m, new Cesium.Cartesian3()).z > 0;
  return {
    subsolar: sub(sunF),
    sublunar: sub(moonF),
    moonDistanceKm: Cesium.Cartesian3.magnitude(moonI) / 1000,
    sunDistanceKm: Cesium.Cartesian3.magnitude(sunI) / 1000,
    moonIllum: (1 - cosE) / 2,
    moonPhase: phaseName(elong, waxing),
  };
}

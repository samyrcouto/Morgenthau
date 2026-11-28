// Trechos GLSL compartilhados pelos shaders do planeta, nuvens e atmosfera.

export const GEO = /* glsl */ `
const float PI = 3.141592653589793;
// direção (planeta de raio 1, norte em +Y) -> uv da grade equiretangular (v = 0 no norte)
vec2 dirParaUV(vec3 d) {
  float lon = atan(-d.z, d.x);
  float lat = asin(clamp(d.y, -1.0, 1.0));
  return vec2(lon / (2.0 * PI) + 0.5, 0.5 - lat / PI);
}
float latDe(vec3 d) { return asin(clamp(d.y, -1.0, 1.0)); }
vec3 lesteDe(vec3 d) { vec3 e = vec3(d.z, 0.0, -d.x); float l = length(e); return l > 1e-5 ? e / l : vec3(0.0, 0.0, -1.0); }
`;

// Ruído simplex 3D (Ashima Arts / Stefan Gustavson, licença MIT)
export const RUIDO = /* glsl */ `
vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec4 mod289(vec4 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec4 permute(vec4 x) { return mod289(((x * 34.0) + 10.0) * x); }
vec4 taylorInvSqrt(vec4 r) { return 1.79284291400159 - 0.85373472095314 * r; }
float snoise(vec3 v) {
  const vec2 C = vec2(1.0 / 6.0, 1.0 / 3.0);
  const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
  vec3 i = floor(v + dot(v, C.yyy));
  vec3 x0 = v - i + dot(i, C.xxx);
  vec3 g = step(x0.yzx, x0.xyz);
  vec3 l = 1.0 - g;
  vec3 i1 = min(g.xyz, l.zxy);
  vec3 i2 = max(g.xyz, l.zxy);
  vec3 x1 = x0 - i1 + C.xxx;
  vec3 x2 = x0 - i2 + C.yyy;
  vec3 x3 = x0 - D.yyy;
  i = mod289(i);
  vec4 p = permute(permute(permute(i.z + vec4(0.0, i1.z, i2.z, 1.0)) + i.y + vec4(0.0, i1.y, i2.y, 1.0)) + i.x + vec4(0.0, i1.x, i2.x, 1.0));
  float n_ = 0.142857142857;
  vec3 ns = n_ * D.wyz - D.xzx;
  vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
  vec4 x_ = floor(j * ns.z);
  vec4 y_ = floor(j - 7.0 * x_);
  vec4 x = x_ * ns.x + ns.yyyy;
  vec4 y = y_ * ns.x + ns.yyyy;
  vec4 h = 1.0 - abs(x) - abs(y);
  vec4 b0 = vec4(x.xy, y.xy);
  vec4 b1 = vec4(x.zw, y.zw);
  vec4 s0 = floor(b0) * 2.0 + 1.0;
  vec4 s1 = floor(b1) * 2.0 + 1.0;
  vec4 sh = -step(h, vec4(0.0));
  vec4 a0 = b0.xzyw + s0.xzyw * sh.xxyy;
  vec4 a1 = b1.xzyw + s1.xzyw * sh.zzww;
  vec3 p0 = vec3(a0.xy, h.x);
  vec3 p1 = vec3(a0.zw, h.y);
  vec3 p2 = vec3(a1.xy, h.z);
  vec3 p3 = vec3(a1.zw, h.w);
  vec4 norm = taylorInvSqrt(vec4(dot(p0, p0), dot(p1, p1), dot(p2, p2), dot(p3, p3)));
  p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
  vec4 m = max(0.5 - vec4(dot(x0, x0), dot(x1, x1), dot(x2, x2), dot(x3, x3)), 0.0);
  m = m * m;
  return 105.0 * dot(m * m, vec4(dot(p0, x0), dot(p1, x1), dot(p2, x2), dot(p3, x3)));
}
float fbm(vec3 p, int oitavas) {
  float s = 0.0, a = 0.5;
  for (int i = 0; i < 6; i++) { if (i >= oitavas) break; s += a * snoise(p); p = p * 2.03 + vec3(1.7, 9.2, 3.1); a *= 0.5; }
  return s;
}
`;

/**
 * Nuvens: cobertura real do mês (MODIS) dá QUANTO céu está coberto; o ruído dá a FORMA.
 * O vento zonal real (alísios para oeste, ventos de oeste nas latitudes médias) arrasta as nuvens.
 */
export const NUVENS = /* glsl */ `
uniform sampler2DArray uMensalA; // a = fração de nuvens (0..250)
uniform float uMesA, uMesB, uMesT, uDias;
float coberturaNuvens(vec2 uv) {
  float a = texture(uMensalA, vec3(uv, uMesA)).a, b = texture(uMensalA, vec3(uv, uMesB)).a;
  return clamp(mix(a, b, uMesT) * 255.0 / 250.0, 0.0, 1.0);
}
// velocidade angular do vento zonal (rad/dia) por latitude
float vento(float lat) {
  float a = abs(lat) * 180.0 / PI;
  return -0.075 * (1.0 - smoothstep(22.0, 32.0, a)) + 0.13 * smoothstep(28.0, 40.0, a) * (1.0 - smoothstep(58.0, 68.0, a)) - 0.04 * smoothstep(66.0, 76.0, a);
}
vec3 girarY(vec3 d, float ang) { float c = cos(ang), s = sin(ang); return vec3(c * d.x + s * d.z, d.y, -s * d.x + c * d.z); }
float formaNuvens(vec3 d) {
  // fluxo em duas fases (evita que o cisalhamento estique o ruído para sempre)
  float u = vento(latDe(d)), P = 6.0;
  float f1 = fract(uDias / P), f2 = fract(uDias / P + 0.5);
  float w = abs(f1 - 0.5) * 2.0;
  // padrão em d no tempo t = padrão em d girado para trás pelo vento (u > 0 move para leste)
  vec3 a = girarY(d, -u * f1 * P), b = girarY(d, -u * f2 * P);
  float ev = uDias * 0.15;
  float n1 = fbm(a * 5.0 + vec3(0.0, 0.0, ev) + fbm(a * 2.0 + 3.0, 2) * 0.6, 5);
  float n2 = fbm(b * 5.0 + vec3(19.0, 7.0, ev) + fbm(b * 2.0 + 11.0, 2) * 0.6, 5);
  return mix(n1, n2, w) * 0.5 + 0.5;
}
float densidadeNuvens(vec3 d) {
  float c = coberturaNuvens(dirParaUV(d));
  // muito da fração de nuvens real é nuvem fina: o núcleo opaco cobre menos que a fração medida
  float limiar = mix(0.82, 0.36, c);
  float n = formaNuvens(d);
  float nucleo = smoothstep(limiar, limiar + 0.20, n);
  float veu = smoothstep(limiar - 0.12, limiar + 0.05, n) * 0.28; // véu fino ao redor
  return max(nucleo, veu) * smoothstep(0.02, 0.15, c);
}
`;

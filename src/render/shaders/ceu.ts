// Atmosfera (espalhamento Rayleigh e Mie de verdade, integrado no shader), nuvens e céu estrelado.
import { GEO, RUIDO, NUVENS } from "./comum";

/** Casca da atmosfera: desenhada pelas faces de trás, sem teste de profundidade, somando luz espalhada. */
export const ATMOSFERA_VERT = /* glsl */ `
out vec3 vMundo;
void main() { vec4 m = modelMatrix * vec4(position, 1.0); vMundo = m.xyz; gl_Position = projectionMatrix * viewMatrix * m; }
`;

export const ATMOSFERA_FRAG = /* glsl */ `
precision highp float;
uniform vec3 uSol;
uniform float uRaioAtm;     // raio do topo da atmosfera (planeta = 1)
uniform float uRaioChao;    // raio do chão (com relevo médio)
uniform float uIntensidade;
in vec3 vMundo;
out vec4 fragColor;
const int N_VISTA = 12, N_LUZ = 6;
// coeficientes de espalhamento (por unidade de raio do planeta), escala de altura comprimida para leitura de jogo
const vec3 BETA_R = vec3(5.8, 13.5, 33.1) * 2.6;
const float BETA_M = 21.0 * 2.0;
vec2 esfera(vec3 o, vec3 d, float r) {
  float b = dot(o, d), c = dot(o, o) - r * r, h = b * b - c;
  if (h < 0.0) return vec2(1e9, -1e9);
  h = sqrt(h);
  return vec2(-b - h, -b + h);
}
float densidade(vec3 p, float H) { return exp(-max(length(p) - uRaioChao, 0.0) / H); }
void main() {
  vec3 o = cameraPosition, d = normalize(vMundo - cameraPosition), L = normalize(uSol);
  vec2 ta = esfera(o, d, uRaioAtm);
  vec2 tc = esfera(o, d, uRaioChao);
  float t0 = max(ta.x, 0.0), t1 = ta.y;
  if (tc.x > 0.0) t1 = min(t1, tc.x);
  if (t1 <= t0) discard;
  float espessura = uRaioAtm - uRaioChao;
  float HR = espessura * 0.11, HM = espessura * 0.035;
  float passo = (t1 - t0) / float(N_VISTA);
  vec3 somaR = vec3(0.0), somaM = vec3(0.0);
  float odR = 0.0, odM = 0.0;
  for (int i = 0; i < N_VISTA; i++) {
    vec3 p = o + d * (t0 + passo * (float(i) + 0.5));
    float dr = densidade(p, HR) * passo, dm = densidade(p, HM) * passo;
    odR += dr; odM += dm;
    // profundidade óptica até o Sol
    vec2 tl = esfera(p, L, uRaioAtm);
    vec2 tlc = esfera(p, L, uRaioChao);
    if (tlc.x > 0.0) continue; // ponto na sombra da Terra
    float pl = tl.y / float(N_LUZ), lR = 0.0, lM = 0.0;
    for (int j = 0; j < N_LUZ; j++) {
      vec3 q = p + L * pl * (float(j) + 0.5);
      lR += densidade(q, HR) * pl; lM += densidade(q, HM) * pl;
    }
    vec3 att = exp(-(BETA_R * (odR + lR) + BETA_M * 1.1 * (odM + lM)));
    somaR += dr * att; somaM += dm * att;
  }
  float mu = dot(d, L);
  float faseR = 3.0 / (16.0 * 3.14159) * (1.0 + mu * mu);
  float g = 0.76, g2 = g * g;
  float faseM = 3.0 / (8.0 * 3.14159) * ((1.0 - g2) * (1.0 + mu * mu)) / ((2.0 + g2) * pow(1.0 + g2 - 2.0 * g * mu, 1.5));
  vec3 cor = uIntensidade * (somaR * BETA_R * faseR + somaM * BETA_M * faseM);
  cor = 1.0 - exp(-cor * 1.6); // tonemap suave
  fragColor = vec4(cor, 1.0);
}
`;

export const NUVENS_VERT = /* glsl */ `
out vec3 vDir;
out vec3 vMundo;
void main() { vDir = normalize(position); vec4 m = modelMatrix * vec4(position, 1.0); vMundo = m.xyz; gl_Position = projectionMatrix * viewMatrix * m; }
`;

export const NUVENS_FRAG = /* glsl */ `
precision highp float;
${GEO}
${RUIDO}
${NUVENS}
uniform vec3 uSol;
uniform float uOpacidade;
in vec3 vDir;
in vec3 vMundo;
out vec4 fragColor;
void main() {
  vec3 d = normalize(vDir), L = normalize(uSol);
  float dens = densidadeNuvens(d);
  if (dens < 0.01) discard;
  float mu = dot(d, L);
  float dia = smoothstep(-0.12, 0.15, mu);
  vec3 corSol = mix(vec3(1.0, 0.45, 0.25), vec3(1.0), smoothstep(0.0, 0.3, mu));
  // nuvem espessa mais clara; a fina deixa passar mais a cor de baixo (alfa menor) e fica levemente azulada
  vec3 cor = corSol * (0.30 + 0.80 * max(mu * 0.6 + 0.4, 0.0)) * dia * mix(vec3(0.82, 0.86, 0.92), vec3(1.0), dens) + vec3(0.02, 0.025, 0.035);
  // borda de visada mais transparente (casca fina)
  vec3 V = normalize(cameraPosition - vMundo);
  float rasante = smoothstep(0.0, 0.25, dot(d, V));
  fragColor = vec4(cor, dens * 0.85 * uOpacidade * mix(0.6, 1.0, rasante));
}
`;

export const ESTRELAS_VERT = /* glsl */ `
attribute float tam;
attribute vec3 cor;
uniform float uPR;
varying vec3 vCor;
void main() { vCor = cor; gl_PointSize = tam * uPR; vec4 p = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * p; }
`;
export const ESTRELAS_FRAG = /* glsl */ `
varying vec3 vCor;
void main() { float d = length(gl_PointCoord - 0.5); gl_FragColor = vec4(vCor, smoothstep(0.5, 0.05, d)); }
`;

// Shader da superfície do planeta: terreno e oceano coloridos a partir dos dados reais (sem fotos de satélite),
// relevo sombreado, dia e noite, sombras das nuvens, fronteiras do território e modos de mapa.
import { GEO, RUIDO, NUVENS } from "./comum";

export const SUPERFICIE_VERT = /* glsl */ `
${GEO}
uniform sampler2D uAltura;   // rg: altitude (km), máscara de água (0 oceano, .5 lago, 1 terra)
uniform float uExagero;      // exagero vertical do relevo
out vec3 vDir;
out vec3 vMundo;
void main() {
  vec3 d = normalize(position);
  vec2 hv = textureLod(uAltura, dirParaUV(d), 0.0).rg;
  float terra = smoothstep(0.6, 0.9, hv.g);
  float desloc = terra * max(hv.r, 0.0) / 6371.0 * uExagero;
  vec3 p = d * (1.0 + desloc);
  vDir = d;
  vec4 m = modelMatrix * vec4(p, 1.0);
  vMundo = m.xyz;
  gl_Position = projectionMatrix * viewMatrix * m;
}
`;

export const SUPERFICIE_FRAG = /* glsl */ `
precision highp float;
precision highp int;
${GEO}
${RUIDO}
${NUVENS}
uniform sampler2D uAltura;
uniform vec2 uAlturaTam;
uniform sampler2D uCobertura;     // classe IGBP (R8, vizinho mais próximo)
uniform sampler2DArray uNdvi;     // NDVI mensal
uniform sampler2DArray uMensalB;  // r = temperatura do ar, g = chuva, b = Köppen
uniform sampler2D uLuzes;
uniform sampler2D uProv0;         // ids de província (RG8) em alta resolução
uniform sampler2D uProv1;         // ids reduzidos 4× (zoom médio)
uniform sampler2D uProv2;         // ids reduzidos 16× (zoom distante)
uniform sampler2D uDono;          // província -> país dono (RG8, 256 colunas)
uniform sampler2D uCorPais;       // país -> cor (RGBA8, 256 colunas)
uniform vec3 uSol;
uniform float uTempoReal;         // segundos reais (ondas)
uniform float uModo;              // 0 físico, 1 político, 2 relevo, 3 clima, 4 temperatura, 5 chuva, 6 vegetação, 7 oceano
uniform float uRelevoSombra;
uniform float uFronteiras, uProvLinhas, uNuvensOn, uTemNdvi, uTemCobertura, uAltCam;
uniform float uSelProv, uSelPais, uHoverProv, uHoverPais;
in vec3 vDir;
in vec3 vMundo;
out vec4 fragColor;

// ---------- paletas ----------
vec3 corIGBP(int c) {
  if (c == 1) return vec3(0.110, 0.220, 0.150);  // floresta perene de coníferas
  if (c == 2) return vec3(0.090, 0.250, 0.100);  // floresta tropical perene
  if (c == 3) return vec3(0.200, 0.300, 0.170);
  if (c == 4) return vec3(0.200, 0.330, 0.140);
  if (c == 5) return vec3(0.160, 0.290, 0.150);  // floresta mista
  if (c == 6) return vec3(0.360, 0.360, 0.220);  // arbustos densos
  if (c == 7) return vec3(0.560, 0.500, 0.340);  // arbustos abertos
  if (c == 8) return vec3(0.330, 0.390, 0.190);  // savana arborizada
  if (c == 9) return vec3(0.560, 0.540, 0.300);  // savana
  if (c == 10) return vec3(0.470, 0.520, 0.270); // campos
  if (c == 11) return vec3(0.200, 0.320, 0.240); // áreas úmidas
  if (c == 12) return vec3(0.460, 0.500, 0.250); // agricultura
  if (c == 13) return vec3(0.420, 0.400, 0.380); // urbano
  if (c == 14) return vec3(0.380, 0.450, 0.220); // mosaico agrícola
  if (c == 15) return vec3(0.920, 0.940, 0.960); // neve e gelo
  if (c == 16) return vec3(0.780, 0.680, 0.500); // árido
  return vec3(0.500, 0.480, 0.330);
}
vec3 rampa(float t, vec3 a, vec3 b, vec3 c, vec3 d, vec3 e) {
  t = clamp(t, 0.0, 1.0) * 4.0;
  if (t < 1.0) return mix(a, b, t);
  if (t < 2.0) return mix(b, c, t - 1.0);
  if (t < 3.0) return mix(c, d, t - 2.0);
  return mix(d, e, t - 3.0);
}
vec3 corTemperatura(float t) { // -40..+40 °C
  return rampa((t + 40.0) / 80.0, vec3(0.30, 0.10, 0.45), vec3(0.15, 0.35, 0.85), vec3(0.85, 0.93, 0.95), vec3(0.98, 0.70, 0.20), vec3(0.70, 0.08, 0.08));
}
vec3 corChuva(float p) { // mm/mês, escala raiz
  return rampa(sqrt(clamp(p, 0.0, 600.0) / 600.0), vec3(0.85, 0.75, 0.55), vec3(0.75, 0.85, 0.45), vec3(0.25, 0.65, 0.35), vec3(0.15, 0.45, 0.80), vec3(0.35, 0.15, 0.60));
}
vec3 corNdvi(float v) {
  return rampa(v / 0.9, vec3(0.62, 0.50, 0.34), vec3(0.80, 0.78, 0.45), vec3(0.55, 0.72, 0.30), vec3(0.22, 0.55, 0.20), vec3(0.06, 0.30, 0.10));
}
vec3 corHipso(float h) {
  if (h < 0.0) return rampa(-h / 6000.0, vec3(0.55, 0.80, 0.90), vec3(0.30, 0.60, 0.82), vec3(0.15, 0.40, 0.70), vec3(0.08, 0.25, 0.52), vec3(0.04, 0.12, 0.32));
  return rampa(h / 5000.0, vec3(0.32, 0.56, 0.32), vec3(0.62, 0.72, 0.40), vec3(0.86, 0.78, 0.52), vec3(0.62, 0.45, 0.30), vec3(0.95, 0.95, 0.95));
}
vec3 corKoppen(int k) {
  vec3 c[31] = vec3[31](vec3(0.5),
    vec3(0.00,0.00,1.00), vec3(0.00,0.47,1.00), vec3(0.27,0.67,0.98), vec3(1.00,0.00,0.00), vec3(1.00,0.59,0.59),
    vec3(0.96,0.65,0.00), vec3(1.00,0.86,0.39), vec3(1.00,1.00,0.00), vec3(0.78,0.78,0.00), vec3(0.59,0.59,0.00),
    vec3(0.59,1.00,0.59), vec3(0.39,0.78,0.39), vec3(0.20,0.59,0.20), vec3(0.78,1.00,0.31), vec3(0.39,1.00,0.31),
    vec3(0.20,0.78,0.00), vec3(1.00,0.00,1.00), vec3(0.78,0.00,0.78), vec3(0.59,0.20,0.59), vec3(0.59,0.39,0.59),
    vec3(0.67,0.69,1.00), vec3(0.35,0.47,0.86), vec3(0.29,0.31,0.71), vec3(0.20,0.00,0.53), vec3(0.00,1.00,1.00),
    vec3(0.22,0.78,1.00), vec3(0.00,0.49,0.49), vec3(0.00,0.27,0.37), vec3(0.70,0.70,0.70), vec3(0.40,0.40,0.40));
  return mix(c[clamp(k, 0, 30)], vec3(0.6), 0.18); // um pouco menos saturado que a paleta científica
}

// ---------- território ----------
int idEm(sampler2D t, ivec2 p, ivec2 tam) {
  p.x = (p.x % tam.x + tam.x) % tam.x;
  p.y = clamp(p.y, 0, tam.y - 1);
  vec2 rg = texelFetch(t, p, 0).rg * 255.0 + 0.5;
  return int(rg.r) * 256 + int(rg.g);
}
int donoDe(int prov) {
  if (prov <= 0) return 0;
  vec2 rg = texelFetch(uDono, ivec2(prov % 256, prov / 256), 0).rg * 255.0 + 0.5;
  return int(rg.r) * 256 + int(rg.g);
}
vec3 corDoPais(int p) { return texelFetch(uCorPais, ivec2(p % 256, p / 256), 0).rgb; }

// contorno: linha de largura 'larg' (px) na isolinha 0,5 do campo bilinear dos indicadores dos 4 texels.
// O gradiente é analítico (fwidth salta entre texels e quebraria a linha em tracejado).
float contorno(float e[4], vec2 f, vec2 px, float larg) {
  if (min(min(e[0], e[1]), min(e[2], e[3])) == max(max(e[0], e[1]), max(e[2], e[3]))) return 0.0;
  float v = mix(mix(e[0], e[1], f.x), mix(e[2], e[3], f.x), f.y);
  float gx = mix(e[1] - e[0], e[3] - e[2], f.y), gy = mix(e[2] - e[0], e[3] - e[1], f.x);
  float g = max(abs(gx) * px.x + abs(gy) * px.y, 1e-4);
  return 1.0 - smoothstep(larg - 0.5, larg + 0.5, abs(v - 0.5) / g);
}

void main() {
  vec3 d = normalize(vDir);
  vec2 uv = dirParaUV(d);
  float lat = latDe(d);
  vec3 L = normalize(uSol);
  vec3 V = normalize(cameraPosition - vMundo);

  // ---------- relevo ----------
  vec2 tx = 1.0 / uAlturaTam;
  vec2 hv = texture(uAltura, uv).rg;
  float h = hv.r * 1000.0;
  float hE = texture(uAltura, uv + vec2(tx.x, 0.0)).r * 1000.0, hW = texture(uAltura, uv - vec2(tx.x, 0.0)).r * 1000.0;
  float hN = texture(uAltura, uv - vec2(0.0, tx.y)).r * 1000.0, hS = texture(uAltura, uv + vec2(0.0, tx.y)).r * 1000.0;
  float metrosX = 2.0 * tx.x * 2.0 * PI * 6371000.0 * max(cos(lat), 0.05);
  float metrosY = 2.0 * tx.y * PI * 6371000.0;
  vec2 grad = vec2((hE - hW) / metrosX, (hN - hS) / metrosY);
  vec3 leste = lesteDe(d), norte = cross(d, leste);
  float inclinacao = length(grad);

  // terra / lago / oceano, com antisserrilhado na linha da costa
  float wAA = max(fwidth(hv.g) * 0.8, 0.02);
  float terra = smoothstep(0.75 - wAA, 0.75 + wAA, hv.g);
  float lago = (1.0 - terra) * smoothstep(0.25 - wAA, 0.25 + wAA, hv.g);

  // ---------- dados do mês ----------
  vec4 mA = mix(texture(uMensalA, vec3(uv, uMesA)), texture(uMensalA, vec3(uv, uMesB)), uMesT) * 255.0;
  vec4 mB = mix(texture(uMensalB, vec3(uv, uMesA)), texture(uMensalB, vec3(uv, uMesB)), uMesT) * 255.0;
  float neve = clamp(mA.r / 100.0, 0.0, 1.0);
  float sst = mA.g / 6.0 - 2.0;
  float gelo = clamp(mA.b / 100.0, 0.0, 1.0);
  float tAr = mB.r / 2.0 - 60.0;
  float pMes = pow(mB.g / 5.0, 2.0);
  float ndvi = clamp(mix(texture(uNdvi, vec3(uv, uMesA)).r, texture(uNdvi, vec3(uv, uMesB)).r, uMesT) * 255.0 / 250.0, 0.0, 1.0);

  // ---------- cor do terreno (bioma real + verdor do mês + neve + rocha) ----------
  vec3 corTerra;
  {
    ivec2 cs = textureSize(uCobertura, 0);
    vec2 pc = uv * vec2(cs) - 0.5;
    ivec2 c0 = ivec2(floor(pc));
    vec2 fc = fract(pc);
    vec3 cc[4];
    for (int k = 0; k < 4; k++) {
      ivec2 o = c0 + ivec2(k & 1, k >> 1);
      o.x = (o.x % cs.x + cs.x) % cs.x; o.y = clamp(o.y, 0, cs.y - 1);
      int cl = int(texelFetch(uCobertura, o, 0).r * 255.0 + 0.5);
      if (uTemCobertura < 0.5 || cl == 0 || cl == 17 || cl == 255) cl = 10;
      cc[k] = corIGBP(cl);
    }
    vec3 base = mix(mix(cc[0], cc[1], fc.x), mix(cc[2], cc[3], fc.x), fc.y);
    // verdor real do mês: seca puxa para palha, chuva e crescimento puxam para verde
    if (uTemNdvi > 0.5) {
      float verde = smoothstep(0.12, 0.75, ndvi);
      vec3 seco = mix(base, vec3(0.62, 0.55, 0.38), 0.55);
      vec3 vivo = base * vec3(0.88, 1.12, 0.86);
      float vegetado = 1.0 - smoothstep(0.55, 0.75, dot(base, vec3(0.33))); // árido e gelo não mudam
      base = mix(base, mix(seco, vivo, verde), vegetado * 0.85);
    }
    // variação de desertos (tons de areia e pedra) e textura de detalhe
    float rv = fbm(d * 40.0, 4), rf = fbm(d * 900.0, 3);
    float arido = smoothstep(0.55, 0.7, dot(base, vec3(0.33))) * (1.0 - neve);
    base = mix(base, base * mix(vec3(1.06, 0.92, 0.80), vec3(0.95, 0.97, 1.02), rv * 0.5 + 0.5), arido);
    float detalhe = 1.0 - smoothstep(0.02, 0.4, uAltCam);
    base *= 1.0 + rv * 0.06 + rf * 0.08 * detalhe;
    // rocha nas encostas íngremes e nas grandes altitudes
    float rocha = smoothstep(0.06, 0.22, inclinacao) * 0.7 + smoothstep(3200.0, 5200.0, h) * 0.5;
    base = mix(base, vec3(0.40, 0.37, 0.34) * (0.9 + 0.2 * rv), clamp(rocha, 0.0, 0.85));
    // neve do mês (MODIS) e neve permanente das altas montanhas frias
    float neveAlta = smoothstep(4500.0 - 3500.0 * smoothstep(30.0, 70.0, abs(lat) * 180.0 / PI), 6000.0, h) * smoothstep(2.0, -6.0, tAr);
    float n = max(smoothstep(0.08, 0.65, neve), neveAlta);
    base = mix(base, vec3(0.93, 0.95, 0.98) * (0.94 + 0.06 * rf), n);
    corTerra = base;
  }

  // ---------- cor da água (profundidade real + temperatura do mar + gelo) ----------
  vec3 corAgua;
  {
    float prof = max(-h, 0.0);
    vec3 c = mix(vec3(0.10, 0.52, 0.58), vec3(0.05, 0.32, 0.48), smoothstep(0.0, 90.0, prof));
    c = mix(c, vec3(0.03, 0.17, 0.35), smoothstep(90.0, 900.0, prof));
    c = mix(c, vec3(0.012, 0.06, 0.17), smoothstep(900.0, 5500.0, prof));
    float quente = smoothstep(20.0, 29.0, sst), frio = 1.0 - smoothstep(0.0, 12.0, sst);
    c = mix(c, c * vec3(0.80, 1.10, 1.05), quente * (1.0 - smoothstep(30.0, 300.0, prof)));
    c = mix(c, vec3(0.05, 0.12, 0.18), frio * 0.35);
    c = mix(c, vec3(0.05, 0.16, 0.20), lago);
    float rg = fbm(d * 300.0, 3);
    c = mix(c, vec3(0.86, 0.91, 0.96) * (0.92 + 0.08 * rg), smoothstep(0.12, 0.6, gelo + rg * 0.08) * (1.0 - lago));
    corAgua = c;
  }

  // ---------- normais: relevo da terra e do fundo do mar (suave) ----------
  vec3 nTerra = normalize(d - (leste * grad.x + norte * grad.y) * uRelevoSombra);
  vec3 nMar = normalize(d - (leste * grad.x + norte * grad.y) * uRelevoSombra * 0.25);

  // ---------- iluminação ----------
  float mu = dot(d, L);
  float dia = smoothstep(-0.10, 0.12, mu);
  vec3 corSol = mix(vec3(1.0, 0.50, 0.25), vec3(1.0, 0.97, 0.92), smoothstep(0.0, 0.35, mu));
  vec3 ceu = vec3(0.30, 0.48, 0.80);
  float sombraNuvem = 1.0;
  if (uNuvensOn > 0.5) sombraNuvem = 1.0 - 0.55 * densidadeNuvens(normalize(d + L * 0.012)) * dia;

  vec3 albedo = mix(corAgua, corTerra, terra);
  vec3 n = normalize(mix(nMar, nTerra, terra));
  float difusa = max(dot(n, L), 0.0);
  vec3 cor = albedo * (corSol * difusa * dia * 1.35 * sombraNuvem + ceu * 0.05 + 0.012);

  // brilho do Sol e reflexo do céu no mar, com ondas animadas
  float aguaVis = 1.0 - terra;
  if (aguaVis > 0.01) {
    // ondas: frequência ligada ao zoom para não virar chiado de pixel; de longe o brilho fica largo e suave
    float t = uTempoReal * 0.03;
    float freq = mix(2500.0, 60.0, smoothstep(0.01, 1.5, uAltCam));
    vec3 q = d * freq;
    vec2 onda = vec2(snoise(q + vec3(t, 0.0, 0.0)), snoise(q + vec3(0.0, t, 13.0))) * mix(0.05, 0.006, smoothstep(0.01, 1.5, uAltCam));
    vec3 nO = normalize(d + leste * onda.x + norte * onda.y);
    vec3 H = normalize(L + V);
    float nh = max(dot(nO, H), 0.0);
    float esp = pow(nh, 400.0) * 0.9 + pow(nh, 80.0) * mix(0.12, 0.05, smoothstep(0.3, 1.5, uAltCam));
    float fres = pow(1.0 - max(dot(d, V), 0.0), 5.0);
    cor += aguaVis * (1.0 - gelo) * (esp * corSol * dia * sombraNuvem + fres * ceu * 0.35 * dia);
  }

  // luzes das cidades no lado noturno (NASA Black Marble)
  float noite = 1.0 - smoothstep(-0.18, 0.04, mu);
  float luz = texture(uLuzes, uv).r;
  cor += vec3(1.0, 0.72, 0.40) * (pow(luz, 1.15) * 1.6 + luz * luz * 0.8) * noite * terra;
  cor += albedo * vec3(0.10, 0.13, 0.20) * 0.18 * noite; // luar: o contorno dos continentes não some à noite

  // ---------- modos de mapa temáticos (iluminação mais suave para leitura) ----------
  int modo = int(uModo + 0.5);
  float sombraLeve = 0.55 + 0.45 * clamp(dot(n, L) * 0.5 + 0.5, 0.0, 1.0);
  float leitura = mix(0.55, 1.0, dia);
  if (modo >= 2) {
    vec3 t = albedo;
    if (modo == 2) t = corHipso(h);
    else if (modo == 3) {
      // classe com maior peso bilinear entre os 4 texels vizinhos: bordas suaves sem misturar classes
      ivec2 ks = textureSize(uMensalB, 0).xy;
      vec2 pk = uv * vec2(ks) - 0.5;
      ivec2 k0 = ivec2(floor(pk));
      vec2 fk = fract(pk);
      int kc[4]; float kw[4] = float[4]((1.0 - fk.x) * (1.0 - fk.y), fk.x * (1.0 - fk.y), (1.0 - fk.x) * fk.y, fk.x * fk.y);
      for (int q = 0; q < 4; q++) {
        ivec2 o = k0 + ivec2(q & 1, q >> 1);
        o.x = (o.x % ks.x + ks.x) % ks.x; o.y = clamp(o.y, 0, ks.y - 1);
        kc[q] = int(texelFetch(uMensalB, ivec3(o, 0), 0).b * 255.0 + 0.5);
      }
      int k = kc[0]; float melhor = -1.0;
      for (int q = 0; q < 4; q++) {
        float w = 0.0;
        for (int r = 0; r < 4; r++) w += kc[r] == kc[q] ? kw[r] : 0.0;
        if (w > melhor) { melhor = w; k = kc[q]; }
      }
      t = terra > 0.5 && k > 0 ? corKoppen(k) : corAgua * 0.8;
    }
    else if (modo == 4) t = terra > 0.5 ? corTemperatura(tAr) : mix(corAgua, vec3(0.3), 0.5);
    else if (modo == 5) t = terra > 0.5 ? corChuva(pMes) : mix(corAgua, vec3(0.3), 0.5);
    else if (modo == 6) t = terra > 0.5 ? corNdvi(ndvi) : mix(corAgua, vec3(0.3), 0.5);
    else if (modo == 7) {
      vec3 cs = rampa((sst + 2.0) / 34.0, vec3(0.30, 0.10, 0.45), vec3(0.15, 0.35, 0.85), vec3(0.85, 0.93, 0.95), vec3(0.98, 0.70, 0.20), vec3(0.70, 0.08, 0.08));
      t = terra > 0.5 ? vec3(0.32, 0.30, 0.28) : mix(cs, vec3(0.92, 0.95, 1.0), smoothstep(0.15, 0.6, gelo));
    }
    cor = t * sombraLeve * leitura;
  }

  // ---------- território: preenchimento político, fronteiras e seleção ----------
  {
    ivec2 tam0 = textureSize(uProv0, 0);
    vec2 pp0 = uv * vec2(tam0) - 0.5;
    vec2 px0 = fwidth(pp0);
    // escolhe a grade em que um texel ocupa ~1 pixel ou mais (texel menor que o pixel quebra a linha em tracejado)
    int nivel = px0.x <= 1.0 ? 0 : px0.x <= 4.0 ? 1 : 2;
    ivec2 tam = nivel == 0 ? tam0 : nivel == 1 ? textureSize(uProv1, 0) : textureSize(uProv2, 0);
    vec2 pp = uv * vec2(tam) - 0.5;
    vec2 px = fwidth(pp);
    ivec2 b0 = ivec2(floor(pp));
    vec2 f = fract(pp);
    int ids[4], donos[4];
    for (int k = 0; k < 4; k++) {
      ivec2 o = b0 + ivec2(k & 1, k >> 1);
      ids[k] = nivel == 0 ? idEm(uProv0, o, tam) : nivel == 1 ? idEm(uProv1, o, tam) : idEm(uProv2, o, tam);
      donos[k] = donoDe(ids[k]);
    }
    // pesos bilineares dos 4 texels: decidem o dono deste fragmento e dão bordas suaves (sem degraus)
    float bw[4] = float[4]((1.0 - f.x) * (1.0 - f.y), f.x * (1.0 - f.y), (1.0 - f.x) * f.y, f.x * f.y);
    int meu = ids[0], meuPais = donos[0];
    {
      float melhorP = -1.0, melhorD = -1.0;
      for (int k = 0; k < 4; k++) {
        float wp = 0.0, wd = 0.0;
        for (int j = 0; j < 4; j++) { wp += ids[j] == ids[k] ? bw[j] : 0.0; wd += donos[j] == donos[k] ? bw[j] : 0.0; }
        if (wp > melhorP) { melhorP = wp; meu = ids[k]; }
        if (wd > melhorD) { melhorD = wd; meuPais = donos[k]; }
      }
    }
    // indicadores por canto (1 = "do mesmo lado") -> contorno da isolinha 0,5 do campo bilinear
    float eP[4], eV[4], eS[4], eSP[4];
    for (int k = 0; k < 4; k++) {
      eP[k] = (meuPais == 0 || donos[k] == 0 || donos[k] == meuPais) ? 1.0 : 0.0;  // fronteira só entre dois países
      eV[k] = ids[k] == meu ? 1.0 : 0.0;
      eS[k] = float(donos[k]) == uSelPais ? 1.0 : 0.0;
      eSP[k] = float(ids[k]) == uSelProv ? 1.0 : 0.0;
    }
    float linhaPais = contorno(eP, f, px, 1.3);
    float nucleoPais = contorno(eP, f, px, 0.55);
    float linhaProv = contorno(eV, f, px, 0.5) * (1.0 - smoothstep(0.6, 1.6, px.x)) * (1.0 - smoothstep(0.25, 0.7, uAltCam)) * uProvLinhas;

    if (modo == 1 && meuPais > 0) {
      vec3 cp = corDoPais(meuPais);
      float relevo = 0.75 + 0.25 * clamp(dot(nTerra, L) * 0.5 + 0.5, 0.0, 1.0);
      cor = mix(cor, cp * relevo * leitura, 0.72 * terra);
    }
    // destaque do país e da província selecionados / sob o mouse
    bool sel = meuPais > 0 && float(meuPais) == uSelPais;
    bool selP = meu > 0 && float(meu) == uSelProv;
    bool hov = meuPais > 0 && float(meuPais) == uHoverPais;
    if (sel) cor = mix(cor, vec3(1.0, 0.85, 0.40), 0.16 * terra);
    if (selP) cor = mix(cor, vec3(1.0, 0.90, 0.55), 0.22 * terra);
    if (hov && !sel) cor = mix(cor, vec3(1.0), 0.07 * terra);

    cor = mix(cor, vec3(0.02, 0.02, 0.03), uFronteiras * linhaPais * 0.5);
    cor = mix(cor, modo == 1 ? vec3(0.10, 0.08, 0.06) : vec3(0.98, 0.94, 0.82), uFronteiras * nucleoPais * 0.95);
    cor = mix(cor, vec3(0.95, 0.92, 0.85), linhaProv * 0.35 * terra);
    if (uSelPais > 0.0) cor = mix(cor, vec3(1.0, 0.80, 0.30), contorno(eS, f, px, 1.4));
    if (uSelProv > 0.0) cor = mix(cor, vec3(1.0, 0.95, 0.75), contorno(eSP, f, px, 0.8));
  }

  fragColor = vec4(cor, 1.0);
}
`;

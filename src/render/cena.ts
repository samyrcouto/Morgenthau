// Monta a cena: planeta, nuvens, atmosfera, céu estrelado e Sol. Atualiza os uniforms a cada quadro.
import * as THREE from "three";
import type { Mundo } from "../dados/mundo";
import type { Territorio } from "../jogo/estado";
import { SUPERFICIE_VERT, SUPERFICIE_FRAG } from "./shaders/superficie";
import { ATMOSFERA_VERT, ATMOSFERA_FRAG, NUVENS_VERT, NUVENS_FRAG, ESTRELAS_VERT, ESTRELAS_FRAG } from "./shaders/ceu";
import { lonLatParaVetor } from "../core/geo";

/** Esfera-cubo: vértices bem distribuídos (sem concentração nos polos como na UV-esfera). */
export function esferaCubo(n: number): THREE.BufferGeometry {
  const pos: number[] = [], idx: number[] = [];
  const faces: [THREE.Vector3, THREE.Vector3, THREE.Vector3][] = [
    [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 0, -1), new THREE.Vector3(0, 1, 0)],
    [new THREE.Vector3(-1, 0, 0), new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, 1, 0)],
    [new THREE.Vector3(0, 1, 0), new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 0, -1)],
    [new THREE.Vector3(0, -1, 0), new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 0, 1)],
    [new THREE.Vector3(0, 0, 1), new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0)],
    [new THREE.Vector3(0, 0, -1), new THREE.Vector3(-1, 0, 0), new THREE.Vector3(0, 1, 0)],
  ];
  const v = new THREE.Vector3();
  for (const [c, a, b] of faces) {
    const base = pos.length / 3;
    for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
      // distribuição "tangente" deixa as células do cubo mais uniformes na esfera
      const s = Math.tan(((i / n) * 2 - 1) * Math.PI / 4), t = Math.tan(((j / n) * 2 - 1) * Math.PI / 4);
      v.copy(c).addScaledVector(a, s).addScaledVector(b, t).normalize();
      pos.push(v.x, v.y, v.z);
    }
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const p = base + j * (n + 1) + i;
      idx.push(p, p + 1, p + n + 1, p + 1, p + n + 2, p + n + 1);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeBoundingSphere();
  return g;
}

/** Reduz a grade de províncias (para o zoom distante) pegando o valor mais frequente de cada bloco. */
function reduzirProvincias(ids: Uint16Array, w: number, h: number, f: number): THREE.DataTexture {
  const W = w / f, H = h / f, out = new Uint8Array(W * H * 2);
  const cont = new Map<number, number>();
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    cont.clear();
    let melhor = 0, max = 0;
    for (let j = 0; j < f; j++) for (let i = 0; i < f; i += 1) {
      const id = ids[(y * f + j) * w + x * f + i];
      const c = (cont.get(id) ?? 0) + 1; cont.set(id, c);
      if (c > max || (c === max && id !== 0 && melhor === 0)) { max = c; melhor = id; }
    }
    out[2 * (y * W + x)] = melhor >> 8; out[2 * (y * W + x) + 1] = melhor & 255;
  }
  const t = new THREE.DataTexture(out, W, H, THREE.RGFormat, THREE.UnsignedByteType);
  t.magFilter = t.minFilter = THREE.NearestFilter; t.generateMipmaps = false; t.needsUpdate = true;
  return t;
}

export class Cena {
  readonly cena = new THREE.Scene();
  readonly superficie: THREE.ShaderMaterial;
  readonly nuvens: THREE.ShaderMaterial;
  readonly atmosfera: THREE.ShaderMaterial;
  readonly planeta: THREE.Mesh;
  readonly malhaNuvens: THREE.Mesh;
  private estrelas: THREE.Points;
  private sol: THREE.Sprite;
  private compartilhados: Record<string, THREE.IUniform>;

  constructor(mundo: Mundo, territorio: Territorio, qualidade: number) {
    const t = mundo.tex;
    this.compartilhados = {
      uSol: { value: new THREE.Vector3(1, 0, 0) },
      uMensalA: { value: t.mensalA },
      uMesA: { value: 0 }, uMesB: { value: 1 }, uMesT: { value: 0 }, uDias: { value: 0 },
    };
    this.superficie = new THREE.ShaderMaterial({
      glslVersion: THREE.GLSL3,
      vertexShader: SUPERFICIE_VERT,
      fragmentShader: SUPERFICIE_FRAG,
      uniforms: {
        ...this.compartilhados,
        uAltura: { value: t.altura }, uAlturaTam: { value: new THREE.Vector2(mundo.alturaW, mundo.alturaH) },
        uCobertura: { value: t.cobertura }, uNdvi: { value: t.ndvi }, uMensalB: { value: t.mensalB }, uLuzes: { value: t.luzes },
        uProv0: { value: t.provincias }, uProv1: { value: reduzirProvincias(mundo.prov, mundo.provW, mundo.provH, 4) },
        uProv2: { value: reduzirProvincias(mundo.prov, mundo.provW, mundo.provH, 16) },
        uDono: { value: territorio.texDono }, uCorPais: { value: territorio.texCor },
        uExagero: { value: 25 }, uRelevoSombra: { value: 14 }, uTempoReal: { value: 0 }, uModo: { value: 0 },
        uFronteiras: { value: 1 }, uProvLinhas: { value: 1 }, uNuvensOn: { value: 1 },
        uTemNdvi: { value: mundo.ndvi ? 1 : 0 }, uTemCobertura: { value: mundo.cobertura ? 1 : 0 }, uAltCam: { value: 2 },
        uSelProv: { value: 0 }, uSelPais: { value: 0 }, uHoverProv: { value: 0 }, uHoverPais: { value: 0 },
      },
    });
    const seg = qualidade >= 2 ? 256 : qualidade === 1 ? 192 : 128;
    this.planeta = new THREE.Mesh(esferaCubo(seg), this.superficie);
    this.cena.add(this.planeta);

    this.nuvens = new THREE.ShaderMaterial({
      glslVersion: THREE.GLSL3, vertexShader: NUVENS_VERT, fragmentShader: NUVENS_FRAG,
      uniforms: { ...this.compartilhados, uOpacidade: { value: 1 } },
      transparent: true, depthWrite: false,
    });
    this.malhaNuvens = new THREE.Mesh(esferaCubo(64), this.nuvens);
    this.malhaNuvens.renderOrder = 1;
    this.cena.add(this.malhaNuvens);

    this.atmosfera = new THREE.ShaderMaterial({
      glslVersion: THREE.GLSL3, vertexShader: ATMOSFERA_VERT, fragmentShader: ATMOSFERA_FRAG,
      uniforms: { uSol: this.compartilhados.uSol, uRaioAtm: { value: 1.025 }, uRaioChao: { value: 1.0 }, uIntensidade: { value: 7 } },
      side: THREE.BackSide, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    });
    const atm = new THREE.Mesh(new THREE.SphereGeometry(1.025, 96, 64), this.atmosfera);
    atm.renderOrder = 2;
    this.cena.add(atm);

    // céu: estrelas com a Via Láctea na orientação galáctica (referencial fixo na Terra, simplificado)
    const n = 9000, p = new Float32Array(n * 3), c = new Float32Array(n * 3), s = new Float32Array(n);
    const pal = [[0.62, 0.72, 1], [0.85, 0.9, 1], [1, 1, 0.95], [1, 0.9, 0.7], [1, 0.72, 0.5]];
    const gal = new THREE.Vector3(...lonLatParaVetor(192.86, 27.13)), cen = new THREE.Vector3(...lonLatParaVetor(266.4, -28.94));
    const gy = new THREE.Vector3().crossVectors(gal, cen).normalize(), d = new THREE.Vector3();
    const gauss = () => (Math.random() + Math.random() + Math.random() - 1.5) * 2;
    for (let i = 0; i < n; i++) {
      if (Math.random() < 0.55) { const u = Math.random() * 2 - 1, a = Math.random() * Math.PI * 2, q = Math.sqrt(1 - u * u); d.set(q * Math.cos(a), u, q * Math.sin(a)); }
      else { const b = gauss() * 0.18, l = Math.random() * Math.PI * 2; d.copy(cen).multiplyScalar(Math.cos(b) * Math.cos(l)).addScaledVector(gy, Math.cos(b) * Math.sin(l)).addScaledVector(gal, Math.sin(b)); }
      d.normalize().multiplyScalar(3); // perto da câmera (dentro do plano distante), desenhado primeiro e sem profundidade
      p.set([d.x, d.y, d.z], i * 3);
      const k = pal[Math.floor(Math.random() ** 1.3 * 5)], br = 0.3 + 0.7 * Math.random() ** 2;
      c.set([k[0] * br, k[1] * br, k[2] * br], i * 3);
      s[i] = 1 + 3 * Math.random() ** 9;
    }
    const ge = new THREE.BufferGeometry();
    ge.setAttribute("position", new THREE.BufferAttribute(p, 3));
    ge.setAttribute("cor", new THREE.BufferAttribute(c, 3));
    ge.setAttribute("tam", new THREE.BufferAttribute(s, 1));
    this.estrelas = new THREE.Points(ge, new THREE.ShaderMaterial({
      vertexShader: ESTRELAS_VERT, fragmentShader: ESTRELAS_FRAG, uniforms: { uPR: { value: Math.min(2, devicePixelRatio) } },
      // passo opaco (desenhado antes do planeta, que cobre as estrelas); como transparente, seria desenhado
      // depois do planeta e, sem teste de profundidade, as estrelas apareceriam por cima dele
      transparent: false, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    }));
    this.estrelas.renderOrder = -1;
    this.estrelas.frustumCulled = false;
    this.cena.add(this.estrelas);

    // Sol: brilho em sprite (o disco real teria 0,53°)
    const cv = document.createElement("canvas");
    cv.width = cv.height = 256;
    const g = cv.getContext("2d")!, gr = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    gr.addColorStop(0, "#fff"); gr.addColorStop(0.05, "#fffbe8"); gr.addColorStop(0.1, "rgba(255,225,160,.6)");
    gr.addColorStop(0.35, "rgba(255,190,100,.12)"); gr.addColorStop(1, "rgba(255,170,60,0)");
    g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
    this.sol = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(cv), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
    this.sol.scale.setScalar(0.7);
    this.sol.renderOrder = 0;
    this.cena.add(this.sol);
  }

  set exagero(v: number) {
    this.superficie.uniforms.uExagero.value = v;
    this.malhaNuvens.scale.setScalar(1 + (3.5 / 6371) * v); // nuvens a ~3,5 km de altitude (com o mesmo exagero)
  }
  get exagero() { return this.superficie.uniforms.uExagero.value; }

  atualizar(sol: THREE.Vector3, meses: { a: number; b: number; t: number }, dias: number, tempoReal: number, camera: THREE.Camera, altCam: number) {
    this.compartilhados.uSol.value.copy(sol);
    this.compartilhados.uMesA.value = meses.a;
    this.compartilhados.uMesB.value = meses.b;
    this.compartilhados.uMesT.value = meses.t;
    this.compartilhados.uDias.value = dias;
    this.superficie.uniforms.uTempoReal.value = tempoReal;
    this.superficie.uniforms.uAltCam.value = altCam;
    this.estrelas.position.copy(camera.position);
    this.sol.position.copy(camera.position).addScaledVector(sol, 3.2);
    // o Sol some atrás do planeta (o sprite fica perto da câmera, então testamos a interseção à mão)
    const o = camera.position, b = o.dot(sol), c = o.lengthSq() - 1;
    this.sol.visible = !(b * b - c > 0 && -b - Math.sqrt(b * b - c) > 0);
    // nuvens somem suavemente quando a câmera chega muito perto (para ver o terreno)
    this.nuvens.uniforms.uOpacidade.value = THREE.MathUtils.smoothstep(altCam, 0.012, 0.05);
  }
}

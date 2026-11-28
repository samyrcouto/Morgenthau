// Câmera de jogo de estratégia: foco num ponto da superfície, zoom suave, inclina ao se aproximar,
// arrasto com inércia, teclado (WASD/setas, Q/E) e voo animado até um lugar.
import * as THREE from "three";
import { lonLatParaVetor, vetorParaLonLat } from "../core/geo";

export class CameraJogo {
  readonly camera: THREE.PerspectiveCamera;
  lon = -50; lat = -12;
  alt = 2.2;              // altitude em raios do planeta
  private alvoAlt = 2.2;
  private vLon = 0; private vLat = 0;
  private arrastando = false; private ult = { x: 0, y: 0 }; private movido = 0;
  private voo: { de: [number, number, number]; para: [number, number, number]; t0: number; dur: number } | null = null;
  private teclas = new Set<string>();
  /** Clique sem arrastar (para selecionar). */
  aoClicar: ((x: number, y: number) => void) | null = null;
  aoMover: ((x: number, y: number) => void) | null = null;
  min = 0.0035; max = 7;

  constructor(private el: HTMLElement) {
    this.camera = new THREE.PerspectiveCamera(36, el.clientWidth / el.clientHeight, 0.001, 200);
    el.addEventListener("pointerdown", (e) => {
      this.arrastando = true; this.movido = 0; this.ult = { x: e.clientX, y: e.clientY }; this.voo = null;
      el.setPointerCapture(e.pointerId); el.classList.add("arrastando");
    });
    el.addEventListener("pointermove", (e) => {
      if (!this.arrastando) { if (e.pointerType === "mouse") this.aoMover?.(e.clientX, e.clientY); return; }
      const dx = e.clientX - this.ult.x, dy = e.clientY - this.ult.y;
      this.ult = { x: e.clientX, y: e.clientY };
      this.movido += Math.abs(dx) + Math.abs(dy);
      const k = this.grausPorPixel();
      this.vLon = -dx * k / Math.max(0.2, Math.cos(this.lat * Math.PI / 180));
      this.vLat = dy * k;
      this.lon += this.vLon; this.lat = THREE.MathUtils.clamp(this.lat + this.vLat, -85, 85);
    });
    const soltar = (e: PointerEvent) => {
      if (!this.arrastando) return;
      this.arrastando = false; el.classList.remove("arrastando");
      if (this.movido < 5) { this.vLon = this.vLat = 0; this.aoClicar?.(e.clientX, e.clientY); }
    };
    el.addEventListener("pointerup", soltar);
    el.addEventListener("pointercancel", soltar);
    el.addEventListener("wheel", (e) => {
      e.preventDefault(); this.voo = null;
      this.alvoAlt = THREE.MathUtils.clamp(this.alvoAlt * Math.exp(e.deltaY * (e.deltaMode ? 0.05 : 0.0012)), this.min, this.max);
    }, { passive: false });
    el.addEventListener("dblclick", (e) => {
      const p = this.pontoNaTela(e.clientX, e.clientY);
      if (p) this.voarPara(p.lon, p.lat, Math.max(this.min, this.alt * 0.35));
    });
    addEventListener("keydown", (e) => { if (!(e.target instanceof HTMLInputElement)) this.teclas.add(e.key.toLowerCase()); });
    addEventListener("keyup", (e) => this.teclas.delete(e.key.toLowerCase()));
    addEventListener("blur", () => this.teclas.clear());
  }

  private grausPorPixel() { return (this.alt * 0.62 * 57.3) / this.el.clientHeight; }

  /** Inclinação da câmera: olha de cima quando longe e inclina para o horizonte quando perto. */
  private inclinacao() { return THREE.MathUtils.degToRad(52) * (1 - THREE.MathUtils.smoothstep(this.alt, 0.02, 0.55)); }

  /** Define a altitude na hora (sem animação). */
  definirAltitude(a: number) { this.alt = this.alvoAlt = Math.max(this.min, Math.min(this.max, a)); }

  voarPara(lon: number, lat: number, alt = this.alt) {
    let dl = lon - this.lon; dl = ((dl + 540) % 360) - 180;
    this.voo = { de: [this.lon, this.lat, this.alt], para: [this.lon + dl, lat, alt], t0: performance.now(), dur: 1600 };
  }

  pontoNaTela(x: number, y: number): { lon: number; lat: number } | null {
    const r = this.el.getBoundingClientRect();
    const ndc = new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    const ray = new THREE.Raycaster();
    ray.setFromCamera(ndc, this.camera);
    const o = ray.ray.origin, d = ray.ray.direction, b = o.dot(d), c = o.lengthSq() - 1, h = b * b - c;
    if (h < 0) return null;
    const p = o.clone().addScaledVector(d, -b - Math.sqrt(h));
    return vetorParaLonLat([p.x, p.y, p.z]);
  }

  atualizar(dt: number) {
    // teclado
    const k = this.grausPorPixel() * 600 * dt, t = this.teclas;
    if (t.has("a") || t.has("arrowleft")) this.lon -= k / Math.max(0.2, Math.cos(this.lat * Math.PI / 180));
    if (t.has("d") || t.has("arrowright")) this.lon += k / Math.max(0.2, Math.cos(this.lat * Math.PI / 180));
    if (t.has("w") || t.has("arrowup")) this.lat = Math.min(85, this.lat + k);
    if (t.has("s") || t.has("arrowdown")) this.lat = Math.max(-85, this.lat - k);
    if (t.has("q")) this.alvoAlt = Math.min(this.max, this.alvoAlt * Math.exp(dt * 1.8));
    if (t.has("e")) this.alvoAlt = Math.max(this.min, this.alvoAlt * Math.exp(-dt * 1.8));

    if (this.voo) {
      const u = Math.min(1, (performance.now() - this.voo.t0) / this.voo.dur), s = u * u * (3 - 2 * u);
      const [l0, a0, h0] = this.voo.de, [l1, a1, h1] = this.voo.para;
      // sobe no meio do caminho quando o trajeto é longo
      const arco = Math.min(1.2, Math.hypot(l1 - l0, a1 - a0) / 90) * Math.sin(Math.PI * s);
      this.lon = l0 + (l1 - l0) * s; this.lat = a0 + (a1 - a0) * s;
      this.alt = this.alvoAlt = h0 * Math.pow(h1 / h0, s) + arco * Math.max(h0, h1);
      if (u >= 1) { this.voo = null; this.alt = this.alvoAlt = h1; }
    } else {
      this.alt += (this.alvoAlt - this.alt) * Math.min(1, dt * 8);
      if (!this.arrastando) {
        this.lon += this.vLon; this.lat = THREE.MathUtils.clamp(this.lat + this.vLat, -85, 85);
        const f = Math.pow(0.02, dt); this.vLon *= f; this.vLat *= f;
      }
    }
    this.lon = ((this.lon + 540) % 360) - 180;

    const F = new THREE.Vector3(...lonLatParaVetor(this.lon, this.lat));
    const N = new THREE.Vector3(...lonLatParaVetor(this.lon, this.lat + 0.01)).sub(F).normalize();
    const inc = this.inclinacao();
    const dir = F.clone().multiplyScalar(Math.cos(inc)).addScaledVector(N, -Math.sin(inc));
    this.camera.position.copy(F).addScaledVector(dir, this.alt);
    this.camera.up.copy(N);
    this.camera.lookAt(F);
    this.camera.near = Math.max(0.0004, this.alt * 0.08);
    this.camera.far = this.alt + 4;
    this.camera.updateProjectionMatrix();
  }

  redimensionar(w: number, h: number) { this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); }
}

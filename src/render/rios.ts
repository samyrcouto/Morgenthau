// Rios do Natural Earth: linhas finas acompanhando o relevo; os maiores aparecem primeiro, os menores com o zoom.
import * as THREE from "three";
import type { Mundo } from "../dados/mundo";
import { lonLatParaVetor } from "../core/geo";

export class Rios {
  readonly grupo = new THREE.Group();
  private camadas: { obj: THREE.LineSegments; max: number }[] = [];
  private mat = new THREE.LineBasicMaterial({ color: 0x5aa7d6, transparent: true, opacity: 0.75, depthWrite: false });

  constructor(private mundo: Mundo, exagero: number) {
    // agrupa por importância (scalerank): 0–3 sempre, 4–6 regionais, 7+ só de perto
    const grupos: [number, number, number][] = [[0, 3, 7], [4, 6, 0.6], [7, 99, 0.15]];
    for (const [a, b, max] of grupos) {
      const g = new THREE.BufferGeometry();
      const obj = new THREE.LineSegments(g, this.mat);
      obj.renderOrder = 0;
      obj.userData = { a, b };
      this.camadas.push({ obj, max });
      this.grupo.add(obj);
    }
    this.recalcular(exagero);
  }

  /** Recalcula as alturas quando o exagero do relevo muda (o rio precisa ficar sobre o terreno). */
  recalcular(exagero: number) {
    for (const c of this.camadas) {
      const { a, b } = c.obj.userData as { a: number; b: number };
      const pos: number[] = [];
      for (const r of this.mundo.rios) {
        if (r.r < a || r.r > b) continue;
        let ant: number[] | null = null;
        for (const [lon, lat] of r.c) {
          const h = Math.max(0, this.mundo.alturaEm(lon, lat));
          const v = lonLatParaVetor(lon, lat), k = 1 + (h / 6371000) * exagero + 0.00025;
          const p = [v[0] * k, v[1] * k, v[2] * k];
          if (ant) pos.push(...ant, ...p);
          ant = p;
        }
      }
      c.obj.geometry.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      c.obj.geometry.computeBoundingSphere();
    }
  }

  atualizar(alt: number, visivel: boolean) {
    for (const c of this.camadas) c.obj.visible = visivel && alt < c.max;
    this.mat.opacity = 0.35 + 0.45 * (1 - THREE.MathUtils.smoothstep(alt, 0.05, 1.5));
  }
}

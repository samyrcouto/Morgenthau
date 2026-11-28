import "cesium/Build/Cesium/Widgets/widgets.css";
import "./styles.css";
import * as Cesium from "cesium";
import type { Topology } from "topojson-specification";
import { buildCountryDB, type Country, type CountryDB } from "./geo/countries";
import { HDBorders } from "./geo/hd";
import { linkGroups, type Located } from "./geo/link";
import { createGlobe, hasIon, OFFLINE, type BaseImagery } from "./globe/viewer";
import { VectorOverlay } from "./globe/overlay";
import { astro } from "./globe/astro";
import { INDICATORS, wbCountry, wbIndicator } from "./data/worldbank";
import { dms, esc, flag, fmt, distance } from "./ui/format";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const row = (k: string, v: string) => `<div class="r"><span>${k}</span><b>${v}</b></div>`;

const g = createGlobe($("globe"));
const { viewer } = g;
const { scene, camera } = viewer;

// ---------------- dados dos países ----------------
async function loadCountries(): Promise<CountryDB> {
  const r = await fetch(new URL("./data/countries.topo.json", document.baseURI));
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return buildCountryDB((await r.json()) as Topology);
}

function hideLoading() {
  const l = $("load");
  l.style.opacity = "0";
  setTimeout(() => l.remove(), 900);
}

// ---------------- posição do cursor no globo ----------------
function pickCarto(pos: Cesium.Cartesian2): Cesium.Cartographic | null {
  const ray = camera.getPickRay(pos);
  const p = (ray && scene.globe.pick(ray, scene)) || camera.pickEllipsoid(pos, scene.globe.ellipsoid);
  return p ? Cesium.Cartographic.fromCartesian(p) : null;
}

loadCountries()
  .then((db) => start(db))
  .catch((e) => {
    console.error("Falha ao iniciar:", e instanceof Error ? e.stack ?? e.message : e);
    $("status").textContent = "Não foi possível carregar os países.";
    hideLoading();
  });

function start(db: CountryDB) {
  const overlay = new VectorOverlay(viewer, db);
  // acesso pelo console do navegador (depuração): morgenthau.viewer, morgenthau.db
  (window as unknown as { morgenthau: unknown }).morgenthau = { viewer, db, Cesium };
  const status = `${db.countries.length} países e territórios · clique no globo ou busque`;
  $("status").textContent = status;
  hideLoading();

  // ---------------- fronteiras de alta resolução (carregadas por ladrilho) ----------------
  let link: ReturnType<typeof linkGroups> | null = null;
  const getJSON = async (f: string) => {
    const r = await fetch(new URL(`./data/hd/${f}`, document.baseURI));
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  };
  // no preview os ladrilhos vêm agrupados em blocos N×N (scripts/pack-hd.mjs)
  const PACK = Number(import.meta.env.VITE_HD_PACK || 0), packs = new Map<string, Promise<Record<string, unknown>>>();
  const loadHD = (f: string): Promise<unknown> => {
    const m = /^c_(\d+)_(\d+)\.json$/.exec(f);
    if (!PACK || !m) return getJSON(f);
    const k = `p_${Math.floor(+m[1] / PACK)}_${Math.floor(+m[2] / PACK)}.json`;
    if (!packs.has(k)) packs.set(k, getJSON(k).catch((e) => { packs.delete(k); throw e; }));
    return packs.get(k)!.then((p) => p[f]);
  };
  HDBorders.open(loadHD).then((hd) => {
    link = linkGroups(db, hd);
    overlay.setHD(link);
    Object.assign((window as unknown as { morgenthau: object }).morgenthau, { link });
    $("status").textContent = `${status} · alta resolução ativa (±${hd.toleranceM} m)`;
  }).catch((e) => console.warn("Alta resolução indisponível:", e));

  /** País no ponto: alta resolução quando disponível, senão Natural Earth. */
  async function locate(lon: number, lat: number): Promise<Located> {
    if (link) try { return link.resolve(await link.hd.locate(lon, lat), lon, lat); } catch { /* usa NE */ }
    return { country: db.find(lon, lat) };
  }
  function locateNow(lon: number, lat: number): Located {
    const g = link?.hd.locateLoaded(lon, lat);
    return link && g !== undefined ? link.resolve(g, lon, lat) : { country: db.find(lon, lat) };
  }

  // ---------------- nomes dos países ----------------
  const labels = scene.primitives.add(new Cesium.LabelCollection({ scene })) as Cesium.LabelCollection;
  for (const c of db.countries) {
    const far = Math.max(4e5, Math.sqrt(c.areaKm2) * 5000);
    labels.add({
      position: Cesium.Cartesian3.fromDegrees(c.label[0], c.label[1]),
      text: c.name,
      font: "600 13px system-ui, sans-serif",
      fillColor: Cesium.Color.WHITE,
      outlineColor: Cesium.Color.BLACK.withAlpha(0.8),
      outlineWidth: 3,
      style: Cesium.LabelStyle.FILL_AND_OUTLINE,
      horizontalOrigin: Cesium.HorizontalOrigin.CENTER,
      verticalOrigin: Cesium.VerticalOrigin.CENTER,
      distanceDisplayCondition: new Cesium.DistanceDisplayCondition(0, far),
      scaleByDistance: new Cesium.NearFarScalar(2e5, 1.1, 1.5e7, 0.75),
      heightReference: Cesium.HeightReference.CLAMP_TO_GROUND,
    });
  }

  // ---------------- seleção de país ----------------
  let token = 0;
  function select(c: Country | null, where?: { lat: number; lon: number }, fly = false, disputed?: string) {
    overlay.set({ selected: c });
    const card = $("card"), pos = where ? `${fmt(where.lat, 4)}°, ${fmt(where.lon, 4)}°` : "";
    const t = ++token;
    if (!c) {
      card.innerHTML = disputed ? `<div class="nm">⚠ Área disputada</div><div class="mut">${esc(disputed)} · ${pos}</div>` : pos ? `<div class="mut sec">Oceano ou área sem país · ${pos}</div>` : "";
      return;
    }
    if (fly) {
      const [w, s, e, n] = c.mainBox, pad = Math.max(0.05, Math.min(e - w, n - s) * 0.15);
      camera.flyTo({ destination: Cesium.Rectangle.fromDegrees(w - pad, s - pad, e + pad, n + pad), duration: 1.8 });
    }
    const meta: [string, string][] = [["Capital", "…"], ["Região", "…"], ["Renda", "…"]];
    const vals = INDICATORS.map(() => '<span class="mut">…</span>');
    let fl = flag(c.iso2);
    const draw = () => {
      if (t !== token) return;
      card.innerHTML =
        `<div class="nm">${fl} ${esc(c.name)}</div>` +
        `<div class="mut">${c.iso3 ?? c.id}${c.props.TYPE ? " · " + esc(c.props.TYPE) : ""}${pos ? " · " + pos : ""}</div>` +
        (disputed ? `<div class="sec warn">⚠ Área disputada: ${esc(disputed)}</div>` : "") +
        `<div class="sec">${row("Continente", esc(c.props.CONTINENT ?? "—"))}${row("Sub-região", esc(c.props.SUBREGION ?? "—"))}` +
        `${row("Área (geodésica, calculada)", fmt(c.areaKm2 / 1000, 1) + " mil km²")}</div>` +
        (c.iso3
          ? `<div class="sec">${meta.map(([k, v]) => row(k, v)).join("")}${INDICATORS.map((d, i) => row(d.label, vals[i])).join("")}</div>` +
            `<div class="mut sec">Indicadores: Banco Mundial</div>`
          : `<div class="mut sec">Sem código ISO: indicadores indisponíveis.</div>`);
    };
    draw();
    if (!c.iso3) return;
    if (OFFLINE) { // o preview não acessa a internet: indicadores só na versão completa
      meta.forEach((m) => (m[1] = '<span class="mut">—</span>'));
      vals.fill('<span class="mut">versão completa</span>');
      draw();
      return;
    }
    wbCountry(c.iso3).then((info) => {
      if (info) {
        meta[0][1] = esc(info.capitalCity); meta[1][1] = esc(info.region); meta[2][1] = esc(info.incomeLevel);
        fl = fl || flag(info.iso2);
      } else meta.forEach((m) => (m[1] = info === null ? "—" : '<span class="mut">indisponível</span>'));
      draw();
    });
    INDICATORS.forEach((d, i) =>
      wbIndicator(c.iso3!, d.code).then((v) => {
        if (v === undefined) vals[i] = '<span class="mut">indisponível</span>';
        else if (v === null) vals[i] = '<span class="mut">sem dado</span>';
        else { const x = v.value / d.div; vals[i] = `${fmt(x, x < 100 ? 1 : 0)}${d.unit} <small class="mut">${v.date}</small>`; }
        draw();
      }),
    );
  }

  // ---------------- busca ----------------
  const q = $<HTMLInputElement>("q"), sugg = $<HTMLUListElement>("sugg");
  let results: Country[] = [], active = 0;
  const renderSugg = () => {
    sugg.hidden = !results.length;
    sugg.innerHTML = results.map((c, i) =>
      `<li role="option" data-i="${i}" aria-selected="${i === active}">${flag(c.iso2)} ${esc(c.name)} <small>${c.iso3 ?? c.id}</small></li>`).join("");
  };
  const choose = (c?: Country) => { if (!c) return; select(c, undefined, true); q.value = ""; results = []; renderSugg(); q.blur(); };
  q.addEventListener("input", () => { results = db.search(q.value).slice(0, 8); active = 0; renderSugg(); });
  q.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { active = Math.min(results.length - 1, active + 1); renderSugg(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { active = Math.max(0, active - 1); renderSugg(); e.preventDefault(); }
    else if (e.key === "Enter") choose(results[active]);
    else if (e.key === "Escape") { results = []; renderSugg(); q.blur(); }
  });
  sugg.addEventListener("mousedown", (e) => {
    const li = (e.target as HTMLElement).closest("li");
    if (li) { e.preventDefault(); choose(results[+li.dataset.i!]); }
  });
  q.addEventListener("blur", () => setTimeout(() => { results = []; renderSugg(); }, 150));

  // ---------------- medição geodésica (WGS84, Vincenty/Karney via EllipsoidGeodesic) ----------------
  let measuring = false;
  const pts: Cesium.Cartographic[] = [];
  const mEntities: Cesium.Entity[] = [];
  const geodesic = new Cesium.EllipsoidGeodesic();
  function redrawMeasure() {
    mEntities.forEach((e) => viewer.entities.remove(e));
    mEntities.length = 0;
    let total = 0, lastHeading = 0;
    for (let i = 1; i < pts.length; i++) {
      geodesic.setEndPoints(pts[i - 1], pts[i]);
      total += geodesic.surfaceDistance;
      lastHeading = Cesium.Math.toDegrees(geodesic.startHeading);
    }
    const positions = pts.map((p) => Cesium.Cartographic.toCartesian(p));
    positions.forEach((p) => mEntities.push(viewer.entities.add({ position: p, point: { pixelSize: 8, color: Cesium.Color.fromCssColorString("#ffd24a"), outlineColor: Cesium.Color.BLACK, outlineWidth: 1, disableDepthTestDistance: Number.POSITIVE_INFINITY, heightReference: Cesium.HeightReference.CLAMP_TO_GROUND } })));
    if (positions.length > 1)
      mEntities.push(viewer.entities.add({ polyline: { positions, width: 3, arcType: Cesium.ArcType.GEODESIC, clampToGround: true, material: Cesium.Color.fromCssColorString("#ffd24a") } }));
    $("measure").innerHTML = !measuring ? "" : pts.length < 2
      ? "Clique no globo para marcar pontos. <kbd>Esc</kbd> limpa."
      : row("Distância geodésica", distance(total)) + (pts.length === 2 ? row("Azimute inicial", fmt((lastHeading + 360) % 360, 2) + "°") : "") + row("Pontos", String(pts.length));
  }
  const tMeasure = $("tMeasure");
  tMeasure.onclick = () => { measuring = !measuring; tMeasure.className = measuring ? "on" : ""; if (!measuring) pts.length = 0; redrawMeasure(); };

  // ---------------- mouse ----------------
  const handler = new Cesium.ScreenSpaceEventHandler(scene.canvas);
  let clickSeq = 0;
  handler.setInputAction((e: { position: Cesium.Cartesian2 }) => {
    const c = pickCarto(e.position);
    if (!c) return;
    if (measuring) { pts.push(c); redrawMeasure(); return; }
    const lon = Cesium.Math.toDegrees(c.longitude), lat = Cesium.Math.toDegrees(c.latitude);
    const t = ++clickSeq;
    locate(lon, lat).then((r) => { if (t === clickSeq) select(r.country, { lat, lon }, false, r.disputed); });
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK);

  const tip = $("tip");
  let cursor: { lat: number; lon: number; h?: number } | null = null, lastMove = 0;
  handler.setInputAction((e: { endPosition: Cesium.Cartesian2 }) => {
    const now = performance.now();
    if (now - lastMove < 50) return;
    lastMove = now;
    const c = pickCarto(e.endPosition);
    if (!c) { cursor = null; tip.style.display = "none"; return; }
    const lon = Cesium.Math.toDegrees(c.longitude), lat = Cesium.Math.toDegrees(c.latitude);
    cursor = { lat, lon, h: scene.globe.getHeight(c) };
    const r = locateNow(lon, lat), f = r.country;
    if ((f || r.disputed) && !measuring) {
      tip.textContent = r.disputed ? `${f ? f.name + " · " : ""}⚠ ${r.disputed}` : f!.name;
      tip.style.display = "block";
      tip.style.transform = `translate(${e.endPosition.x + 14}px, ${e.endPosition.y + 12}px)`;
    } else tip.style.display = "none";
  }, Cesium.ScreenSpaceEventType.MOUSE_MOVE);
  scene.canvas.addEventListener("mouseleave", () => { tip.style.display = "none"; cursor = null; });

  addEventListener("keydown", (e) => {
    if ((e.target as HTMLElement).tagName === "INPUT") return;
    if (e.key === "Escape") { if (measuring && pts.length) { pts.length = 0; redrawMeasure(); } else select(null); }
  });

  // ---------------- tempo ----------------
  const clock = viewer.clock, SPEEDS = [-3600, 1, 60, 600, 3600, 86400];
  const speeds = $("speeds");
  const renderSpeeds = () => {
    speeds.innerHTML = SPEEDS.map((v) => `<button data-v="${v}" class="${clock.multiplier === v ? "on" : ""}">${v === 1 ? "tempo real" : v < 0 ? `◀ ${fmt(-v)}×` : `${fmt(v)}×`}</button>`).join("");
  };
  speeds.addEventListener("click", (e) => {
    const b = (e.target as HTMLElement).closest("button");
    if (b) { clock.multiplier = +b.dataset.v!; clock.shouldAnimate = true; renderSpeeds(); syncPause(); }
  });
  const pause = $("pause");
  const syncPause = () => { pause.textContent = clock.shouldAnimate ? "⏸ Pausar" : "▶ Continuar"; pause.className = clock.shouldAnimate ? "" : "on"; };
  pause.onclick = () => { clock.shouldAnimate = !clock.shouldAnimate; syncPause(); };
  $("now").onclick = () => { clock.currentTime = Cesium.JulianDate.now(); clock.multiplier = 1; clock.shouldAnimate = true; renderSpeeds(); syncPause(); };
  renderSpeeds();

  // ---------------- imagem base ----------------
  const BASES: [BaseImagery, string, boolean][] = OFFLINE
    ? [["natural", "Natural Earth II", true], ["esri", "Esri (alta resolução)", false], ["blackmarble", "NASA Black Marble (noite)", false]]
    : [["esri", "Esri (alta resolução)", true], ["blackmarble", "NASA Black Marble (noite)", true], ["bing", "Bing (ion)", hasIon]];
  let base: BaseImagery = OFFLINE ? "natural" : "esri";
  const bases = $("bases");
  const renderBases = () => {
    bases.innerHTML = BASES.map(([k, l, ok]) => `<button data-k="${k}" class="${k === base ? "on" : ""}" ${ok ? "" : `disabled title="${OFFLINE ? "Só na versão completa (o preview não acessa a internet)" : "Requer token do Cesium ion"}"`}>${l}</button>`).join("");
  };
  bases.addEventListener("click", (e) => {
    const b = (e.target as HTMLButtonElement).closest("button");
    if (b && !b.disabled && b.dataset.k !== base) { base = b.dataset.k as BaseImagery; g.setBase(base); renderBases(); }
  });
  renderBases();

  // ---------------- camadas ----------------
  const toggle = (id: string, init: boolean, fn: (v: boolean) => void) => {
    let v = init;
    const b = $<HTMLButtonElement>(id);
    b.className = v ? "on" : "";
    b.onclick = () => { v = !v; b.className = v ? "on" : ""; fn(v); };
    return b;
  };
  toggle("tBorders", true, (v) => overlay.set({ borders: v }));
  toggle("tCoasts", false, (v) => overlay.set({ coasts: v }));
  toggle("tPolitical", false, (v) => overlay.set({ political: v }));
  toggle("tGrid", false, (v) => overlay.set({ graticule: v }));
  toggle("tLabels", true, (v) => (labels.show = v));
  const tNight = toggle("tNight", !OFFLINE, (v) => g.setNightLights(v));
  if (OFFLINE) { tNight.disabled = true; tNight.title = "Só na versão completa (o preview não acessa a internet)"; }
  toggle("tInertial", false, (v) => g.setInertial(v));
  const tTerrain = toggle("tTerrain", false, (v) => g.setTerrain(v));
  if (!hasIon) { tTerrain.disabled = true; tTerrain.title = "Defina VITE_CESIUM_ION_TOKEN no .env para ativar o relevo mundial"; }

  if (innerWidth < 760) ($("panel") as HTMLDetailsElement).open = false;

  // ---------------- painel de informações (4x por segundo) ----------------
  const info = $("info");
  setInterval(() => {
    const time = clock.currentTime, d = Cesium.JulianDate.toDate(time), a = astro(time);
    const camH = camera.positionCartographic.height;
    info.innerHTML =
      row("Data (UTC)", d.toISOString().replace("T", " ").slice(0, 19)) +
      row("Hora local", d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "medium" })) +
      row("Ponto subsolar", `${fmt(a.subsolar.lat, 2)}°, ${fmt(a.subsolar.lon, 2)}°`) +
      row("Lua", `${a.moonPhase} · ${fmt(a.moonIllum * 100, 0)}%`) +
      row("Distância da Lua", `${fmt(a.moonDistanceKm, 0)} km`) +
      row("Altitude da câmera", distance(camH)) +
      (cursor
        ? row("Cursor", `${dms(cursor.lat, "N", "S")}<br>${dms(cursor.lon, "L", "O")}`) +
          (cursor.h !== undefined && hasIon ? row("Altitude do solo", distance(cursor.h)) : "")
        : row("Cursor", '<span class="mut">fora do globo</span>'));
  }, 250);
}

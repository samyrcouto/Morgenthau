// Criação do globo: elipsoide WGS84 1:1, imagens de satélite, luzes noturnas,
// iluminação solar real, Sol e Lua nas posições de efeméride (Cesium).
import * as Cesium from "cesium";
import { astro } from "./astro";

export type BaseImagery = "esri" | "blackmarble" | "bing" | "natural";

/** Build autocontido (preview): nada é buscado fora do próprio site. */
export const OFFLINE = import.meta.env.VITE_OFFLINE === "1";

const ION_TOKEN = (import.meta.env.VITE_CESIUM_ION_TOKEN as string | undefined)?.trim() || "";
export const hasIon = !!ION_TOKEN;
if (hasIon) Cesium.Ion.defaultAccessToken = ION_TOKEN;

function esri() {
  return new Cesium.UrlTemplateImageryProvider({
    url: "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    maximumLevel: 19,
    credit: new Cesium.Credit("Imagens: Esri, Maxar, Earthstar Geographics e comunidade GIS"),
  });
}
function naturalEarthII() {
  // imagens Natural Earth II que vêm junto com o Cesium (funcionam sem internet)
  return Cesium.ImageryLayer.fromProviderAsync(
    Cesium.TileMapServiceImageryProvider.fromUrl(Cesium.buildModuleUrl("Assets/Textures/NaturalEarthII")),
    {},
  );
}
function nasaBlackMarble() {
  return new Cesium.UrlTemplateImageryProvider({
    url: "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/VIIRS_Black_Marble/default/2016-01-01/GoogleMapsCompatible_Level8/{z}/{y}/{x}.png",
    maximumLevel: 8,
    credit: new Cesium.Credit("Imagens noturnas: NASA Black Marble (GIBS)"),
  });
}

export interface Globe {
  viewer: Cesium.Viewer;
  setBase(b: BaseImagery): void;
  setNightLights(on: boolean): void;
  setInertial(on: boolean): void;
  setTerrain(on: boolean): void;
}

export function createGlobe(container: HTMLElement): Globe {
  const viewer = new Cesium.Viewer(container, {
    baseLayer: OFFLINE ? naturalEarthII() : new Cesium.ImageryLayer(esri(), {}),
    baseLayerPicker: false,
    geocoder: false,
    homeButton: true,
    sceneModePicker: false,
    navigationHelpButton: false,
    fullscreenButton: true,
    infoBox: false,
    selectionIndicator: false,
    animation: true,
    timeline: true,
    shouldAnimate: true,
    msaaSamples: 4,
  });
  const { scene, clock } = viewer;
  const globe = scene.globe;

  // Terra 1:1: o elipsoide padrão do Cesium já é o WGS84 (a = 6 378 137 m, f = 1/298,257223563)
  globe.enableLighting = true; // dia/noite pela posição real do Sol
  globe.dynamicAtmosphereLighting = true;
  globe.dynamicAtmosphereLightingFromSun = true;
  globe.showGroundAtmosphere = true;
  // dia e noite reais vistos do espaço; perto do solo (< 6 000 km) tudo fica iluminado para enxergar o terreno
  globe.lightingFadeOutDistance = 6e6;
  globe.lightingFadeInDistance = 1.2e7;
  globe.nightFadeOutDistance = 6e6;
  globe.nightFadeInDistance = 1.2e7;
  globe.maximumScreenSpaceError = 1.5; // mais nitidez nas imagens
  globe.tileCacheSize = 400;
  if (scene.skyAtmosphere) scene.skyAtmosphere.show = true;
  scene.fog.enabled = true;
  if (scene.sun) scene.sun.show = true;
  if (scene.moon) scene.moon.show = true;
  scene.screenSpaceCameraController.minimumZoomDistance = 2; // até 2 m do solo
  scene.screenSpaceCameraController.maximumZoomDistance = 2.0e9; // além da órbita lunar
  (viewer.cesiumWidget.creditContainer as HTMLElement).classList.add("credits");

  clock.currentTime = Cesium.JulianDate.now();
  clock.multiplier = 1;
  clock.clockRange = Cesium.ClockRange.UNBOUNDED;
  const start = Cesium.JulianDate.addDays(clock.currentTime, -1, new Cesium.JulianDate());
  viewer.timeline.zoomTo(start, Cesium.JulianDate.addDays(clock.currentTime, 2, new Cesium.JulianDate()));

  // vista inicial: o lado iluminado da Terra (sobre o ponto subsolar, puxado para os continentes), a 22 000 km
  const sub = astro(clock.currentTime).subsolar;
  viewer.camera.setView({ destination: Cesium.Cartesian3.fromDegrees(sub.lon, Math.max(-10, Math.min(25, sub.lat + 20)), 2.2e7) });
  viewer.homeButton.viewModel.command.beforeExecute.addEventListener((e) => {
    e.cancel = true;
    const s = astro(clock.currentTime).subsolar;
    viewer.camera.flyTo({ destination: Cesium.Cartesian3.fromDegrees(s.lon, Math.max(-10, Math.min(25, s.lat + 20)), 2.2e7) });
  });

  // luzes das cidades: aparecem só no lado noturno
  let night: Cesium.ImageryLayer | null = null;
  function setNightLights(on: boolean) {
    if (on && !night) {
      night = new Cesium.ImageryLayer(nasaBlackMarble(), { dayAlpha: 0, nightAlpha: 1, brightness: 1.6 });
      viewer.imageryLayers.add(night, 1);
    } else if (!on && night) {
      viewer.imageryLayers.remove(night, true);
      night = null;
    }
  }
  if (!OFFLINE) setNightLights(true);

  function setBase(b: BaseImagery) {
    const layers = viewer.imageryLayers;
    const old = layers.get(0);
    let layer: Cesium.ImageryLayer;
    if (b === "natural") layer = naturalEarthII();
    else if (b === "bing" && hasIon) layer = Cesium.ImageryLayer.fromProviderAsync(Cesium.IonImageryProvider.fromAssetId(2), {});
    else if (b === "blackmarble") layer = new Cesium.ImageryLayer(nasaBlackMarble(), { brightness: 1.4 });
    else layer = new Cesium.ImageryLayer(esri(), {});
    // Black Marble já é a Terra inteira à noite: sem sombreamento solar, as luzes aparecem no globo todo
    // (com a iluminação desligada, a camada de luzes noturnas, que só aparece no lado escuro, some sozinha)
    const night = b === "blackmarble";
    globe.enableLighting = !night;
    // oceanos pretos como na imagem original: sem névoa azul e com fundo preto (esconde a emenda em 180°)
    globe.showGroundAtmosphere = !night;
    globe.baseColor = night ? Cesium.Color.BLACK : Cesium.Color.BLUE;
    layers.add(layer, 0);
    layers.remove(old, true);
  }

  async function setTerrain(on: boolean) {
    if (on && hasIon) {
      scene.setTerrain(Cesium.Terrain.fromWorldTerrain({ requestWaterMask: true, requestVertexNormals: true }));
    } else {
      scene.terrainProvider = new Cesium.EllipsoidTerrainProvider();
    }
  }

  // referencial inercial (ICRF): a câmera fica parada em relação às estrelas e a Terra gira por baixo
  let inertial = false;
  Cesium.Transforms.preloadIcrfFixed(new Cesium.TimeInterval({
    start: Cesium.JulianDate.addDays(clock.currentTime, -365, new Cesium.JulianDate()),
    stop: Cesium.JulianDate.addDays(clock.currentTime, 365, new Cesium.JulianDate()),
  })).catch(() => undefined);
  scene.postUpdate.addEventListener((sc, time) => {
    if (!inertial || sc.mode !== Cesium.SceneMode.SCENE3D) return;
    const m = Cesium.Transforms.computeIcrfToFixedMatrix(time) ?? Cesium.Transforms.computeTemeToPseudoFixedMatrix(time);
    const offset = Cesium.Cartesian3.clone(viewer.camera.position);
    viewer.camera.lookAtTransform(Cesium.Matrix4.fromRotationTranslation(m), offset);
  });
  function setInertial(on: boolean) {
    inertial = on;
    if (!on) viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
  }

  return { viewer, setBase, setNightLights, setInertial, setTerrain };
}

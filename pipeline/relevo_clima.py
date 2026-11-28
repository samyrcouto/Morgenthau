#!/usr/bin/env python3
"""Relevo e clima do Morgenthau: baixa as fontes oficiais e grava os rasters do jogo.

Arquivos gerados (formatos em docs/DADOS.md):
  public/assets/relevo/altitude.png          4096×2048 RGB  h = (R*256 + G) * 0,5 - 12000; B = máscara de água
  public/assets/clima/temperatura_mensal.png atlas 4×3, célula 1440×720, t = b/2 - 60 (255 = oceano)
  public/assets/clima/chuva_mensal.png       atlas 4×3, célula 1440×720, p = (b/5)² (255 = oceano)
  public/assets/clima/koppen.png             1440×720, classes Köppen-Geiger 1–30 (0 = oceano)
  pipeline/fontes/relevo_clima.json          fontes e processos, no formato do fontes.json

Fontes (todas de uso livre):
  Relevo: NOAA ETOPO 2022 60″ "surface" (inclui o fundo do mar); máscara de água do
  Natural Earth 10m (land, antarctic_ice_shelves_polys, lakes).
  Clima: climatologia 2014–2023 do NASA GLDAS-2.1 Noah (temperatura do ar e taxa de precipitação),
  lida das imagens mensais do NASA GIBS e decodificada pela paleta oficial de cada camada.
  Onde o GLDAS não tem dado (Antártida, plataformas de gelo, ilhotas) entra o NASA MERRA-2, também via GIBS.
  O MERRA-2 (precipitação corrigida) também detalha os meses secos que o GLDAS só informa como "< 1e-5".
  Köppen-Geiger pelas regras de Beck et al. (2018).

Uso (a partir da raiz do repositório):
  /home/user/.venv-morg/bin/python -I pipeline/relevo_clima.py                 # tudo
  /home/user/.venv-morg/bin/python -I pipeline/relevo_clima.py --etapas clima  # só clima e Köppen
  /home/user/.venv-morg/bin/python -I pipeline/relevo_clima.py --etapas relevo clima --verificar  # gera e confere
  /home/user/.venv-morg/bin/python -I pipeline/relevo_clima.py --verificar     # só confere os PNGs já gravados
  /home/user/.venv-morg/bin/python -I pipeline/relevo_clima.py --previews DIR  # só imagens coloridas de conferência

Os downloads ficam em cache em .cache/pipeline/relevo_clima/ (não versionado); rodar de novo reaproveita o cache.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import math
import struct
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import numpy as np
import requests
from PIL import Image
from scipy import sparse

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache" / "pipeline" / "relevo_clima"
ASSETS = RAIZ / "public" / "assets"
FONTES_JSON = RAIZ / "pipeline" / "fontes" / "relevo_clima.json"

URL_ETOPO = (
    "https://www.ngdc.noaa.gov/thredds/fileServer/global/ETOPO2022/60s/"
    "60s_surface_elev_netcdf/ETOPO_2022_v1_60s_N90W180_surface.nc"
)
URL_NE = "https://naciscdn.org/naturalearth/10m/physical/{nome}.zip"
NE_TERRA = ["ne_10m_land", "ne_10m_antarctic_ice_shelves_polys"]  # B = 255
NE_LAGOS = ["ne_10m_lakes"]                                       # B = 128 (por cima da terra)

# NASA GIBS (WMS em EPSG:4326) e paletas oficiais das camadas.
GIBS_WMS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
GIBS_PALETA = "https://gibs.earthdata.nasa.gov/colormaps/v1.3/{camada}.xml"
# O GIBS guarda as camadas mensais do GLDAS e do MERRA-2 numa grade efetiva de 1024×512
# (0,3515625°; nível 0 da matriz "2km"), não na 0,25° nativa do GLDAS. Pedimos exatamente essa
# grade, para que cada pixel seja uma célula armazenada (sem amostragem repetida), e depois
# reamostramos para 1440×720 por média de área.
GIBS_W, GIBS_H = 1024, 512
CAMADA_T_GLDAS = "GLDAS_Near_Surface_Air_Temperature_Monthly"       # K
CAMADA_P_GLDAS = "GLDAS_Surface_Total_Precipitation_Rate_Monthly"   # kg m⁻² s⁻¹
CAMADA_T_MERRA = "MERRA2_2m_Air_Temperature_Monthly"                # K
CAMADA_P_MERRA = "MERRA2_Precipitation_Bias_Corrected_Monthly"      # kg m⁻² s⁻¹
ANOS_CLIMATOLOGIA = range(2014, 2024)  # 10 anos completos: 2014–2023

# Dimensões do contrato (docs/DADOS.md).
ALT_W, ALT_H = 4096, 2048
CLIMA_W, CLIMA_H = 1440, 720

# Máscara de água no canal B da altitude.
B_OCEANO, B_LAGO, B_TERRA = 0, 128, 255

# Amostras por eixo dentro de cada pixel ao rasterizar a máscara (4 → 16 amostras por pixel).
SOBREAMOSTRAGEM_MASCARA = 4

# Clima: fração mínima da área do pixel coberta pelo GLDAS para ele valer como terra.
FRACAO_MINIMA_CLIMA = 0.5

NOMES_KOPPEN = [
    None, "Af", "Am", "Aw", "BWh", "BWk", "BSh", "BSk", "Csa", "Csb", "Csc", "Cwa", "Cwb", "Cwc",
    "Cfa", "Cfb", "Cfc", "Dsa", "Dsb", "Dsc", "Dsd", "Dwa", "Dwb", "Dwc", "Dwd", "Dfa", "Dfb",
    "Dfc", "Dfd", "ET", "EF",
]


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------------------------------------------------------------------------------------------
# Downloads com cache
# ---------------------------------------------------------------------------------------------

def baixar(url: str, destino: Path | None = None, params: dict | None = None,
           tipo_esperado: str | None = None) -> Path:
    """Baixa `url` para o cache (uma vez). Grava em `.parcial` e só renomeia quando completo."""
    destino = destino or CACHE / url.rsplit("/", 1)[1]
    if destino.exists() and destino.stat().st_size > 0:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".parcial")
    for tentativa in range(4):
        try:
            with requests.get(url, params=params, stream=True, timeout=(30, 600)) as r:
                r.raise_for_status()
                tipo = r.headers.get("content-type", "")
                if tipo_esperado and not tipo.startswith(tipo_esperado):
                    raise RuntimeError(f"{r.url} devolveu {tipo}: {r.content[:300]!r}")
                total = int(r.headers.get("content-length") or 0)
                with open(parcial, "wb") as f:
                    for bloco in r.iter_content(1 << 20):
                        f.write(bloco)
            tamanho = parcial.stat().st_size
            if total and tamanho != total:
                raise RuntimeError(f"download incompleto de {url}: {tamanho} de {total} bytes")
            break
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as erro:
            # Erros 4xx não se resolvem tentando de novo; falhas de rede e 5xx, sim.
            status = getattr(getattr(erro, "response", None), "status_code", None)
            if tentativa == 3 or (status is not None and status < 500):
                raise
            log(f"  nova tentativa ({erro.__class__.__name__}) para {url}")
            time.sleep(5 * (tentativa + 1))
    parcial.rename(destino)
    return destino


def extrair_zip(caminho_zip: Path) -> Path:
    """Extrai um zip do cache para uma pasta própria ao lado dele (uma vez)."""
    pasta = caminho_zip.with_suffix("")
    marca = pasta / ".extraido"
    if not marca.exists():
        pasta.mkdir(exist_ok=True)
        with zipfile.ZipFile(caminho_zip) as z:
            for membro in z.infolist():
                # Só arquivos simples, sem subpastas nem caminhos absolutos.
                nome = Path(membro.filename).name
                if membro.is_dir() or not nome or nome != membro.filename:
                    continue
                (pasta / nome).write_bytes(z.read(membro))
        marca.write_text("ok\n")
    return pasta


def shapefile_ne(nome: str) -> Path:
    return extrair_zip(baixar(URL_NE.format(nome=nome))) / f"{nome}.shp"


def data_de_acesso(caminho: Path) -> str:
    """Data (UTC) em que o arquivo de origem foi baixado para o cache."""
    return dt.datetime.fromtimestamp(caminho.stat().st_mtime, dt.timezone.utc).date().isoformat()


# ---------------------------------------------------------------------------------------------
# Redução por média de área (sobreposição fracionária exata)
# ---------------------------------------------------------------------------------------------

def matriz_sobreposicao(n_orig: int, n_dest: int) -> sparse.csr_matrix:
    """Matriz (n_dest × n_orig): quanto de cada célula de origem cai em cada célula de destino.

    As duas grades cobrem o mesmo intervalo. A célula de destino i vai de i*n_orig/n_dest a
    (i+1)*n_orig/n_dest em unidades de célula de origem; o peso é o comprimento da interseção
    (calculado com frações exatas, sem erro de arredondamento nas bordas).
    """
    linhas, colunas, valores = [], [], []
    for i in range(n_dest):
        a = Fraction(i * n_orig, n_dest)
        b = Fraction((i + 1) * n_orig, n_dest)
        for j in range(math.floor(a), math.ceil(b)):
            w = min(b, j + 1) - max(a, j)
            if w > 0:
                linhas.append(i)
                colunas.append(j)
                valores.append(float(w))
    return sparse.csr_matrix((valores, (linhas, colunas)), shape=(n_dest, n_orig))


def area_das_linhas(n_linhas: int) -> np.ndarray:
    """Área relativa (na esfera) de uma célula em cada linha de uma grade equiretangular.

    Proporcional a sen(φ_norte) − sen(φ_sul); a linha 0 é a do norte.
    """
    bordas = np.radians(90.0 - np.arange(n_linhas + 1) * 180.0 / n_linhas)
    return np.sin(bordas[:-1]) - np.sin(bordas[1:])


def reduzir_media_area(z, valido, w_dest: int, h_dest: int, bloco: int = 1080):
    """Reamostra `z` (h × w, linha 0 = norte) para h_dest × w_dest por média ponderada pela área.

    Cada pixel de destino é a média das células de origem que ele toca, pesadas pela fração
    coberta e pela área da célula na esfera (serve para reduzir ou ampliar). Células com `valido`
    falso são ignoradas. Devolve (média, fração da área do pixel coberta por células válidas).
    Média = NaN onde a fração é 0.
    """
    h, w = z.shape
    mx = matriz_sobreposicao(w, w_dest)
    my = matriz_sobreposicao(h, h_dest) @ sparse.diags(area_das_linhas(h))
    soma = np.empty((h, w_dest))
    peso = np.empty((h, w_dest))
    for r0 in range(0, h, bloco):
        zb = np.asarray(z[r0:r0 + bloco], dtype=np.float64)
        vb = np.ones(zb.shape, bool) if valido is None else np.asarray(valido[r0:r0 + bloco])
        soma[r0:r0 + bloco] = (mx @ np.where(vb, zb, 0.0).T).T
        peso[r0:r0 + bloco] = (mx @ vb.T.astype(np.float64)).T
    s = my @ soma
    p = my @ peso
    total = np.asarray(my.sum(axis=1)) * np.asarray(mx.sum(axis=1)).T  # área de cada pixel de destino
    with np.errstate(invalid="ignore", divide="ignore"):
        media = np.where(p > 0, s / p, np.nan)
    return media, p / total


# ---------------------------------------------------------------------------------------------
# Máscara de água (Natural Earth)
# ---------------------------------------------------------------------------------------------

def geometrias_shapefile(caminho_shp: Path) -> list[dict]:
    import shapefile  # pyshp

    with shapefile.Reader(str(caminho_shp)) as r:
        return [s.__geo_interface__ for s in r.shapes() if s.points]


def rasterizar_mascara_agua(w: int, h: int, sobre: int = SOBREAMOSTRAGEM_MASCARA):
    """Máscara de água no grid w × h: 0 oceano/mar, 128 lago, 255 terra.

    Rasteriza ne_10m_land e ne_10m_antarctic_ice_shelves_polys (terra) e, por cima, ne_10m_lakes
    (lago), com sobre×sobre amostras por pixel (centro de cada subcélula). Vence a classe com mais
    amostras; empate: terra > lago > oceano. Devolve também as frações de terra e de lago de cada pixel.
    """
    from rasterio import features, transform

    terra = [g for nome in NE_TERRA for g in geometrias_shapefile(shapefile_ne(nome))]
    lagos = [g for nome in NE_LAGOS for g in geometrias_shapefile(shapefile_ne(nome))]
    ws, hs = w * sobre, h * sobre
    fino = features.rasterize(
        [(g, B_TERRA) for g in terra] + [(g, B_LAGO) for g in lagos],
        out_shape=(hs, ws),
        transform=transform.from_bounds(-180, -90, 180, 90, ws, hs),
        fill=B_OCEANO,
        dtype="uint8",
    ).reshape(h, sobre, w, sobre)
    n = sobre * sobre
    n_terra = (fino == B_TERRA).sum(axis=(1, 3), dtype=np.int32)
    n_lago = (fino == B_LAGO).sum(axis=(1, 3), dtype=np.int32)
    del fino
    n_oceano = n - n_terra - n_lago
    # Pontuação: contagem × 4 + prioridade de desempate.
    pontos = np.stack([n_oceano * 4 + 0, n_lago * 4 + 1, n_terra * 4 + 2])
    mascara = np.array([B_OCEANO, B_LAGO, B_TERRA], np.uint8)[pontos.argmax(axis=0)]
    return mascara, n_terra / n, n_lago / n


# ---------------------------------------------------------------------------------------------
# PNG
# ---------------------------------------------------------------------------------------------

def salvar_png(arr: np.ndarray, caminho: Path) -> None:
    """Salva PNG sem alfa e sem gAMA/iCCP/sRGB (o PIL não grava esses chunks sem que se peça)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    img = Image.fromarray(np.ascontiguousarray(arr, dtype=np.uint8))  # (H, W) → L; (H, W, 3) → RGB
    assert img.mode == ("L" if arr.ndim == 2 else "RGB")
    img.save(caminho, optimize=True)
    log(f"  gravado {caminho.relative_to(RAIZ)} ({caminho.stat().st_size} bytes)")


def chunks_png(caminho: Path) -> list[str]:
    dados = caminho.read_bytes()
    assert dados[:8] == b"\x89PNG\r\n\x1a\n"
    tipos, i = [], 8
    while i < len(dados):
        (n,) = struct.unpack(">I", dados[i:i + 4])
        tipos.append(dados[i + 4:i + 8].decode("ascii"))
        i += 12 + n
    return tipos


def montar_atlas(meses: np.ndarray) -> np.ndarray:
    """12 imagens (12, H, W) → atlas 4 colunas × 3 linhas; mês m na coluna m % 4, linha m // 4."""
    _, h, w = meses.shape
    atlas = np.empty((3 * h, 4 * w), np.uint8)
    for m in range(12):
        lin, col = divmod(m, 4)
        atlas[lin * h:(lin + 1) * h, col * w:(col + 1) * w] = meses[m]
    return atlas


def desmontar_atlas(atlas: np.ndarray, w: int, h: int) -> np.ndarray:
    return np.stack([atlas[(m // 4) * h:(m // 4 + 1) * h, (m % 4) * w:(m % 4 + 1) * w] for m in range(12)])


# ---------------------------------------------------------------------------------------------
# Relevo
# ---------------------------------------------------------------------------------------------

def codificar_altitude(h_m: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    v = np.clip(np.rint((h_m + 12000.0) * 2.0), 0, 65535).astype(np.uint16)
    return (v >> 8).astype(np.uint8), (v & 0xFF).astype(np.uint8)


def decodificar_altitude(rgb: np.ndarray) -> np.ndarray:
    return (rgb[..., 0].astype(np.float64) * 256 + rgb[..., 1]) * 0.5 - 12000.0


def etapa_relevo() -> dict:
    import h5py

    caminho = baixar(URL_ETOPO)
    log("relevo: lendo ETOPO 2022 60″ (21600×10800)")
    with h5py.File(caminho, "r") as f:
        lat = f["lat"][:]
        lon = f["lon"][:]
        z = f["z"][:]  # float32, linhas de sul para norte
        fill = float(f["z"].attrs["_FillValue"][0])
    assert z.shape == (10800, 21600)
    # Centros das células em −180 + 1/120 (lon) e −90 + 1/120 (lat): grade de células, não de nós.
    assert abs(lon[0] + 180 - 1 / 120) < 1e-6 and abs(lat[0] + 90 - 1 / 120) < 1e-6, "grade ETOPO inesperada"
    assert lat[-1] > lat[0], "ETOPO com latitudes em ordem inesperada"
    z = z[::-1]  # linha 0 = norte
    valido = z != fill
    log(f"relevo: {int((~valido).sum())} células sem dado; min {z[valido].min():.1f} m, máx {z[valido].max():.1f} m")
    log("relevo: média por área para 4096×2048")
    h_m, frac = reduzir_media_area(z, valido, ALT_W, ALT_H, bloco=1350)
    del z, valido
    if np.isnan(h_m).any():
        raise RuntimeError("pixels de altitude sem nenhum dado de origem")
    r, g = codificar_altitude(h_m)
    log("relevo: rasterizando máscara de água (Natural Earth 10m)")
    mascara, f_terra, f_lago = rasterizar_mascara_agua(ALT_W, ALT_H)
    salvar_png(np.dstack([r, g, mascara]), ASSETS / "relevo" / "altitude.png")
    abaixo = (mascara == B_TERRA) & (h_m < 0)
    acima = (mascara == B_OCEANO) & (h_m > 0)
    return {
        "h_min": float(h_m.min()), "h_max": float(h_m.max()),
        "px_terra": int((mascara == B_TERRA).sum()), "px_lago": int((mascara == B_LAGO).sum()),
        "px_oceano": int((mascara == B_OCEANO).sum()),
        "terra_abaixo_de_0m": int(abaixo.sum()), "oceano_acima_de_0m": int(acima.sum()),
    }


# ---------------------------------------------------------------------------------------------
# NASA GIBS: imagens mensais e inversão da paleta
# ---------------------------------------------------------------------------------------------

def _intervalo(texto: str) -> tuple[float, float]:
    """'[220.0,220.5)' → (220.0, 220.5); aceita -INF e +INF."""
    a, b = texto.strip().strip("[]()").split(",")
    conv = {"-INF": -math.inf, "+INF": math.inf, "INF": math.inf}
    return conv.get(a.strip(), None) or float(a), conv.get(b.strip(), None) or float(b)


class Paleta:
    """Paleta oficial de uma camada do GIBS (colormap v1.3): cor RGB → intervalo de valores.

    Cada cor vira o centro do seu intervalo. As classes abertas nas pontas ([-INF, a) e [b, +INF))
    viram o limite finito (a ou b): são valores saturados, contados à parte. Algumas paletas
    imprimem os limites arredondados (ex.: "[220,220)" para [220,0; 220,5)); nesse caso os
    intervalos são reconstruídos com largura uniforme e conferidos contra o texto.
    Cores repetidas (classes vizinhas com a mesma cor) viram a média dos centros dessas classes.
    """

    def __init__(self, camada: str):
        self.camada = camada
        self.caminho = baixar(GIBS_PALETA.format(camada=camada), CACHE / "gibs" / f"paleta_{camada}.xml",
                              tipo_esperado=None)
        raiz = ET.parse(self.caminho).getroot()
        entradas = []
        for mapa in raiz.iter("ColorMap"):
            for e in mapa.iter("ColorMapEntry"):
                if e.get("transparent") == "true" or e.get("nodata") == "true":
                    continue
                rgb = tuple(int(c) for c in e.get("rgb").split(","))
                entradas.append((rgb, *_intervalo(e.get("value"))))
                self.unidade = mapa.get("units")
        rgb = [e[0] for e in entradas]
        a = np.array([e[1] for e in entradas])
        b = np.array([e[2] for e in entradas])
        finitos = np.isfinite(a) & np.isfinite(b)
        assert finitos.sum() >= 2 and np.isinf(a[0]) and np.isinf(b[-1]), f"paleta inesperada em {camada}"
        contiguos = (a[finitos] < b[finitos]).all() and np.allclose(a[1:], b[:-1], rtol=1e-9, atol=0)
        self.reconstruida = not contiguos
        if self.reconstruida:
            n = int(finitos.sum())
            a0, b1 = a[finitos][0], b[finitos][-1]
            largura = (b1 - a0) / n
            ra = a0 + largura * np.arange(n)
            rb = ra + largura
            desvio = max(np.abs(ra - a[finitos]).max(), np.abs(rb - b[finitos]).max())
            assert desvio <= largura * 1.0001, f"paleta de {camada} não é uniforme (desvio {desvio})"
            a[finitos], b[finitos] = ra, rb
            a[0], b[-1] = -math.inf, math.inf
            b[0], a[-1] = a0, b1
        centro = np.where(np.isinf(a), b, np.where(np.isinf(b), a, (a + b) / 2))
        chaves = np.array([(r << 16) | (g << 8) | bb for r, g, bb in rgb], np.int64)
        # Cores repetidas: média dos centros e limites mais largos.
        unicas, inverso = np.unique(chaves, return_inverse=True)
        self.repetidas = int(len(chaves) - len(unicas))
        self.chaves = unicas
        self.valor = np.bincount(inverso, centro) / np.bincount(inverso)
        self.inferior = np.array([a[inverso == k].min() for k in range(len(unicas))])
        self.superior = np.array([b[inverso == k].max() for k in range(len(unicas))])
        self.saturado = np.isinf(self.inferior) | np.isinf(self.superior)
        self.a0 = float(b[0])   # limite da classe aberta de baixo
        self.b1 = float(a[-1])  # limite da classe aberta de cima

    def decodificar(self, rgba: np.ndarray):
        """RGBA (H, W, 4) → (valor, inferior, superior) com NaN onde não há dado.

        Devolve também (n_opacos, n_cor_exata, n_alfa_parcial).
        """
        alfa = rgba[..., 3]
        opaco = alfa == 255
        chave = (rgba[..., 0].astype(np.int64) << 16) | (rgba[..., 1].astype(np.int64) << 8) | rgba[..., 2]
        idx = np.clip(np.searchsorted(self.chaves, chave), 0, len(self.chaves) - 1)
        exata = opaco & (self.chaves[idx] == chave)
        valor = np.where(exata, self.valor[idx], np.nan)
        inferior = np.where(exata, self.inferior[idx], np.nan)
        superior = np.where(exata, self.superior[idx], np.nan)
        parcial = int(((alfa > 0) & (alfa < 255)).sum())
        return valor, inferior, superior, (int(opaco.sum()), int(exata.sum()), parcial)


def baixar_gibs(camada: str, ano: int, mes: int) -> Path | None:
    """Imagem mensal da camada na grade 1024×512 do GIBS (cache). None se o mês não existir."""
    destino = CACHE / "gibs" / camada / f"{ano:04d}-{mes:02d}.png"
    vazio = destino.with_suffix(".sem_dado")
    if vazio.exists():
        return None
    params = {
        "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0", "LAYERS": camada, "STYLES": "",
        "CRS": "EPSG:4326", "BBOX": "-90,-180,90,180", "WIDTH": str(GIBS_W), "HEIGHT": str(GIBS_H),
        "FORMAT": "image/png", "TIME": f"{ano:04d}-{mes:02d}-01",
    }
    try:
        caminho = baixar(GIBS_WMS, destino, params=params, tipo_esperado="image/png")
    except (requests.HTTPError, RuntimeError) as erro:
        log(f"  {camada} {ano}-{mes:02d}: sem imagem ({erro})")
        return None
    with Image.open(caminho) as img:
        assert img.size == (GIBS_W, GIBS_H), f"{caminho}: tamanho {img.size}"
        if img.mode in ("RGBA", "LA", "P") and img.convert("RGBA").getextrema()[3][1] == 0:
            # Imagem toda transparente: o GIBS não tem esse mês.
            caminho.unlink()
            vazio.write_text("sem dado\n")
            return None
    return caminho


def ler_rgba(caminho: Path) -> np.ndarray:
    with Image.open(caminho) as img:
        return np.asarray(img.convert("RGBA"))


def baixar_todas(camadas: list[str]) -> None:
    pedidos = [(c, a, m) for c in camadas for a in ANOS_CLIMATOLOGIA for m in range(1, 13)]
    faltam = [p for p in pedidos if not (CACHE / "gibs" / p[0] / f"{p[1]:04d}-{p[2]:02d}.png").exists()
              and not (CACHE / "gibs" / p[0] / f"{p[1]:04d}-{p[2]:02d}.sem_dado").exists()]
    if faltam:
        log(f"clima: baixando {len(faltam)} imagens mensais do GIBS")
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(lambda p: baixar_gibs(*p), faltam))


def segundos_no_mes(ano: int, mes: int) -> float:
    return 86400.0 * calendar.monthrange(ano, mes)[1]


def climatologia_gibs(camada: str, paleta: Paleta, para_unidade, refinar=None):
    """Média de cada mês do calendário em ANOS_CLIMATOLOGIA, na grade 1024×512 do GIBS.

    `para_unidade(valor, ano, mes)` converte o valor da paleta (ex.: K → °C, kg m⁻² s⁻¹ → mm/mês).
    `refinar(valor, inferior, superior, ano, mes)` pode trocar valores antes da conversão.
    Devolve (clima (12, H, W) com NaN sem dado, estatísticas).
    """
    clima = np.full((12, GIBS_H, GIBS_W), np.nan)
    est = {"meses_ausentes": [], "px_opacos": 0, "px_cor_exata": 0, "px_alfa_parcial": 0,
           "px_meses_saturados_baixo": 0, "px_meses_saturados_alto": 0, "px_meses_refinados": 0,
           "anos_por_mes": []}
    for m in range(12):
        soma = np.zeros((GIBS_H, GIBS_W))
        n = np.zeros((GIBS_H, GIBS_W), np.int32)
        anos = 0
        for ano in ANOS_CLIMATOLOGIA:
            caminho = baixar_gibs(camada, ano, m + 1)
            if caminho is None:
                est["meses_ausentes"].append(f"{ano}-{m + 1:02d}")
                continue
            anos += 1
            valor, inf, sup, (opacos, exatos, parcial) = paleta.decodificar(ler_rgba(caminho))
            est["px_opacos"] += opacos
            est["px_cor_exata"] += exatos
            est["px_alfa_parcial"] += parcial
            est["px_meses_saturados_baixo"] += int((np.isinf(inf)).sum())
            est["px_meses_saturados_alto"] += int((np.isinf(sup)).sum())
            if refinar is not None:
                valor, trocados = refinar(valor, inf, sup, ano, m + 1)
                est["px_meses_refinados"] += trocados
            v = para_unidade(valor, ano, m + 1)
            ok = np.isfinite(v)
            soma[ok] += v[ok]
            n += ok
        est["anos_por_mes"].append(anos)
        with np.errstate(invalid="ignore", divide="ignore"):
            clima[m] = np.where(n > 0, soma / np.maximum(n, 1), np.nan)
    est["cor_exata_pct"] = 100.0 * est["px_cor_exata"] / max(est["px_opacos"], 1)
    return clima, est


# ---------------------------------------------------------------------------------------------
# Clima
# ---------------------------------------------------------------------------------------------

def codificar_temperatura(t: np.ndarray) -> np.ndarray:
    return np.clip(np.rint((t + 60.0) * 2.0), 0, 254).astype(np.uint8)


def codificar_chuva(p: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(5.0 * np.sqrt(np.maximum(p, 0.0))), 0, 254).astype(np.uint8)


def kelvin_para_celsius(v, ano, mes):
    return v - 273.15


def taxa_para_mm_mes(v, ano, mes):
    # kg m⁻² s⁻¹ = mm s⁻¹; multiplica pelos segundos do mês daquele ano (fevereiro bissexto incluído).
    return np.maximum(v, 0.0) * segundos_no_mes(ano, mes)


def reamostrar_meses(clima: np.ndarray):
    """(12, 512, 1024) → (12, 720, 1440) por média de área; fração de cobertura do mês de janeiro."""
    saida = np.empty((12, CLIMA_H, CLIMA_W))
    frac = None
    for m in range(12):
        saida[m], f = reduzir_media_area(clima[m], np.isfinite(clima[m]), CLIMA_W, CLIMA_H)
        frac = f if frac is None else np.minimum(frac, f)
    return saida, frac


def etapa_clima() -> dict:
    camadas = [CAMADA_T_GLDAS, CAMADA_P_GLDAS, CAMADA_T_MERRA, CAMADA_P_MERRA]
    paletas = {c: Paleta(c) for c in camadas}
    baixar_todas(camadas)

    # Precipitação do MERRA-2 (taxa, por ano e mês) para refinar a classe mais baixa do GLDAS.
    paleta_pm = paletas[CAMADA_P_MERRA]

    def taxa_merra(ano, mes):
        caminho = baixar_gibs(CAMADA_P_MERRA, ano, mes)
        return None if caminho is None else paleta_pm.decodificar(ler_rgba(caminho))[0]

    limite_seco = 1e-5  # topo da classe [0, 1e-5) do GLDAS (≈ 26 mm/mês)

    def refinar_seco(valor, inf, sup, ano, mes):
        """Na classe "< 1e-5" do GLDAS (e na de valores negativos), usa o MERRA-2 corrigido,
        limitado ao intervalo da classe do GLDAS. Fora dela, o GLDAS fica como está."""
        seco = np.isfinite(valor) & (sup <= limite_seco)
        merra = taxa_merra(ano, mes)
        if merra is None:
            return valor, 0
        usar = seco & np.isfinite(merra)
        saida = valor.copy()
        saida[usar] = np.clip(merra[usar], 0.0, limite_seco)
        return saida, int(usar.sum())

    log("clima: climatologia 2014–2023 do GLDAS (temperatura e precipitação)")
    t_g, est_tg = climatologia_gibs(CAMADA_T_GLDAS, paletas[CAMADA_T_GLDAS], kelvin_para_celsius)
    p_g, est_pg = climatologia_gibs(CAMADA_P_GLDAS, paletas[CAMADA_P_GLDAS], taxa_para_mm_mes, refinar_seco)
    log("clima: climatologia 2014–2023 do MERRA-2 (para onde o GLDAS não cobre)")
    t_m, est_tm = climatologia_gibs(CAMADA_T_MERRA, paletas[CAMADA_T_MERRA], kelvin_para_celsius)
    p_m, est_pm = climatologia_gibs(CAMADA_P_MERRA, paleta_pm, taxa_para_mm_mes)

    # Cobertura do GLDAS na grade do GIBS.
    cobre = np.isfinite(t_g).all(axis=0) & np.isfinite(p_g).all(axis=0)
    linhas = np.where(cobre.any(axis=1))[0]
    lat_norte = 90 - linhas.min() * 180 / GIBS_H
    lat_sul = 90 - (linhas.max() + 1) * 180 / GIBS_H
    t_g[:, ~cobre] = np.nan
    p_g[:, ~cobre] = np.nan

    log("clima: média por área para 1440×720")
    t, frac = reamostrar_meses(t_g)
    p, _ = reamostrar_meses(p_g)
    tm, _ = reamostrar_meses(t_m)
    pm, _ = reamostrar_meses(p_m)

    # Terra do clima: pixel com ≥ 50 % da área coberta pelo GLDAS, ou pixel de terra do
    # Natural Earth (land + plataformas de gelo) com alguma cobertura (média só da parte com dado).
    # Terra do Natural Earth sem nenhum dado do GLDAS (Antártida, plataformas, ilhotas) recebe o MERRA-2.
    _, f_terra_ne, _ = rasterizar_mascara_agua(CLIMA_W, CLIMA_H, sobre=8)
    terra_ne = f_terra_ne >= 0.5
    valido = (frac >= FRACAO_MINIMA_CLIMA) | (terra_ne & (frac > 0))
    usa_merra = terra_ne & ~valido
    assert np.isfinite(tm[:, usa_merra]).all() and np.isfinite(pm[:, usa_merra]).all()
    t[:, usa_merra] = tm[:, usa_merra]
    p[:, usa_merra] = pm[:, usa_merra]
    terra = valido | usa_merra
    t[:, ~terra] = np.nan
    p[:, ~terra] = np.nan

    bt = np.where(terra, codificar_temperatura(np.nan_to_num(t)), 255).astype(np.uint8)
    bp = np.where(terra, codificar_chuva(np.nan_to_num(p)), 255).astype(np.uint8)
    salvar_png(montar_atlas(bt), ASSETS / "clima" / "temperatura_mensal.png")
    salvar_png(montar_atlas(bp), ASSETS / "clima" / "chuva_mensal.png")

    log("clima: classificando Köppen-Geiger (Beck et al., 2018)")
    classes = classificar_koppen(t, p)
    salvar_png(classes, ASSETS / "clima" / "koppen.png")

    lat = 90 - (np.arange(CLIMA_H) + 0.5) * 180 / CLIMA_H
    sul = (lat < -60)[:, None]
    tt = np.nan_to_num(t, nan=0.0)

    def resumo(est):
        return {k: v for k, v in est.items() if k not in ("px_cor_exata",)}

    return {
        "gldas_cobertura_lat": [float(lat_sul), float(lat_norte)],
        "px_terra": int(terra.sum()),
        "px_gldas": int(valido.sum()),
        "px_gldas_cobertura_parcial": int(((frac < FRACAO_MINIMA_CLIMA) & valido).sum()),
        "px_merra2": int(usa_merra.sum()),
        "px_merra2_ao_sul_de_60S": int((usa_merra & sul).sum()),
        "px_gldas_fora_da_terra_ne": int((valido & ~terra_ne).sum()),
        "t_min": float(np.nanmin(t)), "t_max": float(np.nanmax(t)),
        "p_max_mensal": float(np.nanmax(p)),
        "px_meses_chuva_saturada_no_png": int((np.nan_to_num(p) > (254 / 5) ** 2).sum()),
        "px_meses_temp_abaixo_de_-60": int((tt < -60).sum()),
        # Classe aberta "< 220 K" do MERRA-2: o valor gravado (−53,15 °C) é um teto; o real é mais frio.
        "px_merra2_com_mes_no_limite_220K": int((usa_merra & (tt <= -53.1).any(axis=0)).sum()),
        "gldas_temperatura": resumo(est_tg),
        "gldas_precipitacao": resumo(est_pg),
        "merra2_temperatura": resumo(est_tm),
        "merra2_precipitacao": resumo(est_pm),
        "paletas": {c: {"cores_repetidas": pl.repetidas, "limites_reconstruidos": pl.reconstruida,
                        "classe_aberta_baixo": pl.a0, "classe_aberta_alto": pl.b1, "unidade": pl.unidade}
                    for c, pl in paletas.items()},
    }


# ---------------------------------------------------------------------------------------------
# Köppen-Geiger (Beck et al., 2018, Scientific Data 5:180214, Tabela 2)
# ---------------------------------------------------------------------------------------------

def classificar_koppen(t: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Classe Köppen-Geiger 1–30 de cada pixel a partir das normais mensais.

    t: temperatura média mensal (°C), p: precipitação mensal (mm), formato (12, ...), índice 0 = janeiro.
    Pixels com NaN viram 0 (oceano). Critérios de Beck et al. (2018), Tabela 2 e Métodos:

      MAT  temperatura média anual        MAP  precipitação anual
      Thot mês mais quente                Tcold mês mais frio
      Tmon10 nº de meses com t > 10 °C    Pdry chuva do mês mais seco
      Verão (inverno) = o semestre mais quente (mais frio) entre abr–set e out–mar.
      Psdry/Pswet = mês mais seco/chuvoso do verão; Pwdry/Pwwet = idem do inverno.
      Pthreshold = 2·MAT se > 70 % da chuva cai no inverno; 2·MAT + 28 se > 70 % cai no verão;
                   2·MAT + 14 nos demais casos.

      B  (árido, tem precedência sobre todas as outras): MAP < 10·Pthreshold
         BW se MAP < 5·Pthreshold, senão BS;  h se MAT ≥ 18, senão k.
      A  (não B) Tcold ≥ 18:  Af Pdry ≥ 60;  Am Pdry ≥ 100 − MAP/25;  Aw nos demais.
      E  (não B) Thot ≤ 10:   ET Thot > 0;   EF Thot ≤ 0.
      C  (não B) Thot > 10 e 0 < Tcold < 18.   D (não B) Thot > 10 e Tcold ≤ 0.
         s: Psdry < 40 e Psdry < Pwwet/3;  w: Pwdry < Pswet/10;  f: nem s nem w.
         s e w são mutuamente exclusivos: quando os dois valem, fica s se chove mais no inverno
         do que no verão, e w caso contrário (Beck et al., Métodos).
         a: Thot ≥ 22;  b: não a e Tmon10 ≥ 4;
         C: c = não (a ou b) e 1 ≤ Tmon10 < 4 (sempre vale aqui, pois Thot > 10 garante Tmon10 ≥ 1).
         D: d = não (a ou b) e Tcold < −38;  c = não (a, b ou d).
    """
    t = np.asarray(t, np.float64)
    p = np.asarray(p, np.float64)
    valido = np.isfinite(t).all(axis=0) & np.isfinite(p).all(axis=0)
    t = np.where(valido, t, 0.0)
    p = np.where(valido, p, 0.0)

    mat = t.mean(axis=0)
    map_ = p.sum(axis=0)
    t_hot = t.max(axis=0)
    t_cold = t.min(axis=0)
    t_mon10 = (t > 10).sum(axis=0)
    p_dry = p.min(axis=0)

    abr_set = [3, 4, 5, 6, 7, 8]
    out_mar = [9, 10, 11, 0, 1, 2]
    # Verão = semestre mais quente; empate exato (raríssimo) conta abr–set como verão.
    verao_abr_set = t[abr_set].mean(axis=0) >= t[out_mar].mean(axis=0)
    p_as, p_om = p[abr_set], p[out_mar]

    def no_verao(f):
        return np.where(verao_abr_set, f(p_as), f(p_om))

    def no_inverno(f):
        return np.where(verao_abr_set, f(p_om), f(p_as))

    p_s, p_w = no_verao(lambda x: x.sum(0)), no_inverno(lambda x: x.sum(0))
    p_sdry, p_swet = no_verao(lambda x: x.min(0)), no_verao(lambda x: x.max(0))
    p_wdry, p_wwet = no_inverno(lambda x: x.min(0)), no_inverno(lambda x: x.max(0))

    p_th = np.where(p_w > 0.7 * map_, 2 * mat, np.where(p_s > 0.7 * map_, 2 * mat + 28, 2 * mat + 14))

    classe = np.zeros(mat.shape, np.uint8)

    # B tem precedência.
    b = map_ < 10 * p_th
    bw = map_ < 5 * p_th
    quente = mat >= 18
    classe[b & bw & quente] = 4   # BWh
    classe[b & bw & ~quente] = 5  # BWk
    classe[b & ~bw & quente] = 6  # BSh
    classe[b & ~bw & ~quente] = 7  # BSk

    resto = ~b
    a = resto & (t_cold >= 18)
    classe[a & (p_dry >= 60)] = 1                                  # Af
    classe[a & (p_dry < 60) & (p_dry >= 100 - map_ / 25)] = 2      # Am
    classe[a & (p_dry < 60) & (p_dry < 100 - map_ / 25)] = 3       # Aw

    e = resto & ~a & (t_hot <= 10)
    classe[e & (t_hot > 0)] = 29   # ET
    classe[e & (t_hot <= 0)] = 30  # EF

    c = resto & ~a & ~e & (t_cold > 0)
    d = resto & ~a & ~e & (t_cold <= 0)

    s_crit = (p_sdry < 40) & (p_sdry < p_wwet / 3)
    w_crit = p_wdry < p_swet / 10
    s = s_crit & (~w_crit | (p_w > p_s))
    w = w_crit & ~s
    # Índice do regime de chuva: 0 = s, 1 = w, 2 = f.
    regime = np.where(s, 0, np.where(w, 1, 2))

    sub_a = t_hot >= 22
    sub_b = ~sub_a & (t_mon10 >= 4)
    # Sub-tipo de verão: 0 = a, 1 = b, 2 = c, 3 = d (só em D).
    verao_c = np.where(sub_a, 0, np.where(sub_b, 1, 2))
    verao_d = np.where(sub_a, 0, np.where(sub_b, 1, np.where(t_cold < -38, 3, 2)))

    base_c = np.array([8, 11, 14])   # Cs, Cw, Cf
    base_d = np.array([17, 21, 25])  # Ds, Dw, Df
    classe[c] = (base_c[regime] + verao_c)[c]
    classe[d] = (base_d[regime] + verao_d)[d]

    classe[~valido] = 0
    assert (classe[valido] >= 1).all() and (classe <= 30).all()
    return classe


# ---------------------------------------------------------------------------------------------
# fontes.json
# ---------------------------------------------------------------------------------------------

def versao_natural_earth(nome: str) -> str:
    arq = CACHE / nome / f"{nome}.VERSION.txt"
    return arq.read_text().strip() if arq.exists() else "?"


def gravar_fontes() -> None:
    etopo = CACHE / URL_ETOPO.rsplit("/", 1)[1]
    hoje = dt.date.today().isoformat()

    def acesso(c: Path) -> str:
        return data_de_acesso(c) if c.exists() else hoje

    versoes_ne = ", ".join(f"{n.removeprefix('ne_10m_')} v{versao_natural_earth(n)}" for n in NE_TERRA + NE_LAGOS)
    gibs_gldas = CACHE / "gibs" / CAMADA_T_GLDAS / f"{ANOS_CLIMATOLOGIA[0]}-01.png"
    gibs_merra = CACHE / "gibs" / CAMADA_T_MERRA / f"{ANOS_CLIMATOLOGIA[0]}-01.png"
    anos = f"{ANOS_CLIMATOLOGIA[0]}–{ANOS_CLIMATOLOGIA[-1]}"

    fontes = {
        "etopo2022": {
            "nome": "ETOPO 2022 Global Relief Model (60″, superfície: topo do gelo e fundo do mar)",
            "org": "NOAA NCEI",
            "url": URL_ETOPO,
            "licenca": "Domínio público (US Gov)",
            "citacao": "NOAA National Centers for Environmental Information (2022). ETOPO 2022 15 Arc-Second "
                       "Global Relief Model. NOAA NCEI. doi:10.25921/fd45-gt74",
            "acesso": acesso(etopo),
        },
        "naturalearth_fisico": {
            "nome": f"Natural Earth 1:10m Physical ({versoes_ne})",
            "org": "Natural Earth (NACIS)",
            "url": "https://www.naturalearthdata.com/downloads/10m-physical-vectors/",
            "licenca": "Domínio público",
            "citacao": "Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com.",
            "acesso": acesso(CACHE / "ne_10m_land.zip"),
        },
        "gldas21": {
            "nome": f"GLDAS-2.1 Noah, mensal 0,25° (GLDAS_NOAH025_M 2.1): temperatura do ar perto da superfície "
                    f"e taxa de precipitação total, {anos}, via NASA GIBS ({CAMADA_T_GLDAS}, {CAMADA_P_GLDAS})",
            "org": "NASA GSFC Hydrological Sciences Laboratory / GES DISC; imagens NASA GIBS",
            "url": GIBS_WMS,
            "licenca": "Dados abertos da NASA: uso livre, sem restrição de uso ou redistribuição",
            "citacao": "Beaudoing, H. & Rodell, M., NASA/GSFC/HSL (2020). GLDAS Noah Land Surface Model L4 monthly "
                       "0.25 x 0.25 degree V2.1. GES DISC. doi:10.5067/SXAVCZFAQLNO. Rodell, M. et al. (2004). "
                       "The Global Land Data Assimilation System. Bulletin of the American Meteorological Society "
                       "85(3): 381–394. doi:10.1175/BAMS-85-3-381",
            "acesso": acesso(gibs_gldas),
        },
        "merra2": {
            "nome": f"MERRA-2, médias mensais: temperatura do ar a 2 m (M2TMNXSLV) e precipitação total corrigida "
                    f"(M2TMNXFLX), {anos}, via NASA GIBS ({CAMADA_T_MERRA}, {CAMADA_P_MERRA})",
            "org": "NASA GMAO / GES DISC; imagens NASA GIBS",
            "url": GIBS_WMS,
            "licenca": "Dados abertos da NASA: uso livre, sem restrição de uso ou redistribuição",
            "citacao": "Global Modeling and Assimilation Office (2015). MERRA-2 tavgM_2d_slv_Nx V5.12.4, "
                       "doi:10.5067/AP1B0BA5PD2K; MERRA-2 tavgM_2d_flx_Nx V5.12.4, doi:10.5067/0JRLVL8YV2Y4. "
                       "GES DISC. Gelaro, R. et al. (2017). The Modern-Era Retrospective Analysis for Research and "
                       "Applications, Version 2 (MERRA-2). Journal of Climate 30: 5419–5454. "
                       "doi:10.1175/JCLI-D-16-0758.1",
            "acesso": acesso(gibs_merra),
        },
        "beck2018": {
            "nome": "Critérios Köppen-Geiger de Beck et al. (2018) (só o método; nenhum dado do mapa deles é usado)",
            "org": "Beck et al., Scientific Data",
            "url": "https://doi.org/10.1038/sdata.2018.214",
            "licenca": "Artigo em acesso aberto, CC BY 4.0",
            "citacao": "Beck, H.E., Zimmermann, N.E., McVicar, T.R., Vergopolan, N., Berg, A. & Wood, E.F. (2018). "
                       "Present and future Köppen-Geiger climate classification maps at 1-km resolution. "
                       "Scientific Data 5: 180214. doi:10.1038/sdata.2018.214",
            "acesso": hoje,
        },
    }
    proc_clima = (
        f"Climatologia {anos}: média de cada mês do calendário nos 10 anos. As imagens mensais do NASA GIBS "
        f"(WMS EPSG:4326, pedidas na grade 1024×512 em que o GIBS guarda essas camadas, 0,3516°) são "
        f"decodificadas pela paleta oficial (colormaps v1.3: cada cor → centro do seu intervalo; transparente = "
        f"sem dado; classes abertas nas pontas → o limite finito). Depois, média por área para 1440×720 "
        f"(peso ∝ sen φ₁ − sen φ₂). Vale como terra o pixel com ≥ 50 % da área coberta pelo GLDAS, ou o pixel "
        f"de terra do Natural Earth 10m (land + plataformas de gelo, 8×8 amostras) com alguma cobertura (média "
        f"só da parte com dado). Terra do Natural Earth sem GLDAS (Antártida, plataformas de gelo, ilhotas) "
        f"recebe a climatologia do MERRA-2 no mesmo período. O resto é 255 (oceano). Atlas 4×3: mês m na "
        f"coluna m % 4, linha m // 4."
    )
    arquivos = {
        "relevo/altitude.png": {
            "fontes": ["etopo2022", "naturalearth_fisico"],
            "processo": "ETOPO 2022 60″ surface (21600×10800, alturas sobre o geoide EGM2008) reduzido para "
                        "4096×2048 por média ponderada pela área da célula na esfera (sobreposição fracionária "
                        "exata; peso ∝ sen φ₁ − sen φ₂). R,G = (h + 12000) / 0,5 arredondado. "
                        "B = máscara de água: ne_10m_land e ne_10m_antarctic_ice_shelves_polys (255) e, por cima, "
                        "ne_10m_lakes (128), rasterizados com 4×4 amostras por pixel; vence a classe com mais "
                        "amostras (empate: terra > lago > oceano), o resto é 0 (oceano/mar; o Mar Cáspio fica 0, "
                        "como no Natural Earth). A máscara não depende do sinal da altitude.",
        },
        "clima/temperatura_mensal.png": {
            "fontes": ["gldas21", "merra2", "naturalearth_fisico"],
            "processo": proc_clima + " Temperatura: GLDAS (classes de 0,5 K entre 220 e 320 K); MERRA-2 só nos "
                        "pixels sem GLDAS (classes de 0,5 K entre 220 e 310 K; abaixo de 220 K = −53,15 °C, como no "
                        "inverno do interior da Antártida, o valor gravado é esse limite e o real é mais frio). "
                        "Codificação b = round(2 (t + 60)), t_C = b/2 − 60.",
        },
        "clima/chuva_mensal.png": {
            "fontes": ["gldas21", "merra2", "naturalearth_fisico"],
            "processo": proc_clima + " Chuva: taxa do GLDAS (kg m⁻² s⁻¹, classes de 1e-5) × segundos do mês de "
                        "cada ano. Na classe mais baixa do GLDAS ([0, 1e-5), até ~26 mm/mês) o valor vem da "
                        "precipitação corrigida do MERRA-2 do mesmo mês (classes de 1e-6), limitado a esse "
                        "intervalo; acima de 5e-4 (~1300 mm/mês) fica o limite. MERRA-2 puro nos pixels sem GLDAS. "
                        "Codificação b = round(5 √p) limitado a 254, p_mm = (b/5)².",
        },
        "clima/koppen.png": {
            "fontes": ["gldas21", "merra2", "beck2018", "naturalearth_fisico"],
            "processo": "Classe Köppen-Geiger 1–30 calculada em cada pixel das 12 normais de temperatura e chuva "
                        "já reamostradas para 1440×720 (em ponto flutuante, antes da quantização dos atlas), pelos "
                        "critérios da Tabela 2 de Beck et al. (2018): B tem precedência sobre as demais classes; "
                        "verão = semestre mais quente entre abr–set e out–mar; limite C/D em 0 °C; s e w "
                        "mutuamente exclusivos (s quando chove mais no inverno do que no verão). "
                        "Mesma máscara de terra dos atlas de clima; 0 = oceano.",
        },
    }
    FONTES_JSON.parent.mkdir(parents=True, exist_ok=True)
    FONTES_JSON.write_text(json.dumps({"fontes": fontes, "arquivos": arquivos}, ensure_ascii=False, indent=2) + "\n")
    log(f"  gravado {FONTES_JSON.relative_to(RAIZ)}")


# ---------------------------------------------------------------------------------------------
# Verificação (decodifica os PNGs gravados)
# ---------------------------------------------------------------------------------------------

def pixel(lat: float, lon: float, w: int, h: int) -> tuple[int, int]:
    x = min(int((lon + 180.0) / 360.0 * w), w - 1)
    y = min(int((90.0 - lat) / 180.0 * h), h - 1)
    return x, y


PONTOS_CLIMA = {
    "Manaus": (-3.10, -60.02),
    "Moscou": (55.75, 37.62),
    "Cairo": (30.04, 31.24),
    "Ushuaia": (-54.80, -68.30),
    "Londres": (51.51, -0.13),
    "Rio de Janeiro": (-22.91, -43.17),
    "Groenlândia interior": (72.58, -38.46),
    "Brasília": (-15.79, -47.88),
    "Antártida (Vostok)": (-78.46, 106.84),
}
KOPPEN_ESPERADO = {
    # Manaus fica no limite Af/Am (mês mais seco perto dos 60 mm que separam as duas classes).
    "Manaus": {"Af", "Am"}, "Cairo": {"BWh"}, "Londres": {"Cfb"}, "Moscou": {"Dfb"},
    "Rio de Janeiro": {"Aw", "Am"}, "Groenlândia interior": {"EF"},
}


def verificar() -> bool:
    ok = True

    def conferir(nome: str, cond: bool, texto: str) -> None:
        nonlocal ok
        ok &= bool(cond)
        print(f"  [{'ok' if cond else 'FALHA'}] {nome}: {texto}")

    print("PNGs (modo, tamanho, chunks):")
    esperados = {
        "relevo/altitude.png": ("RGB", (ALT_W, ALT_H)),
        "clima/temperatura_mensal.png": ("L", (4 * CLIMA_W, 3 * CLIMA_H)),
        "clima/chuva_mensal.png": ("L", (4 * CLIMA_W, 3 * CLIMA_H)),
        "clima/koppen.png": ("L", (CLIMA_W, CLIMA_H)),
    }
    for rel, (modo, tam) in esperados.items():
        c = ASSETS / rel
        img = Image.open(c)
        tipos = set(chunks_png(c))
        proibidos = tipos & {"gAMA", "iCCP", "sRGB", "tRNS"}
        conferir(rel, img.mode == modo and img.size == tam and not proibidos,
                 f"{img.mode} {img.size}, {c.stat().st_size} bytes, chunks {sorted(tipos)}")

    rgb = np.asarray(Image.open(ASSETS / "relevo" / "altitude.png"))
    alt = decodificar_altitude(rgb)
    mask = rgb[..., 2]

    def alt_em(lat, lon, viz=0):
        x, y = pixel(lat, lon, ALT_W, ALT_H)
        bloco = alt[max(y - viz, 0):y + viz + 1, max(x - viz, 0):x + viz + 1]
        return alt[y, x], bloco.max(), bloco.min(), mask[y, x]

    print("Relevo (altitude decodificada do PNG; 'viz' = máx/mín na vizinhança 3×3):")
    h, hmax, _, _ = alt_em(27.988, 86.925, 1)
    conferir("Everest", hmax > 6000, f"pixel {h:.1f} m, máx 3×3 {hmax:.1f} m (média por área de ~9,8×8,7 km)")
    h, _, hmin, _ = alt_em(11.35, 142.2, 1)
    conferir("Fossa das Marianas", hmin < -9000, f"pixel {h:.1f} m, mín 3×3 {hmin:.1f} m")
    h, _, _, _ = alt_em(-15.79, -47.88)
    conferir("Brasília", 1000 <= h <= 1200, f"{h:.1f} m")
    print(f"  [info] altitude global: min {alt.min():.1f} m, máx {alt.max():.1f} m")

    print("Máscara de água (B):")
    for nome, (lat, lon), aceitos in [
        ("Amsterdã", (52.37, 4.90), {B_TERRA}),
        ("Holanda, Flevoland (pólder abaixo do mar)", (52.45, 5.50), {B_TERRA}),
        ("Mar Cáspio", (41.0, 51.0), {B_LAGO, B_OCEANO}),
        ("Lago Vitória", (-1.0, 33.0), {B_LAGO}),
        ("Mar Morto", (31.5, 35.5), {B_LAGO}),
        ("Lago Baikal", (53.5, 108.0), {B_LAGO}),
        ("Lago Superior", (47.7, -87.5), {B_LAGO}),
        ("Plataforma de Ross", (-81.0, -175.0), {B_TERRA}),
        ("Plataforma Ronne", (-78.0, -60.0), {B_TERRA}),
        ("Plataforma Amery", (-70.5, 70.5), {B_TERRA}),
        ("Atlântico", (0.0, -30.0), {B_OCEANO}),
        ("Brasília", (-15.79, -47.88), {B_TERRA}),
    ]:
        x, y = pixel(lat, lon, ALT_W, ALT_H)
        conferir(nome, mask[y, x] in aceitos, f"B = {mask[y, x]}, h = {alt[y, x]:.1f} m")
    lat_alt = 90 - (np.arange(ALT_H) + 0.5) * 180 / ALT_H
    sul = (lat_alt < -60)[:, None]
    print(f"  [info] oceano com h > 10 m ao sul de 60°S: {int(((mask == B_OCEANO) & (alt > 10) & sul).sum())} px")

    temp = desmontar_atlas(np.asarray(Image.open(ASSETS / "clima" / "temperatura_mensal.png")), CLIMA_W, CLIMA_H)
    chuva = desmontar_atlas(np.asarray(Image.open(ASSETS / "clima" / "chuva_mensal.png")), CLIMA_W, CLIMA_H)
    kop = np.asarray(Image.open(ASSETS / "clima" / "koppen.png"))

    print("Clima (decodificado dos atlas):")
    for nome, (lat, lon) in PONTOS_CLIMA.items():
        x, y = pixel(lat, lon, CLIMA_W, CLIMA_H)
        bt, bp = temp[:, y, x], chuva[:, y, x]
        if (bt == 255).any():
            print(f"  [info] {nome}: sem dado (oceano)")
            continue
        tc = bt / 2 - 60
        pmm = (bp / 5.0) ** 2
        print(f"  [info] {nome}: jan {tc[0]:.1f} °C, jul {tc[6]:.1f} °C, média {tc.mean():.1f} °C, "
              f"chuva anual {pmm.sum():.0f} mm (mês mais seco {pmm.min():.0f} mm), "
              f"Köppen {NOMES_KOPPEN[kop[y, x]] if kop[y, x] else 'oceano'}")
    x, y = pixel(-3.10, -60.02, CLIMA_W, CLIMA_H)
    a = ((chuva[:, y, x] / 5.0) ** 2).sum()
    conferir("Chuva anual em Manaus", 2000 <= a <= 2500, f"{a:.0f} mm")
    # O Cairo real tem ~25 mm/ano. A precipitação do GLDAS-2.1 vem do GPCP de 1°, que espalha a chuva do
    # Delta e do litoral (Alexandria ~190 mm) sobre o Cairo; o MERRA-2 (0,5°) faz o mesmo. O teste só
    # exige deserto; o valor real do pixel aparece no relatório.
    x, y = pixel(30.04, 31.24, CLIMA_W, CLIMA_H)
    a = ((chuva[:, y, x] / 5.0) ** 2).sum()
    conferir("Chuva anual no Cairo (deserto)", a <= 150, f"{a:.0f} mm (estação real: ~25 mm)")
    x, y = pixel(24.09, 32.90, CLIMA_W, CLIMA_H)
    a = ((chuva[:, y, x] / 5.0) ** 2).sum()
    conferir("Chuva anual em Assuã (hiperárido)", a <= 40, f"{a:.0f} mm (estação real: ~1 mm)")
    for nome, (lat, lon), lim in [("Manaus jan", (-3.10, -60.02), (24, 30)), ("Moscou jan", (55.75, 37.62), (-12, -4)),
                                  ("Moscou jul", (55.75, 37.62), (16, 21)), ("Cairo jan", (30.04, 31.24), (11, 17)),
                                  ("Cairo jul", (30.04, 31.24), (25, 31)), ("Ushuaia jan", (-54.80, -68.30), (5, 12)),
                                  ("Ushuaia jul", (-54.80, -68.30), (-5, 3))]:
        x, y = pixel(lat, lon, CLIMA_W, CLIMA_H)
        mes = 0 if "jan" in nome else 6
        tc = temp[mes, y, x] / 2 - 60
        conferir(f"Temperatura {nome}", lim[0] <= tc <= lim[1], f"{tc:.1f} °C (esperado {lim[0]} a {lim[1]})")

    print("Köppen:")
    for nome, aceitos in KOPPEN_ESPERADO.items():
        lat, lon = PONTOS_CLIMA[nome]
        x, y = pixel(lat, lon, CLIMA_W, CLIMA_H)
        k = NOMES_KOPPEN[kop[y, x]] if kop[y, x] else "oceano"
        conferir(nome, k in aceitos, f"{k} ({kop[y, x]}), esperado {'/'.join(sorted(aceitos))}")

    # Coerência entre os arquivos de clima.
    oceano_t = (temp == 255).any(axis=0)
    conferir("Máscara idêntica em temperatura, chuva e Köppen",
             np.array_equal(oceano_t, (chuva == 255).any(axis=0)) and np.array_equal(oceano_t, kop == 0)
             and np.array_equal((temp == 255).all(axis=0), oceano_t),
             f"{int((~oceano_t).sum())} pixels de terra")
    area = area_das_linhas(CLIMA_H)[:, None] * np.ones((1, CLIMA_W))
    total = area[kop > 0].sum()
    grupos = {}
    for k in range(1, 31):
        g = NOMES_KOPPEN[k][0]
        grupos[g] = grupos.get(g, 0.0) + area[kop == k].sum() / total
    print("  [info] fração da área de terra por grupo: " + ", ".join(f"{g} {100 * v:.1f} %" for g, v in grupos.items()))
    return ok


# ---------------------------------------------------------------------------------------------
# Imagens de conferência (não usadas pelo jogo)
# ---------------------------------------------------------------------------------------------

CORES_KOPPEN = np.array([
    [0, 0, 0], [0, 0, 255], [0, 120, 255], [70, 170, 250], [255, 0, 0], [255, 150, 150], [245, 165, 0],
    [255, 220, 100], [255, 255, 0], [200, 200, 0], [150, 150, 0], [150, 255, 150], [100, 200, 100],
    [50, 150, 50], [200, 255, 80], [100, 255, 80], [50, 200, 0], [255, 0, 255], [200, 0, 200],
    [150, 50, 150], [150, 100, 150], [170, 175, 255], [90, 120, 220], [75, 80, 180], [50, 0, 135],
    [0, 255, 255], [55, 200, 255], [0, 125, 125], [0, 70, 95], [178, 178, 178], [102, 102, 102],
], np.uint8)  # legenda de Beck et al. (2018); índice 0 = oceano


def rampa(valores: np.ndarray, pontos: list[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    xs = np.array([p[0] for p in pontos])
    cores = np.array([p[1] for p in pontos], np.float64)
    return np.dstack([np.interp(valores, xs, cores[:, i]) for i in range(3)]).astype(np.uint8)


def gerar_previews(pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    rgb = np.asarray(Image.open(ASSETS / "relevo" / "altitude.png"))
    alt = decodificar_altitude(rgb)
    mask = rgb[..., 2]
    terra = rampa(alt, [(-400, (60, 110, 60)), (0, (70, 130, 70)), (300, (130, 170, 90)), (800, (210, 200, 130)),
                        (1600, (180, 140, 90)), (3000, (140, 100, 80)), (4500, (200, 200, 200)), (7000, (255, 255, 255))])
    mar = rampa(alt, [(-11000, (5, 10, 50)), (-6000, (15, 40, 110)), (-3000, (30, 80, 160)),
                      (-200, (70, 140, 210)), (0, (140, 200, 240))])
    cor = np.where((mask == B_OCEANO)[..., None], mar, terra)
    cor = np.where((mask == B_LAGO)[..., None], np.array([90, 170, 230], np.uint8), cor)
    # Sombreamento simples (luz de noroeste) para ler o relevo.
    gy, gx = np.gradient(np.where(mask == B_OCEANO, alt * 0.1, alt))
    sombra = np.clip(1.0 + (gx * -1 + gy * 1) / 400.0, 0.55, 1.35)
    cor = np.clip(cor * sombra[..., None], 0, 255).astype(np.uint8)
    Image.fromarray(cor).save(pasta / "altitude_colorida.png", optimize=True)
    Image.fromarray(cor).resize((2048, 1024), Image.LANCZOS).save(pasta / "altitude_colorida_2048.png")

    kop = np.asarray(Image.open(ASSETS / "clima" / "koppen.png"))
    cor = CORES_KOPPEN[kop]
    cor[kop == 0] = [235, 240, 250]
    Image.fromarray(cor).save(pasta / "koppen_colorido.png", optimize=True)

    temp = desmontar_atlas(np.asarray(Image.open(ASSETS / "clima" / "temperatura_mensal.png")), CLIMA_W, CLIMA_H)
    pts = [(-45, (40, 0, 80)), (-30, (60, 40, 170)), (-15, (40, 120, 230)), (0, (180, 230, 255)), (0.01, (200, 240, 180)),
           (10, (120, 200, 90)), (20, (250, 220, 70)), (30, (240, 110, 30)), (40, (150, 0, 20))]
    for mes, nome in [(0, "janeiro"), (6, "julho")]:
        tc = temp[mes] / 2 - 60
        cor = rampa(tc, pts)
        cor[temp[mes] == 255] = [235, 240, 250]
        Image.fromarray(cor).save(pasta / f"temperatura_{nome}.png", optimize=True)

    chuva = desmontar_atlas(np.asarray(Image.open(ASSETS / "clima" / "chuva_mensal.png")), CLIMA_W, CLIMA_H)
    anual = ((chuva / 5.0) ** 2).sum(axis=0)
    cor = rampa(np.log10(np.maximum(anual, 1)), [(0, (150, 90, 40)), (2, (230, 200, 120)), (2.7, (150, 210, 120)),
                                                  (3.2, (40, 150, 200)), (3.7, (20, 30, 140))])
    cor[(chuva == 255).any(axis=0)] = [235, 240, 250]
    Image.fromarray(cor).save(pasta / "chuva_anual.png", optimize=True)
    log(f"previews em {pasta}")


# ---------------------------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--etapas", nargs="+", choices=["relevo", "clima"], default=None,
                    help="etapas a rodar (padrão: todas, a menos que só --verificar/--previews sejam pedidos)")
    ap.add_argument("--verificar", action="store_true", help="decodifica os PNGs e confere pontos conhecidos")
    ap.add_argument("--previews", type=Path, help="grava imagens coloridas de conferência nesta pasta")
    args = ap.parse_args()

    etapas = args.etapas
    if etapas is None:
        etapas = [] if (args.verificar or args.previews) else ["relevo", "clima"]
    resumo = {}
    if "relevo" in etapas:
        resumo["relevo"] = etapa_relevo()
    if "clima" in etapas:
        resumo["clima"] = etapa_clima()
    if etapas:
        gravar_fontes()
        print(json.dumps(resumo, ensure_ascii=False, indent=2))
    ok = True
    if args.verificar:
        ok = verificar()
    if args.previews:
        gerar_previews(args.previews)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

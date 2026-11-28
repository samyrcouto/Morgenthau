"""Funções comuns para baixar e decodificar camadas do NASA GIBS.

Usamos o WMTS em EPSG:4326 (geográfico) do GIBS. Os ladrilhos (tiles) PNG das camadas
com paleta vêm indexados: cada índice da paleta é uma entrada do colormap oficial
(https://gibs.earthdata.nasa.gov/colormaps/v1.3/<colormap>.xml), inclusive as entradas
transparentes (sem dado, água, noite...), que o WMS perde ao devolver RGBA (0,0,0,0).
Por isso decodificamos os ladrilhos pela cor da paleta → entrada do colormap → valor.

Grade dos níveis do GIBS (EPSG:4326): nível 0 tem 0,5625° por pixel e cada nível
seguinte divide por 2. Ladrilhos de 512×512 a partir de (−180, 90).
"""

from __future__ import annotations

import datetime as dt
import math
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import requests
from PIL import Image
from scipy import ndimage

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache" / "pipeline" / "gibs"
ASSETS = RAIZ / "public" / "assets"

WMTS = "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best"
CAPABILITIES_URL = WMTS + "/1.0.0/WMTSCapabilities.xml"
COLORMAPS_URL = "https://gibs.earthdata.nasa.gov/colormaps/v1.3"

RES_NIVEL0 = 0.5625  # graus por pixel no nível 0
LADRILHO = 512
MAX_CONEXOES = 4  # no máximo 4 requisições simultâneas ao GIBS
SEM_CORRESPONDENCIA = 255  # ordinal usado no mosaico para cor fora do colormap


# ---------------------------------------------------------------------------
# Download com cache, retentativas e concorrência baixa
# ---------------------------------------------------------------------------

class ErroDownload(RuntimeError):
    pass


class Baixador:
    """Baixa arquivos com cache em disco. Um arquivo `<destino>.404` marca ausência."""

    def __init__(self, max_conexoes: int = MAX_CONEXOES, tentativas: int = 7):
        self.max_conexoes = max_conexoes
        self.tentativas = tentativas
        self._local = threading.local()
        self._lock = threading.Lock()
        self.baixados = 0
        self.do_cache = 0
        self.ausentes = 0

    def _sessao(self) -> requests.Session:
        s = getattr(self._local, "sessao", None)
        if s is None:
            s = requests.Session()
            self._local.sessao = s
        return s

    def baixar(self, url: str, destino: Path, exigir_png: bool = True) -> bool:
        """Devolve True se o arquivo existe (baixado ou em cache) e False se o servidor deu 404."""
        marca404 = destino.with_name(destino.name + ".404")
        if destino.exists():
            with self._lock:
                self.do_cache += 1
            return True
        if marca404.exists():
            with self._lock:
                self.ausentes += 1
            return False
        destino.parent.mkdir(parents=True, exist_ok=True)
        espera = 2.0
        ultimo_erro = None
        for tentativa in range(self.tentativas):
            try:
                r = self._sessao().get(url, timeout=(20, 120))
                if r.status_code == 404:
                    marca404.write_text(url + "\n")
                    with self._lock:
                        self.ausentes += 1
                    return False
                if r.status_code in (429, 500, 502, 503, 504):
                    ra = r.headers.get("Retry-After")
                    ultimo_erro = f"HTTP {r.status_code}"
                    time.sleep(float(ra) if ra and ra.isdigit() else espera)
                    espera = min(espera * 2, 90)
                    continue
                r.raise_for_status()
                corpo = r.content
                if exigir_png and not corpo.startswith(b"\x89PNG\r\n\x1a\n"):
                    # O GIBS às vezes devolve um XML de exceção com status 200.
                    ultimo_erro = f"resposta não é PNG: {corpo[:200]!r}"
                    time.sleep(espera)
                    espera = min(espera * 2, 90)
                    continue
                tmp = destino.with_name(destino.name + f".tmp{os.getpid()}_{threading.get_ident()}")
                tmp.write_bytes(corpo)
                os.replace(tmp, destino)
                with self._lock:
                    self.baixados += 1
                return True
            except (requests.ConnectionError, requests.Timeout) as e:
                ultimo_erro = repr(e)
                time.sleep(espera)
                espera = min(espera * 2, 90)
        raise ErroDownload(f"falha ao baixar {url}: {ultimo_erro}")

    def baixar_varios(self, pares: list[tuple[str, Path]], exigir_png: bool = True) -> list[bool]:
        pendentes = [(i, u, d) for i, (u, d) in enumerate(pares)]
        resultado = [False] * len(pares)
        if not pendentes:
            return resultado
        with ThreadPoolExecutor(max_workers=self.max_conexoes) as ex:
            futuros = {ex.submit(self.baixar, u, d, exigir_png): i for i, u, d in pendentes}
            for f, i in futuros.items():
                resultado[i] = f.result()
        return resultado


BAIXADOR = Baixador()


# ---------------------------------------------------------------------------
# Capabilities: datas disponíveis de cada camada
# ---------------------------------------------------------------------------

_caps_cache: dict[str, dict] | None = None


def capabilities() -> dict[str, dict]:
    """Lê o WMTSCapabilities (baixado uma vez para o cache) e devolve, por camada,
    os intervalos de tempo, o TileMatrixSet e a URL do colormap v1.3."""
    global _caps_cache
    if _caps_cache is not None:
        return _caps_cache
    caminho = CACHE / "WMTSCapabilities.xml"
    if not caminho.exists():
        BAIXADOR.baixar(CAPABILITIES_URL, caminho, exigir_png=False)
    texto = caminho.read_text(encoding="utf-8")
    camadas = {}
    for bloco in re.findall(r"<Layer>.*?</Layer>", texto, re.S):
        m = re.search(r"<ows:Identifier>([^<]*)</ows:Identifier>", bloco)
        if not m:
            continue
        ident = m.group(1)
        tms = re.findall(r"<TileMatrixSet>([^<]*)</TileMatrixSet>", bloco)
        valores = re.findall(r"<Value>([^<]*)</Value>", bloco)
        cmaps = re.findall(r"xlink:href='([^']*colormaps/v1\.3/[^']*)'", bloco)
        fmt = re.findall(r"<Format>([^<]*)</Format>", bloco)
        camadas[ident] = {
            "tms": tms[0] if tms else None,
            "tempos": valores,
            "colormap": cmaps[0] if cmaps else None,
            "formato": fmt[0] if fmt else None,
        }
    _caps_cache = camadas
    return camadas


def _data(texto: str) -> dt.date:
    return dt.date.fromisoformat(texto[:10])


def data_disponivel(camada: str, data: dt.date) -> bool:
    """Confere se a data está em algum intervalo `inicio/fim/periodo` do capabilities."""
    for intervalo in capabilities()[camada]["tempos"]:
        partes = intervalo.split("/")
        if len(partes) != 3:
            if _data(partes[0]) == data:
                return True
            continue
        ini, fim, per = _data(partes[0]), _data(partes[1]), partes[2]
        if not (ini <= data <= fim):
            continue
        if per == "P1D":
            return True
        if per == "P1M":
            return data.day == ini.day
        if per == "P1Y":
            return (data.month, data.day) == (ini.month, ini.day)
        m = re.fullmatch(r"P(\d+)D", per)
        if m:
            return (data - ini).days % int(m.group(1)) == 0
    return False


# ---------------------------------------------------------------------------
# Colormaps oficiais (v1.3)
# ---------------------------------------------------------------------------

@dataclass
class Entrada:
    rgb: tuple[int, int, int]
    transparente: bool
    nodata: bool
    valor: str | None        # atributo `value` (unidade física) ou None
    fonte: str | None        # atributo `sourceValue` (valor bruto do produto)
    rotulo: str | None       # tooltip da legenda, quando houver
    mapa: str                # título do <ColorMap> onde a entrada está


def carregar_colormap(nome: str) -> list[Entrada]:
    caminho = CACHE / "colormaps" / f"{nome}.xml"
    if not caminho.exists():
        BAIXADOR.baixar(f"{COLORMAPS_URL}/{nome}.xml", caminho, exigir_png=False)
    raiz = ET.parse(caminho).getroot()
    entradas: list[Entrada] = []
    for cm in raiz.findall("ColorMap"):
        legenda = {}
        for le in cm.findall("Legend/LegendEntry"):
            legenda[le.get("rgb")] = le.get("tooltip")
        for e in cm.findall("Entries/ColorMapEntry"):
            rgb = tuple(int(v) for v in e.get("rgb").split(","))
            entradas.append(Entrada(
                rgb=rgb,
                transparente=e.get("transparent") == "true",
                nodata=e.get("nodata") == "true",
                valor=e.get("value"),
                fonte=e.get("sourceValue"),
                rotulo=legenda.get(e.get("rgb")),
                mapa=cm.get("title") or "",
            ))
    rgbs = [e.rgb for e in entradas]
    if len(set(rgbs)) != len(rgbs):
        raise ValueError(f"colormap {nome} tem cores repetidas; a inversão seria ambígua")
    return entradas


def intervalo(texto: str) -> tuple[float, float]:
    """Converte '[a,b)', '[a]', 'a' em (a, b). '-INF'/'+INF' viram ±inf."""
    t = texto.strip().strip("[]()")
    partes = [p.strip() for p in t.split(",")]

    def num(p: str) -> float:
        p = p.upper()
        if p in ("-INF", "-INFINITY"):
            return -math.inf
        if p in ("+INF", "INF", "INFINITY"):
            return math.inf
        return float(p)

    if len(partes) == 1:
        v = num(partes[0])
        return v, v
    return num(partes[0]), num(partes[1])


def centro(texto: str, limite_inf: float | None = None, limite_sup: float | None = None) -> float:
    """Centro do intervalo; intervalos abertos usam o limite físico dado."""
    a, b = intervalo(texto)
    if math.isinf(a):
        if limite_inf is None:
            raise ValueError(f"intervalo aberto sem limite físico: {texto}")
        a = limite_inf
    if math.isinf(b):
        if limite_sup is None:
            raise ValueError(f"intervalo aberto sem limite físico: {texto}")
        b = limite_sup
    return (a + b) / 2.0


# ---------------------------------------------------------------------------
# Ladrilhos WMTS → mosaico de ordinais do colormap
# ---------------------------------------------------------------------------

def resolucao(nivel: int) -> float:
    return RES_NIVEL0 / (2 ** nivel)


def dimensoes(nivel: int) -> tuple[int, int, int, int]:
    """(largura, altura, colunas de ladrilhos, linhas de ladrilhos) do globo no nível."""
    r = resolucao(nivel)
    largura = round(360 / r)
    altura = round(180 / r)
    return largura, altura, math.ceil(largura / LADRILHO), math.ceil(altura / LADRILHO)


def url_ladrilho(camada: str, tempo: str, tms: str, nivel: int, linha: int, coluna: int) -> str:
    return f"{WMTS}/{camada}/default/{tempo}/{tms}/{nivel}/{linha}/{coluna}.png"


def caminho_ladrilho(camada: str, tempo: str, nivel: int, linha: int, coluna: int) -> Path:
    return CACHE / "ladrilhos" / camada / tempo / str(nivel) / f"{linha}_{coluna}.png"


class Estatistica:
    """Conta pixels decodificados e os que não tiveram correspondência exata de cor."""

    def __init__(self):
        self.total = 0
        self.inexatos = 0
        self.ladrilhos_ausentes = 0
        self.cores_inexatas: dict[tuple, int] = {}
        self._lock = threading.Lock()

    def somar(self, total, inexatos, cores=None):
        with self._lock:
            self.total += total
            self.inexatos += inexatos
            for c, n in (cores or {}).items():
                self.cores_inexatas[c] = self.cores_inexatas.get(c, 0) + n

    def pct_inexato(self) -> float:
        return 100.0 * self.inexatos / self.total if self.total else 0.0


def _tabela_cor_para_ordinal(entradas: list[Entrada]):
    exatos = {e.rgb: i for i, e in enumerate(entradas)}
    cores = np.array([e.rgb for e in entradas], dtype=np.int32)
    return exatos, cores


def decodificar_ladrilho(caminho: Path, entradas: list[Entrada], est: Estatistica) -> np.ndarray:
    """Devolve um array 512×512 uint8 com o ordinal da entrada do colormap de cada pixel.

    Ladrilho com paleta: índice → cor da paleta → entrada de mesma cor (exata).
    Cores sem correspondência exata vão para a entrada mais próxima (distância RGB) e são contadas.
    Ladrilho RGB(A): mesma busca por cor, pixel a pixel; alfa 0 vira a entrada nodata.
    """
    exatos, cores = _tabela_cor_para_ordinal(entradas)
    im = Image.open(caminho)
    im.load()
    if im.mode == "P":
        idx = np.asarray(im)
        pal = im.getpalette() or []
        n = len(pal) // 3
        usados, contagem = np.unique(idx, return_counts=True)
        lut = np.full(256, SEM_CORRESPONDENCIA, dtype=np.uint8)
        inexatos = 0
        cores_inex = {}
        for u, c in zip(usados.tolist(), contagem.tolist()):
            rgb = tuple(pal[3 * u:3 * u + 3]) if u < n else (0, 0, 0)
            if rgb in exatos:
                lut[u] = exatos[rgb]
            else:
                d = ((cores - np.array(rgb)) ** 2).sum(1)
                lut[u] = int(d.argmin())
                inexatos += c
                cores_inex[rgb] = c
        est.somar(idx.size, inexatos, cores_inex)
        return lut[idx]
    # Imagem sem paleta
    arr = np.asarray(im.convert("RGBA"))
    rgb = arr[..., :3].reshape(-1, 3).astype(np.int32)
    alfa = arr[..., 3].reshape(-1)
    chave = (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]
    unicos, inverso, contagem = np.unique(chave, return_inverse=True, return_counts=True)
    lut = np.empty(len(unicos), dtype=np.uint8)
    inexatos = 0
    cores_inex = {}
    for k, u in enumerate(unicos.tolist()):
        c = ((u >> 16) & 255, (u >> 8) & 255, u & 255)
        if c in exatos:
            lut[k] = exatos[c]
        else:
            d = ((cores - np.array(c)) ** 2).sum(1)
            lut[k] = int(d.argmin())
            inexatos += int(contagem[k])
            cores_inex[c] = int(contagem[k])
    saida = lut[inverso]
    nodata = [i for i, e in enumerate(entradas) if e.nodata]
    if nodata:
        saida[alfa == 0] = nodata[0]
    est.somar(saida.size, inexatos, cores_inex)
    return saida.reshape(arr.shape[:2])


def baixar_mosaico(camada: str, tempo: str, nivel: int, linhas: list[int] | None = None) -> list[tuple]:
    """Baixa (ou acha no cache) os ladrilhos do globo inteiro no nível. Devolve [(linha, coluna, caminho, existe)]."""
    info = capabilities()[camada]
    _, _, ncol, nlin = dimensoes(nivel)
    linhas = list(range(nlin)) if linhas is None else linhas
    pares, chaves = [], []
    for li in linhas:
        for co in range(ncol):
            pares.append((url_ladrilho(camada, tempo, info["tms"], nivel, li, co),
                          caminho_ladrilho(camada, tempo, nivel, li, co)))
            chaves.append((li, co))
    existe = BAIXADOR.baixar_varios(pares)
    return [(li, co, p[1], ok) for (li, co), p, ok in zip(chaves, pares, existe)]


def mosaico_ordinais(camada: str, tempo: str, nivel: int, entradas: list[Entrada], est: Estatistica,
                     linhas: list[int] | None = None, ordinal_ausente: int | None = None) -> np.ndarray:
    """Mosaico do globo (altura × largura do nível) com o ordinal do colormap em cada pixel.

    Linhas de ladrilhos não pedidas (ou ladrilhos 404) ficam com `ordinal_ausente`
    (por padrão, a entrada nodata)."""
    largura, altura, ncol, nlin = dimensoes(nivel)
    if ordinal_ausente is None:
        nd = [i for i, e in enumerate(entradas) if e.nodata]
        ordinal_ausente = nd[0] if nd else SEM_CORRESPONDENCIA
    mos = np.full((nlin * LADRILHO, ncol * LADRILHO), ordinal_ausente, dtype=np.uint8)
    lista = baixar_mosaico(camada, tempo, nivel, linhas)

    def um(item):
        li, co, caminho, ok = item
        if not ok:
            with est._lock:
                est.ladrilhos_ausentes += 1
            return
        mos[li * LADRILHO:(li + 1) * LADRILHO, co * LADRILHO:(co + 1) * LADRILHO] = \
            decodificar_ladrilho(caminho, entradas, est)

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(um, lista))
    return mos[:altura, :largura]


def mosaico_rgba(camada: str, tempo: str, nivel: int) -> np.ndarray:
    """Mosaico RGBA (uint8) do globo para camadas sem colormap (imagens)."""
    largura, altura, ncol, nlin = dimensoes(nivel)
    mos = np.zeros((nlin * LADRILHO, ncol * LADRILHO, 4), dtype=np.uint8)
    lista = baixar_mosaico(camada, tempo, nivel)

    def um(item):
        li, co, caminho, ok = item
        if not ok:
            raise ErroDownload(f"ladrilho ausente: {caminho}")
        im = Image.open(caminho)
        mos[li * LADRILHO:(li + 1) * LADRILHO, co * LADRILHO:(co + 1) * LADRILHO] = np.asarray(im.convert("RGBA"))

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(um, lista))
    return mos[:altura, :largura]


# ---------------------------------------------------------------------------
# Reamostragem para a grade do jogo (DADOS.md)
# ---------------------------------------------------------------------------

def indices_destino(n_origem: int, n_destino: int) -> np.ndarray:
    """Para cada pixel de origem (grade regular no mesmo intervalo), o índice da célula de destino
    que contém o seu centro."""
    centros = (np.arange(n_origem) + 0.5) / n_origem
    return np.minimum((centros * n_destino).astype(np.int64), n_destino - 1)


def inicios_de_bloco(idx: np.ndarray, n_destino: int) -> np.ndarray:
    """Primeiro pixel de origem de cada célula de destino (para np.add.reduceat)."""
    inicios = np.searchsorted(idx, np.arange(n_destino), side="left")
    if np.any(np.diff(inicios) <= 0):
        raise ValueError("célula de destino sem pixel de origem; use um nível mais fino")
    return inicios


def media_por_celula(valores_por_faixa, altura_origem: int, largura_origem: int,
                     largura: int, altura: int) -> tuple[np.ndarray, np.ndarray]:
    """Soma e contagem dos valores válidos (não NaN) de cada célula de destino.

    `valores_por_faixa(y0, y1)` devolve a faixa [y0:y1] (float32, NaN = sem dado) da origem.
    Cada pixel de origem conta na célula que contém o seu centro."""
    ix = indices_destino(largura_origem, largura)
    iy = indices_destino(altura_origem, altura)
    cx = inicios_de_bloco(ix, largura)
    soma_l = np.zeros((altura_origem, largura), dtype=np.float64)
    cont_l = np.zeros((altura_origem, largura), dtype=np.float64)
    passo = 1024
    for y0 in range(0, altura_origem, passo):
        y1 = min(altura_origem, y0 + passo)
        v = valores_por_faixa(y0, y1)
        ok = ~np.isnan(v)
        soma_l[y0:y1] = np.add.reduceat(np.where(ok, v, 0.0).astype(np.float64), cx, axis=1)
        cont_l[y0:y1] = np.add.reduceat(ok.astype(np.float64), cx, axis=1)
    cy = inicios_de_bloco(iy, altura)
    return np.add.reduceat(soma_l, cy, axis=0), np.add.reduceat(cont_l, cy, axis=0)


def amostrar_centros(mos: np.ndarray, largura: int, altura: int) -> np.ndarray:
    """Valor do pixel de origem que contém o centro de cada célula de destino (vizinho mais próximo)."""
    h, w = mos.shape[:2]
    xs = (((np.arange(largura) + 0.5) / largura) * w).astype(np.int64)
    ys = (((np.arange(altura) + 0.5) / altura) * h).astype(np.int64)
    return mos[np.ix_(ys, xs)]


def fracao_em_blocos(mascara: np.ndarray, largura: int, altura: int) -> np.ndarray:
    """Fração de pixels verdadeiros em blocos inteiros (a grade de origem é múltipla da de destino)."""
    h, w = mascara.shape
    if h % altura or w % largura:
        raise ValueError("grade de origem não é múltipla da de destino")
    fy, fx = h // altura, w // largura
    return mascara.reshape(altura, fy, largura, fx).mean(axis=(1, 3))


def mascara_em_amostras(mascara: np.ndarray, largura_origem: int, altura_origem: int, y0: int, y1: int) -> np.ndarray:
    """Leva uma máscara de outra grade (mesmo globo) para as linhas y0:y1 de uma grade de amostras."""
    h, w = mascara.shape
    xs = (((np.arange(largura_origem) + 0.5) / largura_origem) * w).astype(np.int64)
    ys = (((np.arange(y0, y1) + 0.5) / altura_origem) * h).astype(np.int64)
    return mascara[np.ix_(ys, xs)]


# ---------------------------------------------------------------------------
# Preenchimento de lacunas
# ---------------------------------------------------------------------------

def preencher_vizinho(valores: np.ndarray, dominio: np.ndarray, raio_max: float | None = None) -> np.ndarray:
    """Preenche as células do domínio sem dado (NaN) com o valor da célula com dado mais próxima.

    A longitude dá a volta (a coluna 0 é vizinha da última). `raio_max` em células."""
    h, w = valores.shape
    tem = ~np.isnan(valores)
    if not tem.any():
        return valores.copy()
    pad = w // 4
    tem_p = np.concatenate([tem[:, -pad:], tem, tem[:, :pad]], axis=1)
    dist, (iy, ix) = ndimage.distance_transform_edt(~tem_p, return_indices=True)
    iy = iy[:, pad:pad + w]
    ix = (ix[:, pad:pad + w] - pad) % w
    dist = dist[:, pad:pad + w]
    alvo = dominio & ~tem
    if raio_max is not None:
        alvo &= dist <= raio_max
    saida = valores.copy()
    saida[alvo] = valores[iy[alvo], ix[alvo]]
    return saida


def componente_oceanica(agua: np.ndarray) -> np.ndarray:
    """Células de água ligadas ao oceano mundial (maior componente conexa, 8-vizinhança,
    com a longitude dando a volta). O resto são lagos e mares interiores."""
    rotulos, n = ndimage.label(agua, structure=np.ones((3, 3), dtype=bool))
    if n == 0:
        return np.zeros_like(agua)
    pai = np.arange(n + 1)

    def raiz(a):
        while pai[a] != a:
            pai[a] = pai[pai[a]]
            a = pai[a]
        return a

    h = agua.shape[0]
    for y in range(h):
        for dy in (-1, 0, 1):
            y2 = y + dy
            if 0 <= y2 < h and rotulos[y, -1] and rotulos[y2, 0]:
                ra, rb = raiz(rotulos[y, -1]), raiz(rotulos[y2, 0])
                if ra != rb:
                    pai[ra] = rb
    raizes = np.array([raiz(i) for i in range(n + 1)])
    comp = raizes[rotulos]
    tamanhos = np.bincount(comp[agua].ravel())
    return agua & (comp == int(tamanhos.argmax()))


def preencher_temporal(pilha: np.ndarray, dominio: np.ndarray) -> np.ndarray:
    """Para pilhas mensais (12, h, w): preenche cada lacuna com o mês mais próximo (cíclico) que
    tem dado no mesmo pixel; empate entre o mês anterior e o seguinte → média dos dois."""
    saida = pilha.copy()
    n = pilha.shape[0]
    for m in range(n):
        falta = dominio & np.isnan(saida[m])
        for k in range(1, n // 2 + 1):
            if not falta.any():
                break
            a = pilha[(m - k) % n]
            b = pilha[(m + k) % n]
            va, vb = ~np.isnan(a), ~np.isnan(b)
            ambos = falta & va & vb
            so_a = falta & va & ~vb
            so_b = falta & vb & ~va
            saida[m][ambos] = (a[ambos] + b[ambos]) / 2
            saida[m][so_a] = a[so_a]
            saida[m][so_b] = b[so_b]
            falta &= ~(ambos | so_a | so_b)
    return saida


# ---------------------------------------------------------------------------
# Saída PNG (DADOS.md: sem alfa, sem gAMA/iCCP/sRGB)
# ---------------------------------------------------------------------------

def salvar_png_l(arr: np.ndarray, caminho: Path) -> None:
    if arr.dtype != np.uint8 or arr.ndim != 2:
        raise ValueError("esperado uint8 2D")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(caminho.name + ".tmp.png")
    Image.fromarray(arr).save(tmp, format="PNG", optimize=True)  # uint8 2D → modo L
    proibidos = {b"gAMA", b"iCCP", b"sRGB", b"cHRM", b"tRNS"}
    achados = set(blocos_png(tmp)) & proibidos
    if achados:
        raise RuntimeError(f"PNG com blocos proibidos: {achados}")
    os.replace(tmp, caminho)


def blocos_png(caminho: Path) -> list[bytes]:
    dados = Path(caminho).read_bytes()
    assert dados[:8] == b"\x89PNG\r\n\x1a\n"
    pos, tipos = 8, []
    while pos < len(dados):
        n = int.from_bytes(dados[pos:pos + 4], "big")
        tipos.append(dados[pos + 4:pos + 8])
        pos += 12 + n
    return tipos


def montar_atlas(meses: list[np.ndarray]) -> np.ndarray:
    """12 meses em 4 colunas × 3 linhas; mês m na coluna m % 4, linha m // 4."""
    h, w = meses[0].shape
    atlas = np.zeros((3 * h, 4 * w), dtype=np.uint8)
    for m, arr in enumerate(meses):
        li, co = divmod(m, 4)
        atlas[li * h:(li + 1) * h, co * w:(co + 1) * w] = arr
    return atlas


def celula_atlas(atlas: np.ndarray, m: int) -> np.ndarray:
    h, w = atlas.shape[0] // 3, atlas.shape[1] // 4
    li, co = divmod(m, 4)
    return atlas[li * h:(li + 1) * h, co * w:(co + 1) * w]


def pixel(lat: float, lon: float, largura: int, altura: int) -> tuple[int, int]:
    """(linha, coluna) da célula que contém o ponto, na convenção de DADOS.md."""
    x = min(largura - 1, int((lon + 180.0) / 360.0 * largura))
    y = min(altura - 1, int((90.0 - lat) / 180.0 * altura))
    return y, x

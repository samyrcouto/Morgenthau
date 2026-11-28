#!/usr/bin/env python3
"""Natural Earth 1:10m → vetores e território do Morgenthau.

Baixa os shapefiles oficiais (naciscdn.org), guarda em `.cache/pipeline/natural_earth/` e grava,
no formato de `docs/DADOS.md`:

- `vetores/litoral.json`, `vetores/rios.json`, `vetores/lagos.json`, `vetores/cidades.json`, `vetores/regioes.json`
- `territorio/provincias.json`, `territorio/paises.json`, `territorio/fronteiras.json`, `territorio/provincias.png`
- `pipeline/fontes/natural_earth.json` (registro de fontes no formato do `fontes.json`)

Uso:
    /home/user/.venv-morg/bin/python pipeline/natural_earth.py [--saida public/assets] [--so territorio,vetores]

Decisões (ver também o relatório de cada etapa impresso no terminal):
- Províncias = feições admin-1. O raster é desenhado SEM antialias (centro do pixel): primeiro cada país admin-0
  com uma "província-resto" própria, depois as admin-1 por cima. Uma província-resto só entra na lista se
  sobrar algum pixel dela. Todo país tem pelo menos um pixel (o do seu ponto de rótulo).
- Chave de país = ADM0_A3 (igual ao `adm0_a3` do admin-1). `iso3`/`iso2` vêm de ISO_A3_EH/ISO_A2_EH
  (França e Noruega têm ISO_A3 = -99 no Natural Earth).
- Nomes em português: NAME_PT/name_pt do Natural Earth, que mistura grafias de Portugal; uma tabela curta e
  explícita (`TROCAS_PT_BR` e afins) converte para o português do Brasil e corrige erros evidentes da fonte.
- `rotulo` = polo de inacessibilidade (polylabel) do maior polígono (área geodésica), calculado com a longitude
  escalada por cos(latitude) para não distorcer em latitudes altas.
- `area_km2` geodésica no elipsoide WGS84 (pyproj.Geod).
- `bbox` = [oeste, sul, leste, norte]; quando a feição cruza o antimeridiano, oeste > leste (convenção RFC 7946).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import requests
import shapefile  # pyshp
import shapely
from PIL import Image
from pyproj import Geod
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.affinity import scale as escalar
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, shape
from shapely.geometry.polygon import orient
from shapely.ops import linemerge, polylabel, unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I não põe a pasta do script no sys.path
import regras_territorio as R  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache" / "pipeline" / "natural_earth"
SAIDA_PADRAO = RAIZ / "public" / "assets"
FONTES_ARQ = RAIZ / "pipeline" / "fontes" / "natural_earth.json"

URL_BASE = "https://naciscdn.org/naturalearth/10m"
CAMADAS = {
    "paises": ("cultural", ["ne_10m_admin_0_countries"]),
    "provincias": ("cultural", ["ne_10m_admin_1_states_provinces"]),
    # O nome do arquivo mudou entre versões; usa o primeiro que existir.
    "disputadas": ("cultural", ["ne_10m_admin_0_disputed_areas", "ne_10m_admin_0_breakaway_disputed_areas"]),
    "cidades": ("cultural", ["ne_10m_populated_places"]),
    "litoral": ("physical", ["ne_10m_coastline"]),
    "rios": ("physical", ["ne_10m_rivers_lake_centerlines"]),
    "lagos": ("physical", ["ne_10m_lakes"]),
    "regioes_poligonos": ("physical", ["ne_10m_geography_regions_polys"]),
    "regioes_pontos": ("physical", ["ne_10m_geography_regions_points"]),
    "marinhos": ("physical", ["ne_10m_geography_marine_polys"]),
}

# Raster de províncias (DADOS.md): 8192×4096, i = R*256 + G.
LARGURA, ALTURA = 8192, 4096

# Tolerâncias de simplificação (Douglas-Peucker, em graus; 0,01° ≈ 1,1 km de latitude).
TOL_LITORAL = 0.01
TOL_FRONTEIRA = 0.01
TOL_RIO = 0.01
TOL_LAGO = 0.005
TOL_DISPUTADA = 0.005
CASAS = 4

GEOD = Geod(ellps="WGS84")

# ---------------------------------------------------------------------------------------------------------------
# Português do Brasil. O NAME_PT do Natural Earth vem da Wikidata e mistura grafias de Portugal.
# Trocas por palavra inteira, aplicadas a todos os nomes em português (países, províncias, cidades, regiões, águas).
TROCAS_PT_BR = {
    "Quénia": "Quênia", "Irão": "Irã", "Polónia": "Polônia", "Estónia": "Estônia", "Letónia": "Letônia",
    "Roménia": "Romênia", "Arménia": "Armênia", "Eslovénia": "Eslovênia", "Macedónia": "Macedônia",
    "Caledónia": "Caledônia", "Patagónia": "Patagônia", "Iémen": "Iêmen", "Vietname": "Vietnã", "Chéquia": "Tchéquia",
    "Mónaco": "Mônaco", "Madagáscar": "Madagascar", "Benim": "Benin", "Caimão": "Cayman", "Gronelândia": "Groenlândia",
    "Turquemenistão": "Turcomenistão", "Glaciar": "Geleira", "Moscovo": "Moscou", "Teerão": "Teerã",
    "Amesterdão": "Amsterdã", "Helsínquia": "Helsinque", "Copenhaga": "Copenhague", "Bagdade": "Bagdá",
    "Banguecoque": "Bangkok", "Nova Iorque": "Nova York", "Caraíbas": "Caribe", "Canadiano": "Canadense",
    "Andamão": "Andaman", "Himalaias": "Himalaia", "Antárctico": "Antártico", "Antárctida": "Antártica",
    "Antártida": "Antártica", "Ucraína": "Ucrânia", "Saxónia": "Saxônia", "Colónia": "Colônia",
    "Boémia": "Boêmia", "Chechénia": "Chechênia", "Autónoma": "Autônoma", "Autónomo": "Autônomo",
    "Jónicas": "Jônicas", "Sujuão": "Sichuan", "Ispaão": "Isfahan", "Iucatão": "Iucatã", "Assuão": "Assuã",
    "Moçandão": "Musandam", "Arracão": "Rakhine", "Achém": "Aceh",
}
# Correções de país por ADM0_A3 (depois das trocas por palavra). Inclui erros da fonte.
PAISES_PT_BR = {
    "PGA": "Ilhas Spratly",  # NAME_PT da fonte diz "Ilha Wake" (erro do Natural Earth 5.1.1)
    "SXM": "Sint Maarten",  # a fonte dá "São Martinho" também para a parte francesa (MAF)
    "MUS": "Maurício",
    "IRL": "Irlanda",
    "DJI": "Djibuti",
    "SAH": "Saara Ocidental",
    "BLM": "São Bartolomeu",
    "TCA": "Ilhas Turks e Caicos",
    "SPI": "Campo de Gelo Patagônico Sul",
}
# Correções de cidade por (NAME, ADM0_A3).
CIDADES_PT_BR = {
    ("Vatican City", "VAT"): "Cidade do Vaticano", ("Melekeok", "PLW"): "Melekeok", ("Mbabane", "SWZ"): "Mbabane",
    ("Tunis", "TUN"): "Túnis", ("Lusaka", "ZMB"): "Lusaka", ("Dushanbe", "TJK"): "Duchambé",
    ("N'Djamena", "TCD"): "N'Djamena", ("Tbilisi", "GEO"): "Tbilisi", ("Vientiane", "LAO"): "Vientiane",
    ("Brazzaville", "COG"): "Brazzaville", ("Yerevan", "ARM"): "Ierevan", ("Thimphu", "BTN"): "Thimphu",
    ("Sanaa", "YEM"): "Sanaã", ("Tashkent", "UZB"): "Tashkent", ("Mumbai", "IND"): "Mumbai",
    ("New Delhi", "IND"): "Nova Délhi", ("Riyadh", "SAU"): "Riad", ("Bishkek", "KGZ"): "Bishkek",
    ("Kuwait City", "KWT"): "Cidade do Kuwait", ("Monterrey", "MEX"): "Monterrey", ("Konya", "TUR"): "Konya",
    # A capital do Cazaquistão voltou a se chamar Astana em 2022; o Natural Earth 5.1.1 ainda diz Nur-Sultan.
    ("Nur-Sultan", "KAZ"): "Astana",
}
# Correções de regiões e águas por nome original (NAME).
REGIOES_PT_BR = {
    "SRI LANKA": "Sri Lanka", "SOMALI PENINSULA": "Chifre da África", "DECCAN PLATEAU": "Planalto do Decã",
    "MADAGASCAR": "Madagascar", "CANADIAN SHIELD": "Escudo Canadense", "SAHARA": "Saara",
}
# Códigos de país das cidades que não existem no admin-0 (populated places usa outra chave).
CIDADES_PAIS = {"SSD": "SDS", "SJM": "NOR", "TKL": "NZL"}
# name_pt que são só um qualificador solto (pedaço do nome original): usa o name.
PT_GENERICOS = {"Federal", "Nacional", "Capital", "Metropolitana"}


def nomes_provincias(provs) -> dict[str, str | None]:
    """Nome em português de cada admin-1 (por adm1_code).

    Usa name_pt quando ele parece confiável; senão o name original. O name_pt da fonte (rótulos da Wikidata)
    tem erros sistemáticos: o mesmo rótulo para várias províncias diferentes de um país (ex.: 21 municípios da
    Letônia com "Valmiera"), qualificadores soltos ("Federal" para o Distrito Federal) e restos de frase em
    minúscula ("da Madeira", "concelho de Ribeira Brava")."""
    contagem = defaultdict(set)
    for pv in provs:
        r = pv["rec"]
        if r.get("name_pt"):
            contagem[(pv["a3"], r["name_pt"])].add(r.get("name"))
    nomes = {}
    for pv in provs:
        r = pv["rec"]
        npt, nm = r.get("name_pt") or None, r.get("name") or None
        if pv["id"] in R.PROVINCIAS_NOMES:
            nomes[pv["id"]] = R.PROVINCIAS_NOMES[pv["id"]]
        elif not npt or npt[0].islower() or npt in PT_GENERICOS or len(contagem[(pv["a3"], npt)]) > 1:
            nomes[pv["id"]] = nm
        else:
            nomes[pv["id"]] = pt_br(npt)
    return nomes


def iso_3166_2(v):
    """Códigos com '~' são marcadores do Natural Earth para unidades sem código ISO 3166-2 oficial."""
    v = nulo99(v)
    return None if v is None or "~" in v else v


def pt_br(texto: str | None) -> str | None:
    """Aplica as trocas de grafia pt-PT → pt-BR por palavra inteira."""
    if not texto:
        return texto
    for de, para in TROCAS_PT_BR.items():
        if de in texto:
            texto = re.sub(r"(?<!\w)" + re.escape(de) + r"(?!\w)", para, texto)
    return texto


# ---------------------------------------------------------------------------------------------------------------
# Download e leitura


def log(*a):
    print(*a, flush=True)


def baixar(camada: str) -> tuple[Path, str]:
    """Garante o zip da camada no cache e devolve (caminho, data de acesso AAAA-MM-DD)."""
    tema, nomes = CAMADAS[camada]
    CACHE.mkdir(parents=True, exist_ok=True)
    for nome in nomes:
        destino = CACHE / f"{nome}.zip"
        if destino.exists() and zipfile.is_zipfile(destino):
            return destino, dt.date.fromtimestamp(destino.stat().st_mtime).isoformat()
    ultimo_erro = None
    for nome in nomes:
        url = f"{URL_BASE}/{tema}/{nome}.zip"
        destino = CACHE / f"{nome}.zip"
        for tentativa in range(3):
            try:
                log(f"  baixando {url}")
                r = requests.get(url, timeout=300, stream=True)
                if r.status_code in (403, 404):
                    ultimo_erro = f"{url}: HTTP {r.status_code}"
                    break
                r.raise_for_status()
                tmp = destino.with_suffix(".zip.parcial")
                with open(tmp, "wb") as f:
                    for bloco in r.iter_content(1 << 20):
                        f.write(bloco)
                if not zipfile.is_zipfile(tmp):
                    raise IOError(f"{url}: não é um zip válido")
                tmp.rename(destino)
                return destino, dt.date.today().isoformat()
            except (requests.RequestException, IOError) as e:
                ultimo_erro = str(e)
                time.sleep(2 * (tentativa + 1))
        else:
            continue
    raise SystemExit(f"Falha ao baixar a camada {camada}: {ultimo_erro}")


def versao(zip_path: Path) -> str | None:
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if n.endswith("VERSION.txt"):
                return z.read(n).decode("utf-8", "replace").strip()
    return None


def so_poligonos(g):
    """Corrige a geometria (make_valid) e devolve só a parte poligonal (Polygon/MultiPolygon) ou None."""
    if g is None or g.is_empty:
        return None
    if not g.is_valid:
        g = shapely.make_valid(g)
    if isinstance(g, (Polygon, MultiPolygon)):
        return g
    partes = [p for p in getattr(g, "geoms", []) if isinstance(p, (Polygon, MultiPolygon))]
    if not partes:
        return None
    return unary_union(partes)


def ler(zip_path: Path, poligonos: bool = False):
    """Lê o shapefile do zip e devolve [(registro: dict, geometria shapely)]."""
    r = shapefile.Reader(str(zip_path), encoding="utf-8")
    saida = []
    for sr in r.iterShapeRecords():
        rec = sr.record.as_dict()
        if sr.shape.shapeType == shapefile.NULL:
            saida.append((rec, None))
            continue
        g = shape(sr.shape.__geo_interface__)
        if poligonos:
            g = so_poligonos(g)
        saida.append((rec, g))
    r.close()
    return saida


# ---------------------------------------------------------------------------------------------------------------
# Geometria


def partes(g):
    if g is None or g.is_empty:
        return []
    return list(g.geoms) if hasattr(g, "geoms") else [g]


def area_geodesica_km2(g) -> float:
    total = 0.0
    for p in partes(g):
        if isinstance(p, Polygon):
            a, _ = GEOD.geometry_area_perimeter(orient(p, 1.0))
            total += abs(a)
    return total / 1e6


def maior_poligono(g):
    ps = [p for p in partes(g) if isinstance(p, Polygon)]
    if not ps:
        return None
    if len(ps) == 1:
        return ps[0]
    return max(ps, key=area_geodesica_km2)


def rotulo(g) -> list[float] | None:
    """Polo de inacessibilidade do maior polígono, com longitude escalada por cos(lat)."""
    p = maior_poligono(g)
    if p is None:
        return None
    minx, miny, maxx, maxy = p.bounds
    lat0 = (miny + maxy) / 2
    k = max(math.cos(math.radians(lat0)), 0.05)
    pe = escalar(p, xfact=k, yfact=1.0, origin=(0, 0))
    tam = max(pe.bounds[2] - pe.bounds[0], pe.bounds[3] - pe.bounds[1])
    tol = max(tam / 400.0, 1e-4)
    # Simplifica só para acelerar; confere o resultado contra o polígono original.
    ps = pe.simplify(tam / 2000.0, preserve_topology=True) if len(pe.exterior.coords) > 2000 else pe
    try:
        c = polylabel(ps, tolerance=tol)
        x, y = c.x / k, c.y
    except Exception:
        x = y = None
    if x is None or not p.contains(Point(x, y)):
        c = p.representative_point()
        x, y = c.x, c.y
    return [round(x, CASAS), round(y, CASAS)]


def bbox_circular(g) -> list[float] | None:
    """[oeste, sul, leste, norte] com o menor intervalo de longitude que cobre todas as partes.
    Se a feição cruza o antimeridiano, oeste > leste."""
    ps = partes(g)
    if not ps:
        return None
    sul = min(p.bounds[1] for p in ps)
    norte = max(p.bounds[3] for p in ps)
    intervalos = sorted((p.bounds[0], p.bounds[2]) for p in ps)
    unidos = []
    for a, b in intervalos:
        if unidos and a <= unidos[-1][1]:
            unidos[-1][1] = max(unidos[-1][1], b)
        else:
            unidos.append([a, b])
    # Maior lacuna entre intervalos; a lacuna "do antimeridiano" vai do fim do último ao início do primeiro.
    melhor_lacuna = (unidos[0][0] + 360.0) - unidos[-1][1]
    oeste, leste = unidos[0][0], unidos[-1][1]
    for i in range(1, len(unidos)):
        lacuna = unidos[i][0] - unidos[i - 1][1]
        if lacuna > melhor_lacuna:
            melhor_lacuna = lacuna
            oeste, leste = unidos[i][0], unidos[i - 1][1]
    return [round(oeste, CASAS), round(sul, CASAS), round(leste, CASAS), round(norte, CASAS)]


def arredondar(coords) -> list[list[float]]:
    saida = []
    for c in coords:
        p = [round(c[0], CASAS), round(c[1], CASAS)]
        if not saida or p != saida[-1]:
            saida.append(p)
    return saida


def linha_simplificada(coords, tol: float) -> list[list[float]] | None:
    """Douglas-Peucker; anéis fechados que colapsam (ilhotas) caem para tolerâncias menores."""
    coords = list(coords)
    if len(coords) < 2:
        return None
    fechada = coords[0] == coords[-1]
    for t in (tol, tol / 4, 0.0):
        s = LineString(coords).simplify(t, preserve_topology=False) if t > 0 else LineString(coords)
        pts = arredondar(s.coords)
        if fechada and len(pts) >= 4:
            return pts
        if not fechada and len(pts) >= 2:
            return pts
    if not fechada:
        return None
    pts = arredondar(coords)
    return pts if len(pts) >= 3 else None


def poligono_simplificado(p: Polygon, tol: float) -> list | None:
    """[anel externo, buracos...] simplificado (mantém a topologia) e arredondado."""
    s = p.simplify(tol, preserve_topology=True)
    if s.is_empty:
        s = p
    if isinstance(s, MultiPolygon):
        s = max(s.geoms, key=lambda q: q.area)
    externo = arredondar(s.exterior.coords)
    if len(externo) < 4:
        externo = arredondar(p.exterior.coords)
        if len(externo) < 4:
            return None
    aneis = [externo]
    for buraco in s.interiors:
        b = arredondar(buraco.coords)
        if len(b) >= 4:
            aneis.append(b)
    return aneis


def escrever_json(caminho: Path, obj) -> int:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    os.replace(tmp, caminho)
    tam = caminho.stat().st_size
    log(f"  gravado {caminho.relative_to(RAIZ)} ({tam / 1e6:.2f} MB)")
    return tam


def nulo99(v):
    """O Natural Earth usa -99 / '-99' para 'sem valor'."""
    if v in (None, "", "-99", -99, "-099"):
        return None
    return v


# ---------------------------------------------------------------------------------------------------------------
# Vetores


def gerar_litoral(saida: Path, registro: dict):
    zp, _ = baixar("litoral")
    linhas = []
    pts = 0
    for _, g in ler(zp):
        for parte in partes(g):
            c = linha_simplificada(parte.coords, TOL_LITORAL)
            if c:
                linhas.append(c)
                pts += len(c)
    log(f"  litoral: {len(linhas)} linhas, {pts} pontos")
    escrever_json(saida / "vetores" / "litoral.json", {"linhas": linhas})
    registro["vetores/litoral.json"] = {
        "fontes": ["naturalearth"],
        "processo": f"ne_10m_coastline; Douglas-Peucker {TOL_LITORAL}° (~1 km), ilhotas preservadas; {CASAS} casas decimais",
    }


def gerar_rios(saida: Path, registro: dict):
    zp, _ = baixar("rios")
    linhas = []
    for rec, g in ler(zp):
        nome = pt_br(rec.get("name_pt") or rec.get("name") or None)
        for parte in partes(g):
            c = linha_simplificada(parte.coords, TOL_RIO)
            if c:
                linhas.append({"n": nome, "r": rec.get("scalerank"), "c": c})
    log(f"  rios: {len(linhas)} linhas")
    escrever_json(saida / "vetores" / "rios.json", {"linhas": linhas})
    registro["vetores/rios.json"] = {
        "fontes": ["naturalearth"],
        "processo": f"ne_10m_rivers_lake_centerlines (rios e eixos de lagos); nome name_pt, senão name; "
        f"Douglas-Peucker {TOL_RIO}°; {CASAS} casas decimais",
    }


def gerar_lagos(saida: Path, registro: dict):
    zp, _ = baixar("lagos")
    polis = []
    for rec, g in ler(zp, poligonos=True):
        nome = pt_br(rec.get("name_pt") or rec.get("name") or None)
        for p in partes(g):
            if not isinstance(p, Polygon):
                continue
            c = poligono_simplificado(p, TOL_LAGO)
            if c:
                polis.append({"n": nome, "r": rec.get("scalerank"), "c": c})
    log(f"  lagos: {len(polis)} polígonos")
    escrever_json(saida / "vetores" / "lagos.json", {"poligonos": polis})
    registro["vetores/lagos.json"] = {
        "fontes": ["naturalearth"],
        "processo": f"ne_10m_lakes; um item por polígono; nome name_pt, senão name; "
        f"simplificação {TOL_LAGO}° mantendo a topologia; {CASAS} casas decimais",
    }


def gerar_cidades(saida: Path, registro: dict, chaves_paises: set[str]):
    zp, _ = baixar("cidades")
    cidades = []
    sem_pais = defaultdict(int)
    for rec, g in ler(zp):
        a3 = rec["ADM0_A3"]
        a3 = CIDADES_PAIS.get(a3, a3)
        if a3 not in chaves_paises:
            sem_pais[a3] += 1
        nome = CIDADES_PT_BR.get((rec["NAME"], rec["ADM0_A3"])) or pt_br(rec.get("NAME_PT") or rec["NAME"])
        fc = (rec.get("FEATURECLA") or "").lower()
        if rec.get("ADM0CAP") == 1:
            cap = 1
        elif fc.startswith("admin-1"):
            cap = 2
        else:
            cap = 0
        cidades.append({
            "n": nome, "pais": a3, "pop": int(rec["POP_MAX"]) if rec.get("POP_MAX") is not None else None,
            "cap": cap, "lon": round(g.x, CASAS), "lat": round(g.y, CASAS), "r": rec.get("SCALERANK"),
        })
    cidades.sort(key=lambda c: (c["r"], -(c["pop"] or 0)))
    log(f"  cidades: {len(cidades)} (capitais nacionais: {sum(c['cap'] == 1 for c in cidades)}, "
        f"de província: {sum(c['cap'] == 2 for c in cidades)})")
    if sem_pais:
        log(f"  AVISO cidades com país fora do admin-0: {dict(sem_pais)}")
    escrever_json(saida / "vetores" / "cidades.json", {"cidades": cidades})
    registro["vetores/cidades.json"] = {
        "fontes": ["naturalearth"],
        "processo": "ne_10m_populated_places; nome NAME_PT (grafia pt-BR por tabela), senão NAME; cap 1 = ADM0CAP, "
        "cap 2 = FEATURECLA Admin-1 capital/region capital; ordenado por scalerank e população; "
        "SSD→SDS, SJM→NOR, TKL→NZL para casar com o admin-0",
    }


def tipo_rotulo(featurecla: str | None) -> dict:
    te = (featurecla or "").strip() or None
    if te and te not in R.TIPOS_ROTULO:
        log(f"  AVISO tipo de rótulo sem tradução: {te!r}")
    return {"tipo": R.TIPOS_ROTULO.get(te, te), "tipo_en": te}


def gerar_regioes(saida: Path, registro: dict):
    rotulos = []
    zp, _ = baixar("regioes_pontos")
    for rec, g in ler(zp):
        nome = REGIOES_PT_BR.get(rec.get("name")) or pt_br(rec.get("name_pt") or rec.get("name"))
        rotulos.append({"n": nome, **tipo_rotulo(rec.get("featurecla")), "lon": round(g.x, CASAS),
                        "lat": round(g.y, CASAS), "r": rec.get("scalerank")})
    zp, _ = baixar("regioes_poligonos")
    for rec, g in ler(zp, poligonos=True):
        if g is None:
            continue
        nome = REGIOES_PT_BR.get(rec.get("NAME")) or pt_br(rec.get("NAME_PT") or rec.get("NAME"))
        if (pos := rotulo(g)) is None:
            continue
        lon, lat = pos
        rotulos.append({"n": nome, **tipo_rotulo(rec.get("FEATURECLA")), "lon": lon, "lat": lat,
                        "r": rec.get("SCALERANK")})
    zp, _ = baixar("marinhos")
    for rec, g in ler(zp, poligonos=True):
        if g is None or not (rec.get("name") or rec.get("name_pt")):
            continue
        nome = REGIOES_PT_BR.get(rec.get("name")) or pt_br(rec.get("name_pt") or rec.get("name"))
        if (pos := rotulo(g)) is None:
            continue
        lon, lat = pos
        rotulos.append({"n": nome, **tipo_rotulo(rec.get("featurecla")), "lon": lon, "lat": lat,
                        "r": rec.get("scalerank")})
    rotulos.sort(key=lambda r: (r["r"] if r["r"] is not None else 99))
    log(f"  regiões: {len(rotulos)} rótulos")
    escrever_json(saida / "vetores" / "regioes.json", {"rotulos": rotulos})
    registro["vetores/regioes.json"] = {
        "fontes": ["naturalearth"],
        "processo": "ne_10m_geography_regions_points (pontos), ne_10m_geography_regions_polys e "
        "ne_10m_geography_marine_polys (polo de inacessibilidade do maior polígono); nome name_pt (pt-BR por tabela), "
        "senão name; tipo traduzido (featurecla original em tipo_en); águas sem nome descartadas",
    }


# ---------------------------------------------------------------------------------------------------------------
# Território


def carregar_paises():
    zp, _ = baixar("paises")
    paises = []
    for rec, g in ler(zp, poligonos=True):
        a3 = rec["ADM0_A3"]
        nome = PAISES_PT_BR.get(a3) or pt_br(rec.get("NAME_PT") or rec["NAME"])
        paises.append({"a3": a3, "rec": rec, "geom": g, "nome": nome})
    paises.sort(key=lambda p: p["a3"])
    return paises


def carregar_provincias():
    zp, _ = baixar("provincias")
    provs = []
    for rec, g in ler(zp, poligonos=True):
        provs.append({"rec": rec, "geom": g, "a3": rec["adm0_a3"], "id": rec["adm1_code"]})
    provs.sort(key=lambda p: (p["a3"], p["id"]))
    return provs


def pixel_de(lon: float, lat: float) -> tuple[int, int]:
    x = int(math.floor((lon + 180.0) / 360.0 * LARGURA))
    y = int(math.floor((90.0 - lat) / 180.0 * ALTURA))
    return min(max(x, 0), LARGURA - 1), min(max(y, 0), ALTURA - 1)


def centro_pixel(x: int, y: int) -> tuple[float, float]:
    return -180.0 + (x + 0.5) * 360.0 / LARGURA, 90.0 - (y + 0.5) * 180.0 / ALTURA


def vizinhos(x: int, y: int, raio: int):
    """Pixels em anéis crescentes ao redor de (x, y), do mais perto ao mais longe (longitude dá a volta)."""
    yield x, y
    for r in range(1, raio + 1):
        anel = []
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if max(abs(dx), abs(dy)) != r:
                    continue
                yy = y + dy
                if 0 <= yy < ALTURA:
                    anel.append((dx * dx + dy * dy, (x + dx) % LARGURA, yy))
        for _, xx, yy in sorted(anel):
            yield xx, yy


def eh_cidade(pv) -> bool:
    cod = pv["id"]
    if cod in R.CIDADES_EXCLUIR:
        return False
    return cod in R.CIDADES_INCLUIR or (pv["rec"].get("type_en") or "").strip().lower() in R.CIDADE_TIPOS


def geom_unidade(u, por_a3):
    if "_geom" not in u:
        if u["inteiro"] or not u["membros"]:
            u["_geom"] = por_a3[u["pais"]]["geom"]
        elif len(u["membros"]) == 1:
            u["_geom"] = u["membros"][0]["geom"]
        else:
            u["_geom"] = so_poligonos(unary_union([m["geom"] for m in u["membros"] if m["geom"] is not None]))
    return u["_geom"]


def fronteira_comum_km(a, b) -> float:
    """Comprimento (geodésico) da fronteira compartilhada entre dois polígonos."""
    ax0, ay0, ax1, ay1 = a.bounds
    bx0, by0, bx1, by1 = b.bounds
    caixa = (max(ax0, bx0) - 0.01, max(ay0, by0) - 0.01, min(ax1, bx1) + 0.01, min(ay1, by1) + 0.01)
    if caixa[0] > caixa[2] or caixa[1] > caixa[3]:
        return 0.0
    inter = shapely.clip_by_rect(a.boundary, *caixa).intersection(shapely.clip_by_rect(b.boundary, *caixa))
    total = 0.0
    for s in partes(inter):
        for linha in (s.geoms if isinstance(s, MultiLineString) else [s]):
            if isinstance(linha, LineString) and not linha.is_empty:
                total += GEOD.geometry_length(linha)
    return total / 1000.0


def montar_unidades(provs, paises):
    """Agrupa as feições admin-1 nas províncias do jogo (regras em regras_territorio.py).
    Devolve (lista de unidades ordenada, relatório para docs/TERRITORIO.md)."""
    por_a3 = {p["a3"]: p for p in paises}
    nomes = nomes_provincias(provs)
    unidades: dict[str, dict] = {}
    antes = defaultdict(int)

    def unidade(uid, a3, nome, tipo, tipo_en, iso, inteiro=False):
        if uid not in unidades:
            unidades[uid] = {"id": uid, "pais": a3, "n": nome, "tipo": tipo, "tipo_en": tipo_en, "iso": iso,
                             "membros": [], "inteiro": inteiro}
        return unidades[uid]

    for pv in provs:
        a3, r = pv["a3"], pv["rec"]
        antes[a3] += 1
        pais = por_a3[a3]
        if a3 in R.UNIFICAR:
            u = unidade(f"{a3}-pais", a3, pais["nome"], "Província única", "Single province",
                        nulo99(pais["rec"].get("ISO_A2_EH")), inteiro=True)
        elif a3 in R.DISSOLVER and (g := R.DISSOLVER[a3][0](r)) is not None:
            u = unidade(f"{a3}-{g.chave}", a3, g.nome, g.tipo, g.tipo_en, g.iso)
        else:
            te = (r.get("type_en") or "").strip() or None
            u = unidade(pv["id"], a3, nomes[pv["id"]] or pais["nome"], R.TIPOS_PROVINCIA.get(te) if te else None, te,
                        iso_3166_2(r.get("iso_3166_2")))
            if te and te not in R.TIPOS_PROVINCIA:
                log(f"  AVISO tipo sem tradução: {te!r}")
        u["membros"].append(pv)
    # Países sem nenhuma feição admin-1: uma província com o país inteiro.
    for p in paises:
        if antes[p["a3"]] == 0:
            unidade(f"{p['a3']}-pais", p["a3"], p["nome"], "Província única", "Single province",
                    nulo99(p["rec"].get("ISO_A2_EH")), inteiro=True)

    # Cidades → província vizinha do mesmo país com a maior fronteira comum (ou a mais próxima, se não houver).
    cidades = [u for u in unidades.values()
               if len(u["membros"]) == 1 and not u["inteiro"] and eh_cidade(u["membros"][0])]
    ids_cidade = {u["id"] for u in cidades}
    fusoes = []
    for c in sorted(cidades, key=lambda u: (u["pais"], u["id"])):
        gc = geom_unidade(c, por_a3)
        candidatas = [u for u in unidades.values() if u["pais"] == c["pais"] and u["id"] not in ids_cidade]
        if not candidatas:
            log(f"  AVISO cidade {c['id']} sem outra província no país; fica como está")
            continue
        perto = [u for u in candidatas if geom_unidade(u, por_a3).envelope.buffer(0.05).intersects(gc)]
        medidas = sorted(((fronteira_comum_km(gc, geom_unidade(u, por_a3)), u["id"]) for u in perto), reverse=True)
        if medidas and medidas[0][0] > 0.05:
            km, alvo_id = medidas[0]
            criterio = f"maior fronteira comum ({km:.0f} km)"
        else:
            dist = sorted((gc.distance(geom_unidade(u, por_a3)), u["id"]) for u in candidatas)
            alvo_id = dist[0][1]
            criterio = "sem vizinha no país; a mais próxima"
        alvo = unidades[alvo_id]
        alvo["membros"] += c["membros"]
        alvo.pop("_geom", None)
        cod = c["membros"][0]["id"]
        motivo = R.CIDADES_INCLUIR.get(cod) or f"tipo {c['membros'][0]['rec'].get('type_en')}"
        fusoes.append({"pais": c["pais"], "id": cod, "n": c["n"], "destino": alvo["id"], "destino_n": alvo["n"],
                       "criterio": criterio, "motivo": motivo})
        del unidades[c["id"]]

    lista = sorted(unidades.values(), key=lambda u: (u["pais"], u["id"]))
    depois = defaultdict(int)
    for u in lista:
        depois[u["pais"]] += 1
    relatorio = {"antes": dict(antes), "depois": dict(depois), "fusoes": fusoes}
    return lista, relatorio


def resolver_restos(img, temp_pais, a3_do_indice, unidades_do_pais, inteiro_do_pais, mais_proxima):
    """Pixels do admin-0 que nenhuma admin-1 cobriu: vão para a província mais próxima do mesmo país
    (transformada de distância), ou para a província única do país quando ele não tem admin-1."""
    from scipy import ndimage

    movidos = {}
    for a3, temp in temp_pais.items():
        mascara = img == temp
        n = int(mascara.sum())
        if n == 0:
            continue
        if a3 in inteiro_do_pais:
            img[mascara] = inteiro_do_pais[a3]
            continue
        ys, xs = np.nonzero(mascara)
        proprias = np.zeros(len(a3_do_indice), dtype=bool)
        proprias[unidades_do_pais[a3]] = True
        margem = 16
        while True:
            y0, y1 = max(ys.min() - margem, 0), min(ys.max() + margem + 1, ALTURA)
            x0, x1 = max(xs.min() - margem, 0), min(xs.max() + margem + 1, LARGURA)
            janela = img[y0:y1, x0:x1]
            alvo = proprias[janela]
            if alvo.any() or margem >= 512:
                break
            margem *= 2
        if not alvo.any():
            # Províncias do país ainda sem pixel perto (ilhotas): decide pela geometria, pixel a pixel.
            for y, x in zip(ys, xs):
                img[y, x] = mais_proxima(a3, *centro_pixel(int(x), int(y)))
            movidos[a3] = n
            continue
        _, (iy, ix) = ndimage.distance_transform_edt(~alvo, return_indices=True)
        m = mascara[y0:y1, x0:x1]
        janela[m] = janela[iy[m], ix[m]]
        movidos[a3] = n
    return movidos


def gerar_territorio(saida: Path, registro: dict):
    t0 = time.time()
    paises = carregar_paises()
    provs = carregar_provincias()
    por_a3 = {p["a3"]: p for p in paises}
    for pv in provs:
        if pv["a3"] not in por_a3:
            raise SystemExit(f"admin-1 {pv['id']} aponta para país inexistente {pv['a3']}")
    unidades, relatorio = montar_unidades(provs, paises)
    total = len(unidades)
    log(f"  admin-0: {len(paises)} países; admin-1: {len(provs)} feições → {total} províncias "
        f"({len(relatorio['fusoes'])} cidades fundidas) ({time.time() - t0:.1f} s)")

    indice_de = {}
    unidades_do_pais = defaultdict(list)
    inteiro_do_pais = {}
    for i, u in enumerate(unidades, start=1):
        u["idx"] = i
        indice_de[u["id"]] = i
        unidades_do_pais[u["pais"]].append(i)
        if not u["membros"]:
            inteiro_do_pais[u["pais"]] = i
    for u in unidades:  # país unificado: as sobras do admin-0 também são dele
        if u["inteiro"]:
            inteiro_do_pais[u["pais"]] = u["idx"]
    assert total < 60000
    temp_pais = {p["a3"]: 60000 + k for k, p in enumerate(paises)}
    a3_do_indice = np.empty(60000 + len(paises), dtype=object)
    for u in unidades:
        a3_do_indice[u["idx"]] = u["pais"]
    for a3, t in temp_pais.items():
        a3_do_indice[t] = a3

    # 1) Raster: países (provisório) e depois as feições admin-1 com o índice da sua província. Centro do pixel.
    transf = from_origin(-180.0, 90.0, 360.0 / LARGURA, 180.0 / ALTURA)
    img = rasterize(((p["geom"], temp_pais[p["a3"]]) for p in paises if p["geom"] is not None),
                    out_shape=(ALTURA, LARGURA), transform=transf, fill=0, all_touched=False, dtype="uint16")
    rasterize(((m["geom"], u["idx"]) for u in unidades for m in u["membros"] if m["geom"] is not None),
              out=img, transform=transf, all_touched=False)
    def mais_proxima(a3, lon, lat):
        pt = Point(lon, lat)
        return min(unidades_do_pais[a3], key=lambda i: geom_unidade(unidades[i - 1], por_a3).distance(pt))

    movidos = resolver_restos(img, temp_pais, a3_do_indice, unidades_do_pais, inteiro_do_pais, mais_proxima)
    assert int(img.max()) <= total, "sobrou índice provisório no raster"
    relatorio["restos"] = movidos
    log(f"  rasterizado; sobras do admin-0 levadas à província mais próxima: {movidos} ({time.time() - t0:.1f} s)")

    # 2) Geometria, rótulo, área e bbox de cada província.
    for u in unidades:
        g = geom_unidade(u, por_a3)
        u["rotulo"] = rotulo(g)
        u["bbox"] = bbox_circular(g)
        if u["inteiro"]:
            u["area_km2"] = area_geodesica_km2(g)
        else:
            u["area_km2"] = sum(area_geodesica_km2(m["geom"]) for m in u["membros"] if m["geom"] is not None)
    for p in paises:
        p["rotulo"] = rotulo(p["geom"])
    log(f"  rótulos calculados ({time.time() - t0:.1f} s)")

    contagem = np.bincount(img.ravel(), minlength=total + 1).astype(np.int64)
    travado = set()

    def pode_tomar(x, y, mesmo_pais: str | None) -> bool:
        if (x, y) in travado:
            return False
        dono = int(img[y, x])
        if dono == 0:
            return True
        if contagem[dono] < 2:
            return False
        return mesmo_pais is None or a3_do_indice[dono] == mesmo_pais

    def forcar(x, y, indice):
        contagem[int(img[y, x])] -= 1
        img[y, x] = indice
        contagem[indice] += 1
        travado.add((x, y))

    # 3) Todo país tem pelo menos um pixel: o do seu ponto de rótulo (ou o vizinho livre mais perto).
    forcados_pais = []
    for p in sorted(paises, key=lambda q: area_geodesica_km2(q["geom"]) if q["geom"] is not None else 0):
        indices = unidades_do_pais[p["a3"]]
        if contagem[indices].sum() > 0 or p["rotulo"] is None:
            continue
        lon, lat = p["rotulo"]
        pt = Point(lon, lat)
        alvo = indices[0]
        for i in indices:
            if geom_unidade(unidades[i - 1], por_a3).covers(pt):
                alvo = i
                break
        else:
            alvo = max(indices, key=lambda i: unidades[i - 1]["area_km2"])
        for x, y in vizinhos(*pixel_de(lon, lat), 4):
            if pode_tomar(x, y, None):
                forcar(x, y, alvo)
                forcados_pais.append(p["a3"])
                break
        else:
            log(f"  AVISO país {p['a3']} ficou sem pixel")
    log(f"  países com pixel forçado ({len(forcados_pais)}): {', '.join(sorted(forcados_pais))}")

    # 4) Províncias sem pixel: o pixel do rótulo, se estiver no mar ou no próprio país (sem tirar o último de outra).
    forcadas = 0
    for u in sorted(unidades, key=lambda q: -q["area_km2"]):
        if contagem[u["idx"]] > 0 or u["rotulo"] is None:
            continue
        for x, y in vizinhos(*pixel_de(*u["rotulo"]), 2):
            if pode_tomar(x, y, u["pais"]):
                forcar(x, y, u["idx"])
                forcadas += 1
                break
    sem_pixel = [u["id"] for u in unidades if contagem[u["idx"]] == 0]
    log(f"  províncias com pixel forçado: {forcadas}; ainda sem pixel: {len(sem_pixel)} {sem_pixel}")

    # 5) provincias.json
    lista: list = [None]
    for u in unidades:
        lista.append({
            "id": u["id"], "n": u["n"], "pais": u["pais"], "tipo": u["tipo"], "tipo_en": u["tipo_en"], "iso": u["iso"],
            "area_km2": round(u["area_km2"], 1), "rotulo": u["rotulo"], "bbox": u["bbox"],
            "partes": [m["id"] for m in u["membros"]],
        })
    escrever_json(saida / "territorio" / "provincias.json", lista)

    # 6) paises.json
    soberano_de = {}
    for p in paises:
        if p["rec"].get("HOMEPART") == 1:
            soberano_de.setdefault(p["rec"]["SOV_A3"], p["a3"])
    for p in paises:
        if p["rec"]["SOV_A3"] == p["a3"]:
            soberano_de.setdefault(p["a3"], p["a3"])
    saida_paises = {}
    for p in paises:
        r = p["rec"]
        tipo_en = r["TYPE"]
        soberano = soberano_de.get(r["SOV_A3"]) or r["SOV_A3"]
        if p["a3"] in R.SOBERANIA:
            soberano, tipo_en = R.SOBERANIA[p["a3"]][:2]
        saida_paises[p["a3"]] = {
            "n": p["nome"], "n_en": r["NAME"], "iso2": nulo99(r.get("ISO_A2_EH")), "iso3": nulo99(r.get("ISO_A3_EH")),
            "soberano": soberano, "tipo": R.TIPOS_PAIS[tipo_en], "tipo_en": tipo_en,
            "cor": R.CORES[p["a3"]][0] if p["a3"] in R.CORES else r["MAPCOLOR9"],
            "rotulo": p["rotulo"], "bbox": bbox_circular(p["geom"]),
            "area_km2": round(area_geodesica_km2(p["geom"]), 1), "provincias": unidades_do_pais[p["a3"]],
        }
    escrever_json(saida / "territorio" / "paises.json", saida_paises)

    # 7) provincias.png: i = R*256 + G, B = 0. Sem alfa e sem chunks de cor.
    rgb = np.zeros((ALTURA, LARGURA, 3), dtype=np.uint8)
    rgb[..., 0] = (img >> 8).astype(np.uint8)
    rgb[..., 1] = (img & 0xFF).astype(np.uint8)
    im = Image.fromarray(rgb)
    assert im.mode == "RGB"
    caminho_png = saida / "territorio" / "provincias.png"
    caminho_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(caminho_png, optimize=True)
    log(f"  gravado {caminho_png.relative_to(RAIZ)} ({caminho_png.stat().st_size / 1e6:.2f} MB)")

    escrever_territorio_md(relatorio, provs, total, saida_paises, por_a3)

    registro["territorio/provincias.png"] = {
        "fontes": ["naturalearth"],
        "processo": f"{LARGURA}×{ALTURA} equiretangular; rasterização pelo centro do pixel (sem antialias) das feições "
        "admin-1 com o índice da província do jogo (regras de docs/TERRITORIO.md); partes do admin-0 sem admin-1 vão "
        "para a província mais próxima do mesmo país; país sem pixel recebe o pixel do seu rótulo; província sem pixel "
        "recebe o pixel do rótulo se ele estiver no mar ou no próprio país; i = R*256+G, B = 0",
    }
    registro["territorio/provincias.json"] = {
        "fontes": ["naturalearth"],
        "processo": "províncias equivalentes a estados a partir do admin-1 (dissolução por region/region_cod do NE ou "
        "tabela; territórios minúsculos numa província; cidades fundidas à vizinha com maior fronteira comum), regras "
        "em pipeline/regras_territorio.py e docs/TERRITORIO.md; partes = adm1_code originais; nomes e tipos em pt-BR; "
        "área geodésica WGS84; rótulo = polylabel do maior polígono; bbox com oeste > leste quando cruza o antimeridiano",
    }
    registro["territorio/paises.json"] = {
        "fontes": ["naturalearth"],
        "processo": "ne_10m_admin_0_countries, chave ADM0_A3; nome NAME_PT com grafia pt-BR por tabela; tipo traduzido "
        "(original em tipo_en); iso2/iso3 de ISO_A2_EH/ISO_A3_EH; soberano = ADM0_A3 da parte principal do SOV_A3, "
        "exceto a Palestina (PSX), tratada como país soberano por decisão do projeto; cor = MAPCOLOR9",
    }
    estat = {"provincias": total, "admin1": len(provs), "sem_pixel": sem_pixel, "paises_forcados": forcados_pais,
             "relatorio": relatorio}
    return paises, estat


def checagem_por_dados(provs) -> dict[str, str]:
    """Países com > 30 unidades e mediana < 5.000 km², ou com tipos municipais/distritais/paroquiais."""
    import statistics

    por = defaultdict(list)
    for pv in provs:
        por[pv["a3"]].append(pv)
    gatilhos = ("municip", "district", "commune", "parish", "quarter", "borough", "canton")
    saida = {}
    for a3, ps in por.items():
        areas = [area_geodesica_km2(p["geom"]) for p in ps if p["geom"] is not None]
        med = statistics.median(areas) if areas else 0
        tipos = {(p["rec"].get("type_en") or "").lower() for p in ps}
        motivos = []
        if len(ps) > 30 and med < 5000:
            motivos.append(f"{len(ps)} unidades, mediana {med:,.0f} km²".replace(",", "."))
        achados = sorted({g for t in tipos for g in gatilhos if g in t})
        if achados:
            motivos.append("tipos " + "/".join(achados))
        if motivos:
            saida[a3] = "; ".join(motivos)
    return saida


def escrever_territorio_md(rel, provs, total, paises_out, por_a3):
    n_adm1 = len(provs)
    gatilho = checagem_por_dados(provs)
    nome = {a3: p["nome"] for a3, p in por_a3.items()}
    antes, depois = rel["antes"], rel["depois"]
    linhas = [
        "# Território: províncias do jogo",
        "",
        "> Gerado por `pipeline/natural_earth.py` a partir das regras de `pipeline/regras_territorio.py`. Não edite à mão.",
        "",
        "As províncias partem do admin-1 do Natural Earth 10m (4.596 feições), com três ajustes para que uma",
        "província seja equivalente a um estado ou região:",
        "",
        "1. **Equivalência a estados.** Onde o admin-1 é um nível abaixo (municípios, departamentos, províncias dentro de",
        "   regiões), as feições são dissolvidas na subdivisão equivalente, pelos atributos do próprio NE",
        "   (`region`, `region_cod`, `geonunit`) ou por tabela explícita.",
        "2. **Territórios minúsculos** (cidades-Estado, microestados, ilhas com subdivisões de poucos km²) viram uma",
        "   província só.",
        "3. **Cidades não têm província própria.** Uma unidade que é cidade (pelo tipo do NE ou por tabela) é fundida à",
        "   província vizinha do mesmo país com a maior fronteira comum; sem vizinha (enclaves, ilhas), vai para a mais",
        "   próxima do mesmo país. A cidade continua em `vetores/cidades.json`.",
        "",
        "Partes de um país que nenhuma feição admin-1 cobre vão para a província mais próxima do mesmo país; países sem",
        "nenhum admin-1 viram uma província única. Em `provincias.json`, `partes` lista os `adm1_code` originais.",
        "",
        f"**Total:** {n_adm1} feições admin-1 → **{total} províncias**.",
        "",
        "## Palestina",
        "",
        "Por decisão do projeto, a Palestina (`PSX`) é um país soberano: `soberano = \"PSX\"`, tipo \"País soberano\".",
        "No Natural Earth 5.1.1 ela aparece como `Indeterminate`, com `SOV_A3 = IS1`. Suas províncias são a",
        "Cisjordânia (`WEB+00?`) e a Faixa de Gaza (`GAZ+00?`). As áreas disputadas com Israel continuam em",
        "`fronteiras.json` → `disputadas`.",
        "",
        "## 1. Países com províncias agrupadas",
        "",
        "| País | Antes | Depois | Decisão |",
        "| --- | ---: | ---: | --- |",
    ]
    for a3, (_, motivo) in sorted(R.DISSOLVER.items()):
        linhas.append(f"| {nome[a3]} (`{a3}`) | {antes.get(a3, 0)} | {depois.get(a3, 0)} | {motivo} |")
    linhas += ["", "## 2. Territórios com uma província só", "", "| País | Antes | Motivo |", "| --- | ---: | --- |"]
    for a3, motivo in sorted(R.UNIFICAR.items()):
        linhas.append(f"| {nome[a3]} (`{a3}`) | {antes.get(a3, 0)} | {motivo} |")
    linhas += ["", "## 3. Cidades fundidas", "",
               "| País | Cidade (adm1_code) | Fundida em | Critério | Por quê |", "| --- | --- | --- | --- | --- |"]
    for f in sorted(rel["fusoes"], key=lambda f: (nome[f["pais"]], f["n"])):
        linhas.append(f"| {nome[f['pais']]} | {f['n']} (`{f['id']}`) | {f['destino_n']} (`{f['destino']}`) | "
                      f"{f['criterio']} | {f['motivo']} |")
    linhas += ["", "Unidades com tipo de cidade no NE que **não** são fundidas (tipo errado na fonte):", ""]
    for cod, motivo in sorted(R.CIDADES_EXCLUIR.items()):
        linhas.append(f"- `{cod}`: {motivo}")
    linhas += ["", "## 4. Checagem por dados", "",
               "Países com mais de 30 unidades e área mediana abaixo de 5.000 km², ou com tipos municipais, distritais,",
               "paroquiais (e afins). A decisão de cada um:", "",
               "| País | Gatilho | Antes | Depois | Decisão |", "| --- | --- | ---: | ---: | --- |"]
    for a3, motivo in sorted(gatilho.items(), key=lambda x: nome[x[0]]):
        if a3 in R.DISSOLVER:
            dec = "agrupado (seção 1)"
        elif a3 in R.UNIFICAR:
            dec = "uma província (seção 2)"
        elif a3 in R.MANTIDOS:
            dec = "mantido: " + R.MANTIDOS[a3]
        else:
            dec = "mantido (sem decisão registrada)"
            log(f"  AVISO {a3} acusado pela checagem sem decisão em regras_territorio.py")
        linhas.append(f"| {nome[a3]} (`{a3}`) | {motivo} | {antes.get(a3, 0)} | {depois.get(a3, 0)} | {dec} |")
    alterados = sorted(a3 for a3 in set(antes) | set(depois) if antes.get(a3, 0) != depois.get(a3, 0))
    linhas += ["", "## 5. Províncias por país alterado", "", "| País | Antes | Depois |", "| --- | ---: | ---: |"]
    for a3 in alterados:
        linhas.append(f"| {nome[a3]} (`{a3}`) | {antes.get(a3, 0)} | {depois.get(a3, 0)} |")
    if rel.get("restos"):
        linhas += ["", "## 6. Partes sem admin-1", "",
                   "Pixels do admin-0 sem feição admin-1, levados à província mais próxima do mesmo país:", ""]
        for a3, n in sorted(rel["restos"].items()):
            linhas.append(f"- {nome[a3]} (`{a3}`): {n} pixel(s)")
    linhas.append("")
    destino = RAIZ / "docs" / "TERRITORIO.md"
    destino.write_text("\n".join(linhas), encoding="utf-8")
    log(f"  gravado {destino.relative_to(RAIZ)}")


def gerar_fronteiras(saida: Path, registro: dict, paises=None):
    t0 = time.time()
    if paises is None:
        paises = carregar_paises()
    validos = [p for p in paises if p["geom"] is not None]
    geoms = [p["geom"] for p in validos]
    arvore = shapely.STRtree(geoms)
    pares = arvore.query(geoms, predicate="intersects")
    linhas, pares_saida = [], []
    for i, j in zip(*pares):
        if i >= j:
            continue
        a, b = geoms[i], geoms[j]
        ax0, ay0, ax1, ay1 = a.bounds
        bx0, by0, bx1, by1 = b.bounds
        caixa = (max(ax0, bx0) - 0.01, max(ay0, by0) - 0.01, min(ax1, bx1) + 0.01, min(ay1, by1) + 0.01)
        ba = shapely.clip_by_rect(a.boundary, *caixa)
        bb = shapely.clip_by_rect(b.boundary, *caixa)
        inter = ba.intersection(bb)
        segs = [s for s in partes(inter) if isinstance(s, LineString) and not s.is_empty]
        segs += [s for m in partes(inter) if isinstance(m, MultiLineString) for s in m.geoms]
        if not segs:
            continue
        unidas = linemerge(MultiLineString(segs)) if len(segs) > 1 else segs[0]
        par = sorted([validos[i]["a3"], validos[j]["a3"]])
        for s in partes(unidas):
            c = linha_simplificada(s.coords, TOL_FRONTEIRA)
            if c and len(c) >= 2:
                linhas.append(c)
                pares_saida.append(par)
    log(f"  fronteiras: {len(linhas)} arcos entre {len({tuple(p) for p in pares_saida})} pares de países "
        f"({time.time() - t0:.1f} s)")

    zp, _ = baixar("disputadas")
    nomes_en = {}
    for p in paises:
        for campo in ("NAME", "NAME_LONG", "ADMIN", "NAME_EN"):
            if p["rec"].get(campo):
                nomes_en.setdefault(p["rec"][campo], p["nome"])
    disputadas, sem_traducao = [], set()
    for rec, g in ler(zp, poligonos=True):
        if g is None:
            continue
        nome = pt_br(rec.get("NAME_PT") or rec.get("NAME"))
        nota, ok = R.traduzir_nota(nulo99(rec.get("NOTE_BRK")) or None, nomes_en)
        if not ok:
            sem_traducao.add(nota)
        for p in partes(g):
            if not isinstance(p, Polygon):
                continue
            c = poligono_simplificado(p, TOL_DISPUTADA)
            if c:
                item = {"n": nome, "nota": nota, "c": c}
                if not ok:
                    item["idioma"] = "en"
                disputadas.append(item)
    if sem_traducao:
        log(f"  AVISO notas sem tradução (marcadas idioma=en): {sorted(sem_traducao)}")
    log(f"  áreas disputadas: {len(disputadas)} polígonos")
    escrever_json(saida / "territorio" / "fronteiras.json",
                  {"linhas": linhas, "paises": pares_saida, "disputadas": disputadas})
    registro["territorio/fronteiras.json"] = {
        "fontes": ["naturalearth"],
        "processo": "linhas: arcos compartilhados entre países vizinhos do ne_10m_admin_0_countries (interseção das "
        f"fronteiras), Douglas-Peucker {TOL_FRONTEIRA}° (~1 km) com extremos preservados; paises[i] = par ADM0_A3 do "
        f"arco linhas[i]; disputadas: ne_10m_admin_0_disputed_areas, um item por polígono, {TOL_DISPUTADA}°, nota "
        "(NOTE_BRK) traduzida por regras explícitas",
    }


# ---------------------------------------------------------------------------------------------------------------
# Verificação


def verificar(saida: Path):
    """Decodifica o PNG e confere pontos conhecidos."""
    log("verificação:")
    img = np.asarray(Image.open(saida / "territorio" / "provincias.png"))
    assert img.shape == (ALTURA, LARGURA, 3), img.shape
    idx = img[..., 0].astype(np.int32) * 256 + img[..., 1]
    assert int(img[..., 2].max()) == 0
    lista = json.load(open(saida / "territorio" / "provincias.json", encoding="utf-8"))
    paises = json.load(open(saida / "territorio" / "paises.json", encoding="utf-8"))
    assert lista[0] is None and int(idx.max()) == len(lista) - 1
    contagem = np.bincount(idx.ravel(), minlength=len(lista))
    falhas = 0
    casos = [
        ("Brasília", -47.88, -15.79, "BRA-1294"),  # Distrito Federal fundido a Goiás
        ("São Paulo (capital)", -46.63, -23.55, "BRA-1311"),
        ("Paris", 2.35, 48.86, "FRA-ile-de-france"),
        ("Milão", 9.19, 45.46, "ITA-lombardia"),
        ("Barcelona", 2.17, 41.39, "ESP-cataluna"),
        ("Londres", -0.13, 51.51, "GBR-london"),
        ("Cidade do México", -99.13, 19.43, "MEX-2731"),  # Distrito Federal fundido ao Estado do México
        ("Buenos Aires (cidade)", -58.44, -34.61, "ARG-1295"),
        ("Liubliana", 14.51, 46.05, "SVN-osrednjeslovenska"),
        ("Ramallah", 35.20, 31.90, "WEB+00?"),
        ("Gaza", 34.45, 31.50, "GAZ+00?"),
        ("Rio de Janeiro", -43.2, -22.9, "BRA-627"),
        ("Oceano Atlântico (0, -30)", -30.0, 0.0, None),
        ("Oceano Pacífico (-150, -20)", -150.0, -20.0, None),
    ]
    for nome, lon, lat, esperado in casos:
        x, y = pixel_de(lon, lat)
        i = int(idx[y, x])
        p = lista[i] if i else None
        obtido = p["id"] if p else None
        ok = obtido == esperado
        falhas += not ok
        log(f"  {'ok ' if ok else 'ERRO'} {nome}: índice {i} → {obtido} {p['n'] + ' (' + p['pais'] + ')' if p else '(água)'}")
    for a3 in ("VAT", "MCO", "SMR", "LIE", "AND", "MLT", "SGP", "NRU", "TUV", "MDV", "PCN", "BHR"):
        px = int(sum(contagem[i] for i in paises[a3]["provincias"]))
        falhas += px == 0
        log(f"  {'ok ' if px else 'ERRO'} {a3} {paises[a3]['n']}: {px} pixel(s)")
    for i in (paises["PSX"]["provincias"]):
        log(f"  {lista[i]['id']} {lista[i]['n']} → país {lista[i]['pais']}, soberano {paises['PSX']['soberano']}, "
            f"{paises['PSX']['tipo']}")
    falhas += paises["PSX"]["soberano"] != "PSX"
    sem = [a3 for a3, p in paises.items() if sum(contagem[i] for i in p["provincias"]) == 0]
    falhas += bool(sem)
    log(f"  países sem pixel: {sem or 'nenhum'}")
    log(f"  províncias: {len(lista) - 1}; com pixel: {int((contagem[1:] > 0).sum())}")
    if falhas:
        raise SystemExit(f"verificação falhou em {falhas} caso(s)")


# ---------------------------------------------------------------------------------------------------------------


def gravar_fontes(registro: dict):
    zp, acesso = baixar("paises")
    ver = versao(zp) or "?"
    dados = {}
    if FONTES_ARQ.exists():
        try:
            dados = json.load(open(FONTES_ARQ, encoding="utf-8"))
        except json.JSONDecodeError:
            dados = {}
    dados.setdefault("fontes", {})["naturalearth"] = {
        "nome": f"Natural Earth 1:10m (vetores culturais e físicos), versão {ver}",
        "org": "Natural Earth (NACIS)",
        "url": "https://www.naturalearthdata.com/downloads/10m-cultural-vectors/",
        "licenca": "Domínio público",
        "citacao": f"Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com (v{ver}).",
        "acesso": acesso,
    }
    dados.setdefault("arquivos", {}).update(registro)
    FONTES_ARQ.parent.mkdir(parents=True, exist_ok=True)
    with open(FONTES_ARQ, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
        f.write("\n")
    log(f"  gravado {FONTES_ARQ.relative_to(RAIZ)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--saida", type=Path, default=SAIDA_PADRAO, help="pasta public/assets")
    ap.add_argument("--so", default="vetores,territorio,fronteiras",
                    help="etapas separadas por vírgula: vetores, territorio, fronteiras, verificar")
    args = ap.parse_args()
    etapas = set(args.so.split(","))
    saida = args.saida.resolve()
    registro: dict = {}
    t0 = time.time()
    for camada in CAMADAS:
        baixar(camada)
    paises = None
    if "vetores" in etapas:
        log("vetores:")
        gerar_litoral(saida, registro)
        gerar_rios(saida, registro)
        gerar_lagos(saida, registro)
        chaves = {p["a3"] for p in carregar_paises()}
        gerar_cidades(saida, registro, chaves)
        gerar_regioes(saida, registro)
    if "territorio" in etapas:
        log("território:")
        paises, estat = gerar_territorio(saida, registro)
    if "fronteiras" in etapas:
        log("fronteiras:")
        gerar_fronteiras(saida, registro, paises)
    if registro:
        gravar_fontes(registro)
    if "territorio" in etapas or "verificar" in etapas:
        verificar(saida)
    log(f"pronto em {time.time() - t0:.0f} s")


if __name__ == "__main__":
    sys.exit(main())

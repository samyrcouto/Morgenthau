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
# Províncias cujo name_pt da fonte está truncado ou errado (por adm1_code).
PROVINCIAS_PT_BR = {"BRA-599": "Distrito Federal", "DOM-1985": "Distrito Nacional", "ARG-1302": "La Rioja"}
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
        if pv["id"] in PROVINCIAS_PT_BR:
            nomes[pv["id"]] = PROVINCIAS_PT_BR[pv["id"]]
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


def gerar_regioes(saida: Path, registro: dict):
    rotulos = []
    zp, _ = baixar("regioes_pontos")
    for rec, g in ler(zp):
        nome = REGIOES_PT_BR.get(rec.get("name")) or pt_br(rec.get("name_pt") or rec.get("name"))
        rotulos.append({"n": nome, "tipo": rec.get("featurecla"), "lon": round(g.x, CASAS), "lat": round(g.y, CASAS),
                        "r": rec.get("scalerank")})
    zp, _ = baixar("regioes_poligonos")
    for rec, g in ler(zp, poligonos=True):
        if g is None:
            continue
        nome = REGIOES_PT_BR.get(rec.get("NAME")) or pt_br(rec.get("NAME_PT") or rec.get("NAME"))
        if (pos := rotulo(g)) is None:
            continue
        lon, lat = pos
        rotulos.append({"n": nome, "tipo": rec.get("FEATURECLA"), "lon": lon, "lat": lat, "r": rec.get("SCALERANK")})
    zp, _ = baixar("marinhos")
    for rec, g in ler(zp, poligonos=True):
        if g is None or not (rec.get("name") or rec.get("name_pt")):
            continue
        nome = REGIOES_PT_BR.get(rec.get("name")) or pt_br(rec.get("name_pt") or rec.get("name"))
        if (pos := rotulo(g)) is None:
            continue
        lon, lat = pos
        rotulos.append({"n": nome, "tipo": rec.get("featurecla"), "lon": lon, "lat": lat, "r": rec.get("scalerank")})
    rotulos.sort(key=lambda r: (r["r"] if r["r"] is not None else 99))
    log(f"  regiões: {len(rotulos)} rótulos")
    escrever_json(saida / "vetores" / "regioes.json", {"rotulos": rotulos})
    registro["vetores/regioes.json"] = {
        "fontes": ["naturalearth"],
        "processo": "ne_10m_geography_regions_points (pontos), ne_10m_geography_regions_polys e "
        "ne_10m_geography_marine_polys (polo de inacessibilidade do maior polígono); nome name_pt (pt-BR por tabela), "
        "senão name; águas sem nome descartadas",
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


def gerar_territorio(saida: Path, registro: dict):
    t0 = time.time()
    paises = carregar_paises()
    provs = carregar_provincias()
    a3s = [p["a3"] for p in paises]
    por_a3 = {p["a3"]: p for p in paises}
    n_adm1 = len(provs)
    log(f"  admin-0: {len(paises)} países; admin-1: {n_adm1} províncias")

    provs_do_pais = defaultdict(list)
    for i, pv in enumerate(provs, start=1):
        pv["idx"] = i
        provs_do_pais[pv["a3"]].append(i)
        if pv["a3"] not in por_a3:
            raise SystemExit(f"admin-1 {pv['id']} aponta para país inexistente {pv['a3']}")

    # Índices provisórios das províncias-resto: n_adm1+1 ... (renumerados depois).
    resto_prov = {a3: n_adm1 + 1 + k for k, a3 in enumerate(a3s)}
    a3_do_indice = np.zeros(n_adm1 + len(a3s) + 1, dtype=object)
    for pv in provs:
        a3_do_indice[pv["idx"]] = pv["a3"]
    for a3, i in resto_prov.items():
        a3_do_indice[i] = a3

    # 1) Raster: países (resto) e depois admin-1 por cima. Centro do pixel, sem antialias.
    transf = from_origin(-180.0, 90.0, 360.0 / LARGURA, 180.0 / ALTURA)
    img = rasterize(
        ((p["geom"], resto_prov[p["a3"]]) for p in paises if p["geom"] is not None),
        out_shape=(ALTURA, LARGURA), transform=transf, fill=0, all_touched=False, dtype="uint16",
    )
    rasterize(((pv["geom"], pv["idx"]) for pv in provs if pv["geom"] is not None),
              out=img, transform=transf, all_touched=False)
    log(f"  rasterizado em {time.time() - t0:.1f} s")

    # 2) Rótulos (polylabel) de países e províncias.
    for p in paises:
        p["rotulo"] = rotulo(p["geom"])
    for pv in provs:
        pv["rotulo"] = rotulo(pv["geom"])
    log(f"  rótulos calculados ({time.time() - t0:.1f} s)")

    contagem = np.bincount(img.ravel(), minlength=len(a3_do_indice)).astype(np.int64)
    travado = set()  # pixels forçados (não podem ser tomados de novo)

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
        dono = int(img[y, x])
        contagem[dono] -= 1
        img[y, x] = indice
        contagem[indice] += 1
        travado.add((x, y))

    # 3) Todo país tem pelo menos um pixel: o do seu ponto de rótulo (ou o vizinho livre mais perto).
    forcados_pais = []
    for p in sorted(paises, key=lambda q: area_geodesica_km2(q["geom"]) if q["geom"] is not None else 0):
        indices = provs_do_pais[p["a3"]] + [resto_prov[p["a3"]]]
        if contagem[indices].sum() > 0 or p["rotulo"] is None:
            continue
        lon, lat = p["rotulo"]
        alvo = resto_prov[p["a3"]]
        pt = Point(lon, lat)
        candidatas = [provs[i - 1] for i in provs_do_pais[p["a3"]]]
        for pv in candidatas:
            if pv["geom"] is not None and pv["geom"].covers(pt):
                alvo = pv["idx"]
                break
        else:
            if candidatas:
                alvo = max(candidatas, key=lambda q: area_geodesica_km2(q["geom"]))["idx"]
        x0, y0 = pixel_de(lon, lat)
        for x, y in vizinhos(x0, y0, 4):
            if pode_tomar(x, y, None):
                forcar(x, y, alvo)
                forcados_pais.append(p["a3"])
                break
        else:
            log(f"  AVISO país {p['a3']} ficou sem pixel")
    log(f"  países com pixel forçado ({len(forcados_pais)}): {', '.join(sorted(forcados_pais))}")

    # 4) Províncias admin-1 sem pixel: tenta o pixel do rótulo se estiver no mar ou no próprio país
    #    (sem tirar o último pixel de outra província).
    forcadas = 0
    for pv in sorted(provs, key=lambda q: -area_geodesica_km2(q["geom"]) if q["geom"] is not None else 0):
        if contagem[pv["idx"]] > 0 or pv["rotulo"] is None:
            continue
        x0, y0 = pixel_de(*pv["rotulo"])
        for x, y in vizinhos(x0, y0, 2):
            if pode_tomar(x, y, pv["a3"]):
                forcar(x, y, pv["idx"])
                forcadas += 1
                break
    sem_pixel = [pv for pv in provs if contagem[pv["idx"]] == 0]
    log(f"  províncias admin-1 com pixel forçado: {forcadas}; ainda sem pixel: {len(sem_pixel)}")

    # 5) Renumera: admin-1 fica 1..N; restos com pixels viram N+1.. (ordem de ADM0_A3).
    restos_vivos = [a3 for a3 in a3s if contagem[resto_prov[a3]] > 0]
    mapa = np.arange(len(a3_do_indice), dtype=np.uint16)
    novo_resto = {}
    for k, a3 in enumerate(restos_vivos):
        novo = n_adm1 + 1 + k
        mapa[resto_prov[a3]] = novo
        novo_resto[a3] = novo
    for a3 in a3s:
        if a3 not in novo_resto:
            mapa[resto_prov[a3]] = 0  # não sobra pixel nenhum (não deve acontecer)
    img = mapa[img]
    total = n_adm1 + len(restos_vivos)
    contagem_final = np.bincount(img.ravel(), minlength=total + 1)
    log(f"  províncias-resto com pixels: {len(restos_vivos)}; total de províncias: {total}")

    # Geometria das províncias-resto = país menos a união das suas admin-1.
    geom_resto = {}
    for a3 in restos_vivos:
        g = por_a3[a3]["geom"]
        ids = provs_do_pais[a3]
        if ids:
            u = unary_union([provs[i - 1]["geom"] for i in ids if provs[i - 1]["geom"] is not None])
            g = so_poligonos(g.difference(u))
        geom_resto[a3] = g

    # 6) provincias.json
    lista: list = [None]
    nomes = nomes_provincias(provs)
    for pv in provs:
        r = pv["rec"]
        # Feições sem nome (códigos "+99?": sobras sem divisão nomeada) levam o nome do país.
        nome = nomes[pv["id"]] or por_a3[pv["a3"]]["nome"]
        lista.append({
            "id": pv["id"], "n": nome, "pais": pv["a3"], "tipo": r.get("type_en") or None,
            "iso": iso_3166_2(r.get("iso_3166_2")), "area_km2": round(area_geodesica_km2(pv["geom"]), 1),
            "rotulo": pv["rotulo"], "bbox": bbox_circular(pv["geom"]),
        })
    for a3 in restos_vivos:
        p = por_a3[a3]
        g = geom_resto[a3]
        indice = novo_resto[a3]
        if g is None or g.is_empty:
            ys, xs = np.nonzero(img == indice)
            lon, lat = centro_pixel(int(np.median(xs)), int(np.median(ys)))
            rot = [round(lon, CASAS), round(lat, CASAS)]
            bb = [rot[0], rot[1], rot[0], rot[1]]
            area = 0.0
        else:
            rot, bb, area = rotulo(g), bbox_circular(g), area_geodesica_km2(g)
        lista.append({
            "id": f"{a3}-resto", "n": p["nome"], "pais": a3,
            "tipo": "Remainder" if provs_do_pais[a3] else "Country",
            "iso": nulo99(p["rec"].get("ISO_A2_EH")), "area_km2": round(area, 1), "rotulo": rot, "bbox": bb,
        })
    assert len(lista) == total + 1
    escrever_json(saida / "territorio" / "provincias.json", lista)

    # 7) paises.json
    # soberano: ADM0_A3 da parte principal (HOMEPART = 1) do SOV_A3; senão a unidade com ADM0_A3 = SOV_A3.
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
        indices = list(provs_do_pais[p["a3"]])
        if p["a3"] in novo_resto:
            indices.append(novo_resto[p["a3"]])
        saida_paises[p["a3"]] = {
            "n": p["nome"], "n_en": r["NAME"], "iso2": nulo99(r.get("ISO_A2_EH")), "iso3": nulo99(r.get("ISO_A3_EH")),
            "soberano": soberano_de.get(r["SOV_A3"]) or r["SOV_A3"], "tipo": r["TYPE"], "cor": r["MAPCOLOR9"],
            "rotulo": p["rotulo"], "bbox": bbox_circular(p["geom"]),
            "area_km2": round(area_geodesica_km2(p["geom"]), 1), "provincias": indices,
        }
    escrever_json(saida / "territorio" / "paises.json", saida_paises)

    # 8) provincias.png: i = R*256 + G, B = 0. Sem alfa e sem chunks de cor.
    rgb = np.zeros((ALTURA, LARGURA, 3), dtype=np.uint8)
    rgb[..., 0] = (img >> 8).astype(np.uint8)
    rgb[..., 1] = (img & 0xFF).astype(np.uint8)
    im = Image.fromarray(rgb)
    assert im.mode == "RGB"
    caminho_png = saida / "territorio" / "provincias.png"
    caminho_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(caminho_png, optimize=True)
    log(f"  gravado {caminho_png.relative_to(RAIZ)} ({caminho_png.stat().st_size / 1e6:.2f} MB)")

    registro["territorio/provincias.png"] = {
        "fontes": ["naturalearth"],
        "processo": f"{LARGURA}×{ALTURA} equiretangular; rasterização pelo centro do pixel (sem antialias): países "
        "admin-0 como província-resto e admin-1 por cima; país sem pixel recebe o pixel do seu rótulo; província "
        "admin-1 sem pixel recebe o pixel do rótulo se ele estiver no mar ou no próprio país; i = R*256+G, B = 0",
    }
    registro["territorio/provincias.json"] = {
        "fontes": ["naturalearth"],
        "processo": "uma província por feição admin-1 (ordem ADM0_A3, adm1_code), depois as províncias-resto "
        "(parte do país sem admin-1) que têm pixels; nome name_pt quando confiável (pt-BR por tabela; name_pt "
        "repetido no mesmo país, truncado ou em minúscula cai para name); iso sem os marcadores '~'; área geodésica "
        "WGS84; rótulo = polylabel do maior polígono; bbox com oeste > leste quando cruza o antimeridiano",
    }
    registro["territorio/paises.json"] = {
        "fontes": ["naturalearth"],
        "processo": "ne_10m_admin_0_countries, chave ADM0_A3; nome NAME_PT com grafia pt-BR por tabela; iso2/iso3 de "
        "ISO_A2_EH/ISO_A3_EH; soberano = ADM0_A3 da parte principal do SOV_A3; cor = MAPCOLOR9; área geodésica WGS84",
    }

    estat = {
        "provincias": total, "admin1": n_adm1, "restos": len(restos_vivos),
        "admin1_sem_pixel": [pv["id"] for pv in sem_pixel], "paises_forcados": forcados_pais,
    }
    return paises, estat, contagem_final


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
    disputadas = []
    for rec, g in ler(zp, poligonos=True):
        if g is None:
            continue
        nome = pt_br(rec.get("NAME_PT") or rec.get("NAME"))
        for p in partes(g):
            if not isinstance(p, Polygon):
                continue
            c = poligono_simplificado(p, TOL_DISPUTADA)
            if c:
                disputadas.append({"n": nome, "nota": nulo99(rec.get("NOTE_BRK")) or None, "c": c})
    log(f"  áreas disputadas: {len(disputadas)} polígonos")
    escrever_json(saida / "territorio" / "fronteiras.json",
                  {"linhas": linhas, "paises": pares_saida, "disputadas": disputadas})
    registro["territorio/fronteiras.json"] = {
        "fontes": ["naturalearth"],
        "processo": "linhas: arcos compartilhados entre países vizinhos do ne_10m_admin_0_countries (interseção das "
        f"fronteiras), Douglas-Peucker {TOL_FRONTEIRA}° (~1 km) com extremos preservados; paises[i] = par ADM0_A3 do "
        f"arco linhas[i]; disputadas: ne_10m_admin_0_disputed_areas, um item por polígono, {TOL_DISPUTADA}°",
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
        ("Brasília", -47.88, -15.79, "BRA-599"),
        ("São Paulo (capital)", -46.63, -23.55, "BRA-1311"),
        ("Paris", 2.35, 48.86, "FRA-5333"),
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
        paises, estat, _ = gerar_territorio(saida, registro)
        if estat["admin1_sem_pixel"]:
            log(f"  admin-1 sem pixel ({len(estat['admin1_sem_pixel'])}): {', '.join(estat['admin1_sem_pixel'][:60])}"
                + (" ..." if len(estat["admin1_sem_pixel"]) > 60 else ""))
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

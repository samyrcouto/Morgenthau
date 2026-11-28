#!/usr/bin/env python3
"""Dados dos países do Morgenthau, com fonte, ano, referência e licença em cada campo.

Fontes (baixadas para `.cache/pipeline/paises/` e reaproveitadas nas execuções seguintes):
- Banco Mundial, World Development Indicators (API v2): uma requisição em lote por indicador (`mrnev=1`), mais a
  classificação das economias (região e nível de renda). Indicadores harmonizados, compilados a partir dos sistemas
  estatísticos nacionais.
- PNUD, Human Development Report 2025: IDH (série histórica completa, CSV).
- Wikidata (CC0), consultas SPARQL em lote: capital, forma de governo, idiomas oficiais, chefes de Estado e de
  governo atuais, moeda, fundação/independência e população. Cada valor leva a referência da própria declaração
  (URL, obra citada, editor) e `oficial: true` quando a referência é de um órgão do próprio país.

Grava `dados/paises_dados.json`, `dados/indicadores.json` (formato em `docs/DADOS.md`) e `pipeline/fontes/paises.json`.
As chaves de país são ADM0_A3 do Natural Earth (as mesmas de `territorio/paises.json`).

Uso:
    /home/user/.venv-morg/bin/python -I pipeline/paises.py [--saida public/assets]
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I não põe a pasta do script no sys.path
import natural_earth as ne  # noqa: E402  (reaproveita o download e a leitura do admin-0)
import regras_territorio as R  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache" / "pipeline" / "paises"
SAIDA_PADRAO = RAIZ / "public" / "assets"
FONTES_ARQ = RAIZ / "pipeline" / "fontes" / "paises.json"

WB_API = "https://api.worldbank.org/v2"
HDR_URL = "https://hdr.undp.org/sites/default/files/2025_HDR/HDR25_Composite_indices_complete_time_series.csv"
WD_SPARQL = "https://query.wikidata.org/sparql"
WD_UA = "MorgenthauPipeline/0.2 (jogo; contato no repositório)"

# Indicadores WDI (DADOS.md): nome, unidade e origem dos dados em português (escritos à mão).
INDICADORES = {
    "SP.POP.TOTL": ("População total", "pessoas", "ONU (World Population Prospects), a partir de censos nacionais"),
    "NY.GDP.MKTP.CD": ("PIB (US$ correntes)", "US$", "contas nacionais dos países, Banco Mundial e OCDE"),
    "NY.GDP.PCAP.CD": ("PIB per capita (US$ correntes)", "US$", "contas nacionais dos países, Banco Mundial e OCDE"),
    "NY.GDP.MKTP.KD.ZG": ("Crescimento do PIB real", "% ao ano", "contas nacionais dos países, Banco Mundial e OCDE"),
    "FP.CPI.TOTL.ZG": ("Inflação (preços ao consumidor)", "% ao ano", "FMI (International Financial Statistics)"),
    "SL.UEM.TOTL.ZS": ("Desemprego (estimativa modelada da OIT)", "% da força de trabalho", "OIT (estimativas modeladas)"),
    "MS.MIL.XPND.GD.ZS": ("Gasto militar", "% do PIB", "SIPRI (Instituto Internacional de Pesquisa para a Paz de Estocolmo)"),
    "MS.MIL.XPND.CD": ("Gasto militar (US$ correntes)", "US$", "SIPRI (Instituto Internacional de Pesquisa para a Paz de Estocolmo)"),
    "MS.MIL.TOTL.P1": ("Efetivo das forças armadas", "pessoas", "IISS (The Military Balance)"),
    "SP.DYN.LE00.IN": ("Expectativa de vida ao nascer", "anos", "ONU (World Population Prospects)"),
    "SP.DYN.TFRT.IN": ("Taxa de fecundidade", "filhos por mulher", "ONU (World Population Prospects)"),
    "SP.URB.TOTL.IN.ZS": ("População urbana", "% da população", "ONU (World Urbanization Prospects)"),
    "EN.POP.DNST": ("Densidade demográfica", "hab./km² de terra", "FAO e ONU"),
    "AG.SRF.TOTL.K2": ("Área total (superfície)", "km²", "FAO"),
    "AG.LND.FRST.ZS": ("Área de florestas", "% da área de terra", "FAO (Avaliação dos Recursos Florestais)"),
    "AG.LND.ARBL.ZS": ("Terra arável", "% da área de terra", "FAO"),
    "EG.ELC.ACCS.ZS": ("Acesso à eletricidade", "% da população", "Banco Mundial (base de eletrificação, ODS 7.1.1)"),
    "EG.ELC.RNEW.ZS": ("Eletricidade de fontes renováveis", "% da geração", "AIE (Agência Internacional de Energia)"),
    "IT.NET.USER.ZS": ("Usuários de internet", "% da população", "UIT (União Internacional de Telecomunicações)"),
    "NE.EXP.GNFS.ZS": ("Exportações de bens e serviços", "% do PIB", "contas nacionais dos países, Banco Mundial e OCDE"),
    "NE.IMP.GNFS.ZS": ("Importações de bens e serviços", "% do PIB", "contas nacionais dos países, Banco Mundial e OCDE"),
    "SI.POV.GINI": ("Índice de Gini", "índice 0–100", "Banco Mundial (pesquisas domiciliares nacionais)"),
    "EN.GHG.CO2.PC.CE.AR5": ("Emissões de CO₂ per capita (exclui uso da terra)", "t CO₂e por habitante",
                             "EDGAR (Comissão Europeia, Centro Comum de Investigação)"),
}
TEXTOS = {
    "capital": ("Capital", "wikidata"),
    "governo": ("Forma de governo", "wikidata"),
    "idiomas": ("Idiomas oficiais", "wikidata"),
    "chefe_estado": ("Chefe de Estado", "wikidata"),
    "chefe_governo": ("Chefe de governo", "wikidata"),
    "moeda": ("Moeda", "wikidata"),
    "fundacao": ("Fundação ou independência", "wikidata"),
    "regiao": ("Região (classificação do Banco Mundial)", "bm_paises"),
    "renda": ("Nível de renda (classificação do Banco Mundial)", "bm_paises"),
}
# Classificação do Banco Mundial: nomes oficiais em português (tabela fixa, sem tradução automática).
REGIOES_BM = {
    "East Asia & Pacific": "Leste Asiático e Pacífico",
    "Europe & Central Asia": "Europa e Ásia Central",
    "Latin America & Caribbean": "América Latina e Caribe",
    "Middle East & North Africa": "Oriente Médio e Norte da África",
    "Middle East, North Africa, Afghanistan & Pakistan": "Oriente Médio, Norte da África, Afeganistão e Paquistão",
    "North America": "América do Norte",
    "South Asia": "Sul da Ásia",
    "Sub-Saharan Africa": "África Subsaariana",
}
RENDA_BM = {"High income": "Renda alta", "Upper middle income": "Renda média alta",
            "Lower middle income": "Renda média baixa", "Low income": "Renda baixa"}

# Economias do Banco Mundial → ADM0_A3 quando o ISO_A3_EH do Natural Earth não resolve.
WB_EXCECOES = {
    "XKX": "KOS",  # Kosovo: código próprio do Banco Mundial; ISO_A3_EH = -99 no Natural Earth
    "CHI": None,  # Ilhas do Canal: agregado de Jersey e Guernsey; não dá para dividir entre JEY e GGY
}

# ---------------------------------------------------------------------------------------------------------------
# Wikidata

# Propriedade de cada campo. P1082 (população) só entra como POP_OFICIAL, quando a fonte é o órgão de estatística.
WD_PROPS = {"capital": "P36", "governo": "P122", "idiomas": "P37", "chefe_estado": "P35", "chefe_governo": "P6",
            "moeda": "P38", "fundacao": "P571", "POP_OFICIAL": "P1082"}
# Item do Wikidata quando o WIKIDATAID do Natural Earth aponta para outra coisa.
WD_QID_EXCECOES = {
    "PSX": "Q219060",  # Estado da Palestina (o NE aponta para a região geográfica Q23792)
}

# Órgãos oficiais. Uma referência é "oficial" quando é de um órgão do próprio país (ou do seu soberano, para
# dependências): (1) URL em domínio de governo do país, pelo padrão abaixo aplicado ao domínio de topo do país;
# (2) URL num domínio da lista ORGAOS_OFICIAIS (institutos de estatística e outros órgãos fora do padrão de governo);
# (3) obra citada/editor no Wikidata com país (P17) igual ao país e com nome de órgão de estatística, censo,
# constituição, parlamento, governo ou banco central (PALAVRAS_ORGAO).
PADRAO_GOVERNO = r"(?:^|\.)(?:gov|gob|gouv|go|gv|govt|gub|leg|jus|mil|admin|fgov|public|gc|government|parliament|parlament)\.{cc}$"
DOMINIOS_EUA = (".gov", ".mil")
ORGAOS_OFICIAIS = {
    # institutos nacionais de estatística
    "destatis.de": "DEU", "insee.fr": "FRA", "ine.es": "ESP", "ine.pt": "PRT", "istat.it": "ITA", "cbs.nl": "NLD",
    "scb.se": "SWE", "ssb.no": "NOR", "dst.dk": "DNK", "statistikbanken.dk": "DNK", "stat.fi": "FIN",
    "statistik.at": "AUT", "czso.cz": "CZE", "ksh.hu": "HUN", "insse.ro": "ROU", "nsi.bg": "BGR",
    "statistics.gr": "GRC", "stat.ee": "EST", "stat.si": "SVN", "susr.sk": "SVK", "statistics.sk": "SVK",
    "dzs.hr": "HRV", "monstat.org": "MNE", "cso.ie": "IRL", "hagstofa.is": "ISL", "statice.is": "ISL",
    "hagstova.fo": "FRO", "stat.gl": "GRL", "asub.ax": "ALD", "estadistica.ad": "AND", "imsee.mc": "MCO",
    "cbs.aw": "ABW", "cbs.cw": "CUW", "eso.ky": "CYM", "sib.org.bz": "BLZ", "inegi.org.mx": "MEX", "ine.cl": "CHL",
    "knbs.or.ke": "KEN", "ubos.org": "UGA", "hcp.ma": "MAR", "ons.dz": "DZA", "ins.tn": "TUN", "geostat.ge": "GEO",
    "armstat.am": "ARM", "stat.uz": "UZB", "stat.kg": "KGZ", "nso.mn": "MNG", "1212.mn": "MNG", "gks.ru": "RUS",
    "fedstat.ru": "RUS", "statistica.md": "MDA", "amar.org.ir": "IRN", "stat.gov.lt": "LTU", "csb.gov.lv": "LVA",
    "statec.lu": "LUX", "cystat.gov.cy": "CYP", "nso.gov.mt": "MLT", "ine.gob.bo": "BOL", "ine.gob.gt": "GTM",
    "dane.gov.co": "COL", "ibge.gov.br": "BRA", "inei.gob.pe": "PER", "indec.gob.ar": "ARG", "ine.gub.uy": "URY",
    "statssa.gov.za": "ZAF", "census.gov": "USA", "statcan.gc.ca": "CAN", "abs.gov.au": "AUS",
    "stats.govt.nz": "NZL", "stat.go.jp": "JPN", "stats.gov.cn": "CHN", "censtatd.gov.hk": "HKG",
    "dsec.gov.mo": "MAC", "ris.gov.tw": "TWN", "istatistik.gov.ct.tr": "CYN", "rks-gov.net": "KOS", "pcbs.gov.ps": "PSX",
    # governo, parlamento e outros órgãos fora do padrão de domínio de governo
    "bundestag.de": "DEU", "bundesregierung.de": "DEU", "bundespraesident.de": "DEU", "elysee.fr": "FRA",
    "gouvernement.fr": "FRA", "boe.es": "ESP", "governo.it": "ITA", "quirinale.it": "ITA", "senato.it": "ITA",
    "rijksoverheid.nl": "NLD", "overheid.nl": "NLD", "government.nl": "NLD", "regeringen.se": "SWE",
    "riksdagen.se": "SWE", "regjeringen.no": "NOR", "stortinget.no": "NOR", "stm.dk": "DNK", "ft.dk": "DNK",
    "valtioneuvosto.fi": "FIN", "finlex.fi": "FIN", "hrad.cz": "CZE", "vlada.cz": "CZE", "kormany.hu": "HUN",
    "presidency.ro": "ROU", "president.ie": "IRL", "oireachtas.ie": "IRL", "kremlin.ru": "RUS",
    "vaticanstate.va": "VAT", "vatican.va": "VAT", "parlament.ba": "BIH", "predsjednistvobih.ba": "BIH",
    "cbbh.ba": "BIH", "belgium.be": "BEL", "president.ir": "IRN", "planalto.gov.br": "BRA",
}
PALAVRAS_ORGAO = re.compile(
    r"statisti|estat[ií]stic|estad[ií]stic|census|censo|recensement|constitu|basic law|lei fundamental|grundgesetz|"
    r"parliament|parlament|assembl|congress|senado|government|governo|gobierno|gouvernement|presiden|ministr|"
    r"central bank|banco central|reserve bank|official gazette|di[aá]rio oficial|boletín oficial|journal officiel",
    re.IGNORECASE)
PALAVRAS_ESTATISTICA = re.compile(r"stat|census|censo|recensement|ibge|inegi|insee|istat|ine\.|inei|indec|dane|cbs\.|"
                                  r"ssb\.|ksh\.|czso|nsi\.|hagstof|imsee|estadistica|ons\.gov|abs\.gov|psa\.gov|gks\.|"
                                  r"dsec|asub|eso\.ky|sib\.org|ris\.gov|amar\.org", re.IGNORECASE)
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def log(*a):
    print(*a, flush=True)


def data_arquivo(p: Path) -> str:
    return dt.date.fromtimestamp(p.stat().st_mtime).isoformat()


def obter(url: str, destino: Path, params: dict | None = None, binario: bool = False) -> Path:
    """Baixa para o cache (se ainda não estiver lá) com novas tentativas."""
    if destino.exists() and destino.stat().st_size > 0:
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    erro = None
    for tentativa in range(4):
        try:
            r = requests.get(url, params=params, timeout=180, headers={"User-Agent": "Mozilla/5.0 (pipeline)"})
            if r.status_code in (403, 404):  # bloqueado ou inexistente: não adianta insistir
                raise SystemExit(f"falha ao baixar {url}: HTTP {r.status_code}")
            r.raise_for_status()
            if not binario:
                json.loads(r.content)  # garante que veio JSON inteiro
            tmp = destino.with_suffix(destino.suffix + ".parcial")
            tmp.write_bytes(r.content)
            os.replace(tmp, destino)
            return destino
        except (requests.RequestException, ValueError) as e:
            erro = e
            time.sleep(3 * (tentativa + 1))
    raise SystemExit(f"falha ao baixar {url}: {erro}")


def paises_ne() -> dict[str, dict]:
    zp, _ = ne.baixar("paises")
    return {rec["ADM0_A3"]: rec for rec, _g in ne.ler(zp)}


# ---------------------------------------------------------------------------------------------------------------
# Banco Mundial


def wb_economias() -> tuple[dict, str]:
    p = obter(f"{WB_API}/country", CACHE / "wdi" / "paises.json", {"format": "json", "per_page": 400})
    cab, linhas = json.loads(p.read_text(encoding="utf-8"))
    assert int(cab["pages"]) == 1, cab
    econ = {c["id"]: c for c in linhas if c["region"]["value"].strip() != "Aggregates"}
    return econ, data_arquivo(p)


def wb_indicador(codigo: str) -> tuple[list, dict, str]:
    p = obter(f"{WB_API}/country/all/indicator/{codigo}", CACHE / "wdi" / f"{codigo}.json",
              {"format": "json", "mrnev": 1, "per_page": 20000})
    conteudo = json.loads(p.read_text(encoding="utf-8"))
    if len(conteudo) < 2 or conteudo[1] is None:
        raise SystemExit(f"indicador {codigo} sem dados: {conteudo[0]}")
    cab, linhas = conteudo
    assert int(cab["pages"]) == 1, cab
    pm = obter(f"{WB_API}/indicator/{codigo}", CACHE / "wdi" / f"{codigo}.meta.json", {"format": "json"})
    meta = json.loads(pm.read_text(encoding="utf-8"))[1][0]
    if str(meta["source"]["id"]) != "2":
        log(f"  AVISO {codigo} não está na fonte WDI vigente (fonte {meta['source']['value']})")
    return linhas, meta, data_arquivo(p)


def casar_iso(ne_paises: dict) -> dict[str, list[str]]:
    por_iso = defaultdict(list)
    for a3, r in ne_paises.items():
        if ne.nulo99(r["ISO_A3_EH"]):
            por_iso[r["ISO_A3_EH"]].append(a3)
    return por_iso


def casar_wb(econ: dict, ne_paises: dict) -> tuple[dict, list]:
    """Código do Banco Mundial → ADM0_A3: ADM0_A3 igual; senão a única unidade com esse ISO_A3_EH; senão exceções."""
    por_iso = casar_iso(ne_paises)
    mapa, sem = {}, []
    for wb in econ:
        if wb in WB_EXCECOES:
            if WB_EXCECOES[wb]:
                mapa[wb] = WB_EXCECOES[wb]
            else:
                sem.append(wb)
        elif wb in ne_paises:
            mapa[wb] = wb
        elif len(por_iso.get(wb, [])) == 1:
            mapa[wb] = por_iso[wb][0]
        else:
            sem.append(wb)
    return mapa, sem


# ---------------------------------------------------------------------------------------------------------------
# PNUD


def hdr_idh(ne_paises: dict) -> tuple[dict, str, list]:
    p = obter(HDR_URL, CACHE / Path(HDR_URL).name, binario=True)
    bruto = p.read_bytes()
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        texto = bruto.decode("latin-1")
    linhas = list(csv.DictReader(io.StringIO(texto)))
    anos = sorted({int(m.group(1)) for k in linhas[0] for m in [re.fullmatch(r"hdi_(\d{4})", k)] if m})
    por_iso = casar_iso(ne_paises)
    saida, sem = {}, []
    for ln in linhas:
        iso = ln["iso3"].strip()
        if iso.startswith("ZZ"):  # agregados (grupos de IDH, regiões, mundo)
            continue
        a3 = iso if iso in ne_paises else (por_iso[iso][0] if len(por_iso.get(iso, [])) == 1 else None)
        if a3 is None:
            sem.append(iso)
            continue
        for ano in reversed(anos):
            v = ln.get(f"hdi_{ano}", "").strip()
            if v:
                saida[a3] = {"v": float(v), "ano": str(ano), "f": "pnud_idh"}
                break
    return saida, data_arquivo(p), sem


# ---------------------------------------------------------------------------------------------------------------
# Wikidata


def _consulta(prop: str, qids: list[str]) -> str:
    valores = " ".join(f"wd:{q}" for q in qids)
    if prop == "P571":
        valor = "?st psv:P571 ?vn . ?vn wikibase:timeValue ?valor ; wikibase:timePrecision ?prec ."
        rotulos = ""
    elif prop == "P1082":
        valor = "?st ps:P1082 ?valor . OPTIONAL { ?st pq:P585 ?data }"
        rotulos = ""
    else:
        valor = f"?st ps:{prop} ?valor ."
        rotulos = """
  OPTIONAL { ?valor rdfs:label ?vPtbr FILTER(LANG(?vPtbr) = "pt-br") }
  OPTIONAL { ?valor rdfs:label ?vPt FILTER(LANG(?vPt) = "pt") }
  OPTIONAL { ?valor rdfs:label ?vMul FILTER(LANG(?vMul) = "mul") }
  OPTIONAL { ?valor rdfs:label ?vEn FILTER(LANG(?vEn) = "en") }"""
    return f"""SELECT ?pais ?st ?rank ?valor ?prec ?data ?vPtbr ?vPt ?vMul ?vEn ?r ?url ?si ?siPt ?siMul ?siEn ?siPais
       ?siPubPais ?pub ?pubPt ?pubMul ?pubEn ?pubPais WHERE {{
  VALUES ?pais {{ {valores} }}
  ?pais p:{prop} ?st . ?st wikibase:rank ?rank .
  FILTER(?rank != wikibase:DeprecatedRank)
  FILTER NOT EXISTS {{ ?st pq:P582 ?fim }}
  {valor}{rotulos}
  OPTIONAL {{ ?st prov:wasDerivedFrom ?r .
    OPTIONAL {{ ?r pr:P854 ?url }}
    OPTIONAL {{ ?r pr:P248 ?si .
      OPTIONAL {{ ?si rdfs:label ?siPt FILTER(LANG(?siPt) = "pt") }}
      OPTIONAL {{ ?si rdfs:label ?siMul FILTER(LANG(?siMul) = "mul") }}
      OPTIONAL {{ ?si rdfs:label ?siEn FILTER(LANG(?siEn) = "en") }}
      OPTIONAL {{ ?si wdt:P17 ?siPais }}
      OPTIONAL {{ ?si wdt:P123/wdt:P17 ?siPubPais }} }}
    OPTIONAL {{ ?r pr:P123 ?pub .
      OPTIONAL {{ ?pub rdfs:label ?pubPt FILTER(LANG(?pubPt) = "pt") }}
      OPTIONAL {{ ?pub rdfs:label ?pubMul FILTER(LANG(?pubMul) = "mul") }}
      OPTIONAL {{ ?pub rdfs:label ?pubEn FILTER(LANG(?pubEn) = "en") }}
      OPTIONAL {{ ?pub wdt:P17 ?pubPais }} }}
  }}
}}"""


def _sparql(consulta: str) -> list[dict]:
    for tentativa in range(4):
        try:
            r = requests.post(WD_SPARQL, data={"query": consulta}, timeout=120,
                              headers={"User-Agent": WD_UA, "Accept": "application/sparql-results+json"})
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", "30")))
                continue
            r.raise_for_status()
            return r.json()["results"]["bindings"]
        except (requests.RequestException, ValueError) as e:
            erro = e
            time.sleep(5 * (tentativa + 1))
    raise RuntimeError(f"SPARQL falhou: {erro}")


def wikidata_prop(prop: str, qids: list[str]) -> tuple[list[dict], str]:
    """Todas as declarações vigentes da propriedade para os países, com referências. Cache por propriedade.
    Em lote; se o servidor recusar (tempo esgotado), divide a lista ao meio."""
    destino = CACHE / "wikidata" / f"{prop}.json"
    if destino.exists():
        return json.loads(destino.read_text(encoding="utf-8")), data_arquivo(destino)

    def lote(qs: list[str]) -> list[dict]:
        try:
            return _sparql(_consulta(prop, qs))
        except RuntimeError:
            if len(qs) < 8:
                raise
            meio = len(qs) // 2
            return lote(qs[:meio]) + lote(qs[meio:])

    linhas = lote(sorted(set(qids)))
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(linhas, ensure_ascii=False), encoding="utf-8")
    time.sleep(1)
    return linhas, dt.date.today().isoformat()


def _id(uri: str | None) -> str | None:
    return uri.rsplit("/", 1)[-1] if uri else None


def agrupar_declaracoes(linhas: list[dict]) -> dict[str, dict[str, dict]]:
    """{qid_pais: {st: {rank, valor, rotulos, prec, data, refs: {r: {...}}}}}"""
    saida: dict[str, dict[str, dict]] = defaultdict(dict)
    for b in linhas:
        g = lambda k: b[k]["value"] if k in b else None  # noqa: E731
        pais, st = _id(g("pais")), g("st")
        d = saida[pais].setdefault(st, {"rank": _id(g("rank")).split("#")[-1], "valor": g("valor"), "prec": g("prec"),
                                        "data": g("data"), "rotulos": {}, "refs": {}})
        for lang, k in (("pt-br", "vPtbr"), ("pt", "vPt"), ("mul", "vMul"), ("en", "vEn")):
            if g(k):
                d["rotulos"][lang] = g(k)
        if g("r"):
            ref = d["refs"].setdefault(g("r"), {"url": None, "si": None, "si_nome": {}, "pub": None, "pub_nome": {},
                                                "paises": set()})
            ref["url"] = ref["url"] or g("url")
            ref["si"] = ref["si"] or _id(g("si"))
            ref["pub"] = ref["pub"] or _id(g("pub"))
            for lang, k in (("pt", "siPt"), ("mul", "siMul"), ("en", "siEn")):
                if g(k):
                    ref["si_nome"][lang] = g(k)
            for lang, k in (("pt", "pubPt"), ("mul", "pubMul"), ("en", "pubEn")):
                if g(k):
                    ref["pub_nome"][lang] = g(k)
            for k in ("siPais", "siPubPais", "pubPais"):
                if g(k):
                    ref["paises"].add(_id(g(k)))
    return saida


class Oficialidade:
    """Decide se uma referência é de órgão do próprio país (ver ORGAOS_OFICIAIS e PADRAO_GOVERNO)."""

    def __init__(self, ne_paises: dict, qid_de: dict[str, str]):
        self.cc = {}
        self.soberano = {}
        for a3, r in ne_paises.items():
            iso2 = ne.nulo99(r.get("ISO_A2_EH"))
            self.cc[a3] = {"GB": "uk"}.get(iso2, (iso2 or "").lower()) or None
        terr = json.loads((SAIDA_PADRAO / "territorio" / "paises.json").read_text(encoding="utf-8"))
        for a3, p in terr.items():
            self.soberano[a3] = p["soberano"] if p["soberano"] in ne_paises else a3
        self.qid_de = qid_de

    def _hosts_do_pais(self, a3: str) -> list[str]:
        return [a3] + ([self.soberano[a3]] if self.soberano.get(a3) not in (None, a3) else [])

    def da_url(self, url: str | None, a3: str) -> bool:
        if not url:
            return False
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        for alvo in self._hosts_do_pais(a3):
            if alvo == "USA" and host.endswith(DOMINIOS_EUA):
                return True
            cc = self.cc.get(alvo)
            if cc and re.search(PADRAO_GOVERNO.format(cc=re.escape(cc)), host):
                return True
            for dominio, dono in ORGAOS_OFICIAIS.items():
                if dono == alvo and (host == dominio or host.endswith("." + dominio)):
                    return True
        return False

    def do_item(self, ref: dict, a3: str) -> bool:
        qids = {self.qid_de.get(x) for x in self._hosts_do_pais(a3)} - {None}
        if not (ref["paises"] & qids):
            return False
        nomes = " ".join(list(ref["si_nome"].values()) + list(ref["pub_nome"].values()))
        return bool(PALAVRAS_ORGAO.search(nomes))

    def avaliar(self, ref: dict, a3: str) -> dict:
        oficial = self.da_url(ref["url"], a3) or self.do_item(ref, a3)
        org = next((n[lang] for n in (ref["pub_nome"], ref["si_nome"]) for lang in ("pt", "mul", "en") if n.get(lang)),
                   None)
        url = ref["url"] or (f"https://www.wikidata.org/wiki/{ref['si'] or ref['pub']}" if (ref["si"] or ref["pub"])
                             else None)
        texto = " ".join([ref["url"] or "", *ref["si_nome"].values(), *ref["pub_nome"].values()])
        return {"ref": url, "org": org, "oficial": oficial,
                "estatistica": oficial and bool(PALAVRAS_ESTATISTICA.search(texto))}


def ref_excluida(ref: dict) -> bool:
    """O projeto não usa o CIA World Factbook: referências a ele são ignoradas (o valor fica sem essa referência)."""
    host = (urllib.parse.urlparse(ref["url"] or "").hostname or "").lower()
    nomes = " ".join(list(ref["si_nome"].values()) + list(ref["pub_nome"].values()))
    return host == "cia.gov" or host.endswith(".cia.gov") or "factbook" in nomes.lower()


def melhores(decls: dict[str, dict]) -> list[dict]:
    """Declarações de melhor posto: as preferidas, se houver; senão as normais."""
    pref = [d for d in decls.values() if d["rank"] == "PreferredRank"]
    return pref or [d for d in decls.values() if d["rank"] == "NormalRank"]


def rotulo_pt(d: dict) -> tuple[str | None, bool]:
    """Rótulo pt-br → pt → mul (rótulo sem idioma, comum em nomes próprios) → en. Devolve (texto, veio_do_inglês)."""
    r = d["rotulos"]
    if r.get("pt-br") or r.get("pt") or r.get("mul"):
        return r.get("pt-br") or r.get("pt") or r.get("mul"), False
    if r.get("en"):
        return r["en"], True
    return None, False


def formatar_data(valor: str, prec: str | None) -> str | None:
    m = re.match(r"([+-]?\d+)-(\d\d)-(\d\d)", valor or "")
    if not m:
        return None
    ano, mes, dia = int(m.group(1)), int(m.group(2)), int(m.group(3))
    p = int(prec or 9)
    sufixo = " a.C." if ano < 0 else ""
    ano_txt = f"{abs(ano)}{sufixo}"
    if p >= 11 and mes and dia:
        return f"{dia} de {MESES[mes - 1]} de {ano_txt}"
    if p == 10 and mes:
        return f"{MESES[mes - 1]} de {ano_txt}"
    return ano_txt


def escolher_ref(decls: list[dict], a3: str, ofi: Oficialidade) -> dict:
    """Referência para um campo: a primeira oficial entre as declarações; senão a primeira que houver."""
    avaliadas = [ofi.avaliar(ref, a3) for d in decls for ref in d["refs"].values() if not ref_excluida(ref)]
    avaliadas = [a for a in avaliadas if a["ref"] or a["org"]]
    oficiais = [a for a in avaliadas if a["oficial"]]
    escolhida = (oficiais or avaliadas or [None])[0]
    if escolhida is None:
        return {"oficial": False}
    saida = {"ref": escolhida["ref"], "oficial": escolhida["oficial"]}
    if escolhida["org"]:
        saida["org"] = escolhida["org"]
    return saida


def textos_wikidata(campo: str, decls: dict[str, dict], a3: str, ofi: Oficialidade) -> dict | None:
    escolhidas = melhores(decls)
    if not escolhidas:
        return None
    if campo == "fundacao":
        # Mais de uma data no melhor posto (fundações históricas e independência): fica a mais recente.
        d = max(escolhidas, key=lambda d: (int(re.match(r"[+-]?\d+", d["valor"].lstrip("+")).group(0)), d["valor"]))
        v = formatar_data(d["valor"], d["prec"])
        if not v:
            return None
        return {"v": v, "f": "wikidata", **escolher_ref([d], a3, ofi)}
    vistos, valores, ingles, usados = set(), [], False, []
    for d in sorted(escolhidas, key=lambda d: d["valor"]):
        if d["valor"] in vistos:
            continue
        vistos.add(d["valor"])
        txt, en = rotulo_pt(d)
        if not txt:
            continue
        valores.append(txt)
        ingles |= en
        usados.append(d)
    if not valores:
        return None
    item = {"v": ", ".join(valores), "f": "wikidata", **escolher_ref(usados, a3, ofi)}
    if ingles:
        item["idioma"] = "en"
    return item


def populacao_oficial(decls: dict[str, dict], a3: str, ofi: Oficialidade) -> dict | None:
    """P1082 mais recente (P585) cuja referência é o órgão de estatística/censo do próprio país."""
    candidatas = []
    for d in decls.values():
        if not d["data"] or d["valor"] is None:
            continue
        for ref in d["refs"].values():
            if ref_excluida(ref):
                continue
            a = ofi.avaliar(ref, a3)
            if a["estatistica"]:
                candidatas.append((d["data"], d, a))
                break
    if not candidatas:
        return None
    data, d, a = max(candidatas, key=lambda x: x[0])
    item = {"v": int(round(float(d["valor"]))), "ano": data[:4].lstrip("+"), "f": "wikidata", "ref": a["ref"],
            "oficial": True}
    if a["org"]:
        item["org"] = a["org"]
    return item


# ---------------------------------------------------------------------------------------------------------------


def escrever_json(caminho: Path, obj, indent=None):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        if indent:
            json.dump(obj, f, ensure_ascii=False, indent=indent)
            f.write("\n")
        else:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    os.replace(tmp, caminho)
    log(f"  gravado {caminho.relative_to(RAIZ)} ({caminho.stat().st_size / 1e3:.0f} kB)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--saida", type=Path, default=SAIDA_PADRAO, help="pasta public/assets")
    args = ap.parse_args()
    saida = args.saida.resolve()
    CACHE.mkdir(parents=True, exist_ok=True)

    nep = paises_ne()
    dados = {a3: {"campos": {}, "texto": {}} for a3 in sorted(nep)}
    indicadores = {}

    # Banco Mundial
    log("Banco Mundial:")
    econ, acesso_bm = wb_economias()
    mapa_wb, wb_sem = casar_wb(econ, nep)
    log(f"  {len(econ)} economias (sem agregados); casadas com o Natural Earth: {len(mapa_wb)}; sem par: {wb_sem}")
    for wb, a3 in mapa_wb.items():
        c = econ[wb]
        t = dados[a3]["texto"]
        for campo, valor, tabela in (("regiao", c["region"]["value"].strip(), REGIOES_BM),
                                     ("renda", c["incomeLevel"]["value"].strip(), RENDA_BM)):
            if not valor or valor == "Not classified":
                continue
            t[campo] = {"v": tabela[valor], "f": "bm_paises"} if valor in tabela else \
                {"v": valor, "f": "bm_paises", "idioma": "en"}
    acesso_wdi = None
    for codigo, (nome_pt, unidade, origem) in INDICADORES.items():
        linhas, meta, acesso = wb_indicador(codigo)
        acesso_wdi = min(acesso_wdi or acesso, acesso)
        n = 0
        for ln in linhas:
            wb = ln["countryiso3code"] or ln["country"]["id"]
            if wb not in mapa_wb or ln["value"] is None:
                continue
            dados[mapa_wb[wb]]["campos"][codigo] = {"v": ln["value"], "ano": str(ln["date"]), "f": "wdi"}
            n += 1
        indicadores[codigo] = {"nome": nome_pt, "unidade": unidade, "fonte": "wdi", "origem": origem,
                               "nome_en": meta["name"]}
        log(f"  {codigo}: {n} países")

    # PNUD
    log("PNUD:")
    idh, acesso_hdr, hdr_sem = hdr_idh(nep)
    for a3, v in idh.items():
        dados[a3]["campos"]["HDI"] = v
    indicadores["HDI"] = {"nome": "Índice de Desenvolvimento Humano (IDH)", "unidade": "índice 0–1",
                          "fonte": "pnud_idh", "origem": "PNUD, com dados nacionais harmonizados por agências da ONU",
                          "nome_en": "Human Development Index (HDI)"}
    log(f"  IDH para {len(idh)} países; códigos sem par: {hdr_sem or 'nenhum'}")

    # Wikidata
    log("Wikidata:")
    qid_de = {a3: WD_QID_EXCECOES.get(a3) or ne.nulo99(r.get("WIKIDATAID")) for a3, r in nep.items()}
    sem_qid = sorted(a3 for a3, q in qid_de.items() if not q)
    a3_de = defaultdict(list)
    for a3, q in qid_de.items():
        if q:
            a3_de[q].append(a3)
    ofi = Oficialidade(nep, qid_de)
    acesso_wd = None
    for campo, prop in WD_PROPS.items():
        linhas, acesso = wikidata_prop(prop, [q for q in qid_de.values() if q])
        acesso_wd = min(acesso_wd or acesso, acesso)
        decl = agrupar_declaracoes(linhas)
        n = 0
        for qid, decls in decl.items():
            for a3 in a3_de.get(qid, []):
                if campo == "POP_OFICIAL":
                    item = populacao_oficial(decls, a3, ofi)
                    if item:
                        dados[a3]["campos"][campo] = item
                else:
                    item = textos_wikidata(campo, decls, a3, ofi)
                    if item:
                        dados[a3]["texto"][campo] = item
                n += bool(item)
        log(f"  {campo} ({prop}): {len(linhas)} linhas, {n} países")
    if sem_qid:
        log(f"  países sem item no Wikidata: {sem_qid}")
    indicadores["POP_OFICIAL"] = {"nome": "População oficial (instituto nacional de estatística)", "unidade": "pessoas",
                                  "fonte": "wikidata", "origem": "órgão de estatística ou censo do próprio país, "
                                  "citado na declaração do Wikidata"}
    for codigo, (nome, fonte) in TEXTOS.items():
        indicadores[codigo] = {"nome": nome, "unidade": None, "fonte": fonte}

    escrever_json(saida / "dados" / "paises_dados.json", dados)
    escrever_json(saida / "dados" / "indicadores.json", indicadores)

    sem_bm = sorted(a3 for a3 in dados if not any(c["f"] == "wdi" for c in dados[a3]["campos"].values()))
    log(f"países do Natural Earth sem dados do Banco Mundial ({len(sem_bm)}): {', '.join(sem_bm)}")
    com_oficial = sorted(a3 for a3, d in dados.items()
                         if any(x.get("oficial") for x in list(d["campos"].values()) + list(d["texto"].values())))
    log(f"países com ao menos um campo oficial: {len(com_oficial)}; com POP_OFICIAL: "
        f"{sum('POP_OFICIAL' in d['campos'] for d in dados.values())}")
    em_ingles = [(a3, k) for a3, d in dados.items() for k, x in d["texto"].items() if x.get("idioma") == "en"]
    log(f"textos marcados em inglês: {len(em_ingles)} {em_ingles[:20]}")

    fontes = {
        "fontes": {
            "wdi": {
                "nome": "World Development Indicators", "org": "Banco Mundial",
                "url": "https://datacatalog.worldbank.org/search/dataset/0037712/World-Development-Indicators",
                "licenca": "CC BY 4.0 (alguns indicadores de terceiros, como SIPRI e IISS, têm termos próprios)",
                "descricao": "Indicadores harmonizados que o Banco Mundial compila a partir dos sistemas estatísticos "
                             "nacionais (institutos de estatística, bancos centrais, ministérios) e de agências "
                             "internacionais especializadas (ONU, FMI, OIT, FAO, SIPRI...).",
                "citacao": "World Bank (2026). World Development Indicators. API v2 (api.worldbank.org), "
                           "valor mais recente disponível por país (mrnev=1).",
                "acesso": acesso_wdi,
            },
            "bm_paises": {
                "nome": "Classificação de países do Banco Mundial (região e nível de renda)", "org": "Banco Mundial",
                "url": "https://api.worldbank.org/v2/country?format=json&per_page=400",
                "licenca": "CC BY 4.0",
                "descricao": "Região e grupo de renda (RNB per capita, método Atlas) de cada economia; nomes "
                             "traduzidos por tabela fixa.",
                "citacao": "World Bank (2026). Country and lending groups, API v2.",
                "acesso": acesso_bm,
            },
            "pnud_idh": {
                "nome": "Human Development Report 2025: índices compostos, série histórica completa",
                "org": "PNUD (Escritório do Relatório de Desenvolvimento Humano)", "url": HDR_URL,
                "licenca": "CC BY 3.0 IGO",
                "descricao": "IDH calculado pelo PNUD a partir de dados nacionais harmonizados pela Divisão de "
                             "População da ONU, UNESCO, Banco Mundial e FMI.",
                "citacao": "UNDP (2025). Human Development Report 2025. Composite indices time series 1990–2023.",
                "acesso": acesso_hdr,
            },
            "wikidata": {
                "nome": "Wikidata", "org": "Wikimedia Foundation", "url": "https://www.wikidata.org/",
                "licenca": "CC0 1.0 (domínio público)",
                "descricao": "Declarações vigentes (sem data de fim, melhor posto) de capital, forma de governo, idiomas "
                             "oficiais, chefes de Estado e de governo, moeda, fundação e população, consultadas em "
                             "lote por SPARQL. Cada valor traz a referência citada na declaração (ref, org) e "
                             "oficial=true quando ela é de um órgão do próprio país. Referências ao CIA World "
                             "Factbook são descartadas.",
                "citacao": "Wikidata, query.wikidata.org/sparql (rótulos pt-br → pt → mul → en).",
                "acesso": acesso_wd,
            },
        },
        "arquivos": {
            "dados/paises_dados.json": {
                "fontes": ["wdi", "bm_paises", "pnud_idh", "wikidata", "naturalearth"],
                "processo": "chave ADM0_A3 do Natural Earth; Banco Mundial casado por ISO_A3_EH (XKX→KOS; Ilhas do "
                            "Canal sem par); WDI valor mais recente (mrnev=1) com o ano; IDH = último ano não vazio "
                            "da série do PNUD; textos do Wikidata pelo WIKIDATAID do NE (PSX→Q219060) com referência "
                            "e marca de oficialidade; POP_OFICIAL = P1082 mais recente citando o órgão de estatística "
                            "do país; região e renda traduzidas por tabela; textos sem rótulo em português ficam com "
                            "idioma=en",
            },
            "dados/indicadores.json": {
                "fontes": ["wdi", "pnud_idh", "wikidata"],
                "processo": "nome, unidade e origem em português escritos à mão; nome_en vem dos metadados da API",
            },
        },
    }
    escrever_json(FONTES_ARQ, fontes, indent=2)

    b = dados.get("BRA", {})
    log("amostra BRA:")
    for k in ("SP.POP.TOTL", "POP_OFICIAL", "NY.GDP.MKTP.CD", "MS.MIL.XPND.GD.ZS", "HDI"):
        log(f"  {k}: {b['campos'].get(k)}")
    for k in TEXTOS:
        log(f"  {k}: {b['texto'].get(k)}")


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Dados dos países do Morgenthau, com fonte, ano e licença em cada campo.

Fontes (todas baixadas para `.cache/pipeline/paises/` e reaproveitadas nas execuções seguintes):
- Banco Mundial, World Development Indicators (API v2): uma requisição em lote por indicador (`mrnev=1`,
  valor mais recente não vazio de cada economia), mais os metadados das economias (capital, região, renda).
- PNUD, Human Development Report 2025: série histórica completa dos índices compostos (CSV); IDH mais recente.
- CIA World Factbook (domínio público), pelo espelho github.com/factbook/factbook.json (um JSON por código GEC),
  num commit fixo. A CIA encerrou o Factbook em fevereiro de 2026; a última atualização dos dados no espelho é de
  22/01/2026.

Grava `dados/paises_dados.json`, `dados/indicadores.json` (formato em `docs/DADOS.md`) e
`pipeline/fontes/paises.json`. As chaves de país são ADM0_A3 do Natural Earth (as mesmas de `territorio/paises.json`).

Valores livres (texto do Factbook, região e nível de renda do Banco Mundial) ficam no original em inglês.

Uso:
    /home/user/.venv-morg/bin/python pipeline/paises.py [--saida public/assets]
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import natural_earth as ne  # noqa: E402  (reaproveita o download e a leitura do admin-0)

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / ".cache" / "pipeline" / "paises"
SAIDA_PADRAO = RAIZ / "public" / "assets"
FONTES_ARQ = RAIZ / "pipeline" / "fontes" / "paises.json"

WB_API = "https://api.worldbank.org/v2"
HDR_URL = "https://hdr.undp.org/sites/default/files/2025_HDR/HDR25_Composite_indices_complete_time_series.csv"
FACTBOOK_REPO = "https://github.com/factbook/factbook.json"
FACTBOOK_COMMIT = "144d6977b2b01ac1cbd220de754c0a005616760b"  # master em 2026-09-11 (dados de 2026-01-22)
FACTBOOK_DATA = "2026-01-22"

# Indicadores WDI (DADOS.md). Nome e unidade em português; o nome original vem da API.
INDICADORES = {
    "SP.POP.TOTL": ("População total", "pessoas"),
    "NY.GDP.MKTP.CD": ("PIB (US$ correntes)", "US$"),
    "NY.GDP.PCAP.CD": ("PIB per capita (US$ correntes)", "US$"),
    "NY.GDP.MKTP.KD.ZG": ("Crescimento do PIB real", "% ao ano"),
    "FP.CPI.TOTL.ZG": ("Inflação (preços ao consumidor)", "% ao ano"),
    "SL.UEM.TOTL.ZS": ("Desemprego (estimativa modelada da OIT)", "% da força de trabalho"),
    "MS.MIL.XPND.GD.ZS": ("Gasto militar", "% do PIB"),
    "MS.MIL.XPND.CD": ("Gasto militar (US$ correntes)", "US$"),
    "MS.MIL.TOTL.P1": ("Efetivo das forças armadas", "pessoas"),
    "SP.DYN.LE00.IN": ("Expectativa de vida ao nascer", "anos"),
    "SP.DYN.TFRT.IN": ("Taxa de fecundidade", "filhos por mulher"),
    "SP.URB.TOTL.IN.ZS": ("População urbana", "% da população"),
    "EN.POP.DNST": ("Densidade demográfica", "hab./km² de terra"),
    "AG.SRF.TOTL.K2": ("Área total (superfície)", "km²"),
    "AG.LND.FRST.ZS": ("Área de florestas", "% da área de terra"),
    "AG.LND.ARBL.ZS": ("Terra arável", "% da área de terra"),
    "EG.ELC.ACCS.ZS": ("Acesso à eletricidade", "% da população"),
    "EG.ELC.RNEW.ZS": ("Eletricidade de fontes renováveis", "% da geração"),
    "IT.NET.USER.ZS": ("Usuários de internet", "% da população"),
    "NE.EXP.GNFS.ZS": ("Exportações de bens e serviços", "% do PIB"),
    "NE.IMP.GNFS.ZS": ("Importações de bens e serviços", "% do PIB"),
    "SI.POV.GINI": ("Índice de Gini", "índice 0–100"),
    "EN.GHG.CO2.PC.CE.AR5": ("Emissões de CO₂ per capita (exclui uso da terra)", "t CO₂e por habitante"),
}
TEXTOS = {
    "capital": ("Capital", "bm_paises"),
    "regiao": ("Região (classificação do Banco Mundial)", "bm_paises"),
    "renda": ("Nível de renda (classificação do Banco Mundial)", "bm_paises"),
    "governo": ("Tipo de governo", "cia_factbook"),
    "idiomas": ("Idiomas", "cia_factbook"),
    "chefe_estado": ("Chefe de Estado", "cia_factbook"),
    "independencia": ("Independência", "cia_factbook"),
}

# Economias do Banco Mundial → ADM0_A3 quando o ISO_A3_EH do Natural Earth não resolve.
WB_EXCECOES = {
    "XKX": "KOS",  # Kosovo: código próprio do Banco Mundial; ISO_A3_EH = -99 no Natural Earth
    "CHI": None,  # Ilhas do Canal: agregado de Jersey e Guernsey; não dá para dividir entre JEY e GGY
}
# Natural Earth (ADM0_A3) → código GEC do Factbook quando o nome não casa.
CIA_EXCECOES = {
    "SHN": "sh",  # Saint Helena, Ascension, and Tristan da Cunha (vírgulas no nome)
    "ESB": "dx",  # Dhekelia
    "WSB": "ax",  # Akrotiri
    "UMI": "um",  # o Factbook cobre as ilhas-refúgio; Wake (wq) fica de fora
}
# Unidades do Natural Earth sem equivalente único no Factbook (documentadas, não casadas).
CIA_SEM_EQUIVALENTE = {
    "PSX": "Factbook separa West Bank (we) e Gaza Strip (gz)",
    "IOA": "Factbook separa Christmas Island (kt) e Cocos (Keeling) Islands (ck)",
    "ALD": "Åland não tem verbete próprio (está em Finland)",
    "SOL": "Somalilândia não tem verbete próprio (está em Somalia)",
    "CYN": "Chipre do Norte não tem verbete próprio (está em Cyprus)",
}


def log(*a):
    print(*a, flush=True)


def hoje() -> str:
    return dt.date.today().isoformat()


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
            if not binario and "json" in url + str(params):
                json.loads(r.content)  # garante que veio JSON inteiro
            tmp = destino.with_suffix(destino.suffix + ".parcial")
            tmp.write_bytes(r.content)
            os.replace(tmp, destino)
            return destino
        except (requests.RequestException, ValueError) as e:
            erro = e
            time.sleep(3 * (tentativa + 1))
    raise SystemExit(f"falha ao baixar {url}: {erro}")


# ---------------------------------------------------------------------------------------------------------------
# Natural Earth (lista de países)


def paises_ne() -> dict[str, dict]:
    zp, _ = ne.baixar("paises")
    saida = {}
    for rec, _g in ne.ler(zp):
        saida[rec["ADM0_A3"]] = rec
    return saida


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


def casar_wb(econ: dict, ne_paises: dict) -> tuple[dict, list]:
    """Código do Banco Mundial → ADM0_A3. Preferência: ADM0_A3 igual ao código; senão a única unidade do
    Natural Earth com esse ISO_A3_EH; senão a tabela de exceções."""
    por_iso = defaultdict(list)
    for a3, r in ne_paises.items():
        if ne.nulo99(r["ISO_A3_EH"]):
            por_iso[r["ISO_A3_EH"]].append(a3)
    mapa, sem = {}, []
    for wb in econ:
        if wb in WB_EXCECOES:
            if WB_EXCECOES[wb]:
                mapa[wb] = WB_EXCECOES[wb]
            else:
                sem.append(wb)
            continue
        cand = por_iso.get(wb, [])
        if wb in ne_paises:
            mapa[wb] = wb
        elif len(cand) == 1:
            mapa[wb] = cand[0]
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
    por_iso = defaultdict(list)
    for a3, r in ne_paises.items():
        if ne.nulo99(r["ISO_A3_EH"]):
            por_iso[r["ISO_A3_EH"]].append(a3)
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
# CIA World Factbook


def factbook_dir() -> Path:
    """Checkout do espelho factbook.json no commit fixo (zip do codeload; se bloqueado, git)."""
    destino = CACHE / "factbook.json"
    marca = destino / ".commit"
    if marca.exists() and marca.read_text().strip() == FACTBOOK_COMMIT:
        return destino
    zp = CACHE / f"factbook-{FACTBOOK_COMMIT[:12]}.zip"
    try:
        obter(f"https://codeload.github.com/factbook/factbook.json/zip/{FACTBOOK_COMMIT}", zp, binario=True)
        tmp = CACHE / "factbook.tmp"
        with zipfile.ZipFile(zp) as z:
            z.extractall(tmp)
        raiz = next(tmp.iterdir())
        if destino.exists():
            subprocess.run(["rm", "-rf", str(destino)], check=True)
        raiz.rename(destino)
        subprocess.run(["rm", "-rf", str(tmp)], check=True)
    except SystemExit:
        log("  codeload indisponível; usando git")
        if not (destino / ".git").exists():
            subprocess.run(["git", "init", "-q", str(destino)], check=True)
        git = ["git", "-C", str(destino)]
        if subprocess.run(git + ["cat-file", "-e", FACTBOOK_COMMIT], capture_output=True).returncode != 0:
            subprocess.run(git + ["fetch", "-q", "--depth", "1", FACTBOOK_REPO, FACTBOOK_COMMIT], check=True)
        subprocess.run(git + ["checkout", "-q", "--force", FACTBOOK_COMMIT], check=True)
    marca.write_text(FACTBOOK_COMMIT + "\n")
    return destino


def limpar(texto: str | None) -> str | None:
    if not texto:
        return None
    t = re.sub(r"<br\s*/?>", " ", texto)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    t = re.sub(r"\s+", " ", t).strip()
    return t or None


def normalizar(nome: str) -> str:
    n = unicodedata.normalize("NFKD", html.unescape(nome)).encode("ascii", "ignore").decode().lower()
    n = n.replace("&", " and ")
    n = re.sub(r"[^a-z0-9 ]+", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return re.sub(r"^the ", "", n)


def variantes(nome: str | None) -> set[str]:
    """Nome normalizado e, para "Korea, South" / "Gambia, The", a forma invertida."""
    if not nome or nome == "-99":
        return set()
    v = {normalizar(nome)}
    if nome.count(",") == 1:
        a, b = (x.strip() for x in nome.split(","))
        v.add(normalizar(f"{b} {a}"))
    return v - {""}


def texto_em(d: dict, *caminho):
    for k in caminho:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    if isinstance(d, dict):
        return d.get("text")
    return d if isinstance(d, str) else None


def carregar_factbook() -> dict[str, dict]:
    base = factbook_dir()
    verbetes = {}
    for regiao in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if regiao.name == "meta":
            continue
        for arq in sorted(regiao.glob("*.json")):
            d = json.loads(arq.read_text(encoding="utf-8"))
            nomes = set()
            cn = d.get("Government", {}).get("Country name", {}) or {}
            for campo in ("conventional short form", "conventional long form", "local short form", "local long form",
                          "abbreviation"):
                t = limpar(texto_em(cn, campo))
                if t and t.lower() != "none":
                    nomes |= variantes(t)
            idiomas = d.get("People and Society", {}).get("Languages")
            verbetes[arq.stem] = {
                "arquivo": f"{regiao.name}/{arq.name}",
                "nomes": nomes,
                "governo": limpar(texto_em(d, "Government", "Government type")),
                "idiomas": limpar(texto_em(idiomas, "Languages") if isinstance(idiomas, dict) and "Languages" in idiomas
                                  else texto_em(idiomas or {})),
                "chefe_estado": limpar(texto_em(d, "Government", "Executive branch", "chief of state")),
                "independencia": limpar(texto_em(d, "Government", "Independence")),
            }
    return verbetes


def casar_cia(ne_paises: dict, fb: dict) -> tuple[dict, list[str]]:
    """ADM0_A3 → GEC. 1º: NAME_CIAWF do Natural Earth (o nome do verbete no Factbook) contra os nomes oficiais
    do verbete; 2º: FIPS_10 (= GEC na maioria) quando o NE não tem NAME_CIAWF; 3º: tabela de exceções.
    Conflitos nome × FIPS e ambiguidades vão para o relatório."""
    por_nome = defaultdict(set)
    for gec, v in fb.items():
        for n in v["nomes"]:
            por_nome[n].add(gec)
    mapa, relato = {}, []
    for a3, r in sorted(ne_paises.items()):
        fips = (ne.nulo99(r.get("FIPS_10")) or "").lower() or None
        if a3 in CIA_EXCECOES:
            mapa[a3] = CIA_EXCECOES[a3]
            relato.append(f"{a3} → {CIA_EXCECOES[a3]} (tabela de exceções)")
            continue
        if a3 in CIA_SEM_EQUIVALENTE:
            relato.append(f"{a3} sem verbete: {CIA_SEM_EQUIVALENTE[a3]}")
            continue
        cand = set()
        for n in variantes(r.get("NAME_CIAWF")):
            cand |= por_nome.get(n, set())
        if len(cand) == 1:
            gec = cand.pop()
            if fips and fips in fb and fips != gec:
                relato.append(f"{a3}: nome casa {gec}, FIPS_10 diz {fips} (vale o nome)")
            mapa[a3] = gec
        elif len(cand) > 1:
            if fips in cand:
                mapa[a3] = fips
                relato.append(f"{a3}: nome ambíguo {sorted(cand)}, desempate por FIPS_10 = {fips}")
            else:
                relato.append(f"{a3}: nome ambíguo {sorted(cand)}, não casado")
        elif not ne.nulo99(r.get("NAME_CIAWF")) and fips and fips in fb:
            mapa[a3] = fips
            relato.append(f"{a3} → {fips} (sem NAME_CIAWF; por FIPS_10)")
        else:
            relato.append(f"{a3} ({r['NAME']}) sem verbete no Factbook")
    usados = defaultdict(list)
    for a3, gec in mapa.items():
        usados[gec].append(a3)
    for gec, a3s in usados.items():
        if len(a3s) > 1:
            relato.append(f"AVISO verbete {gec} usado por {a3s}")
    return mapa, relato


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
        if c.get("capitalCity", "").strip():
            t["capital"] = {"v": c["capitalCity"].strip(), "f": "bm_paises"}
        if c["region"]["value"].strip():
            t["regiao"] = {"v": c["region"]["value"].strip(), "f": "bm_paises"}
        if c["incomeLevel"]["value"].strip() and c["incomeLevel"]["id"] != "INX":
            t["renda"] = {"v": c["incomeLevel"]["value"].strip(), "f": "bm_paises"}
    acesso_wdi = None
    for codigo, (nome_pt, unidade) in INDICADORES.items():
        linhas, meta, acesso = wb_indicador(codigo)
        acesso_wdi = min(acesso_wdi or acesso, acesso)
        n = 0
        for ln in linhas:
            wb = ln["countryiso3code"] or ln["country"]["id"]
            if wb not in mapa_wb or ln["value"] is None:
                continue
            dados[mapa_wb[wb]]["campos"][codigo] = {"v": ln["value"], "ano": str(ln["date"]), "f": "wdi"}
            n += 1
        indicadores[codigo] = {"nome": nome_pt, "unidade": unidade, "fonte": "wdi", "nome_en": meta["name"],
                               "origem": (meta.get("sourceOrganization") or "").strip() or None}
        log(f"  {codigo}: {n} países")

    # PNUD
    log("PNUD:")
    idh, acesso_hdr, hdr_sem = hdr_idh(nep)
    for a3, v in idh.items():
        dados[a3]["campos"]["HDI"] = v
    indicadores["HDI"] = {"nome": "Índice de Desenvolvimento Humano (IDH)", "unidade": "índice 0–1",
                          "fonte": "pnud_idh", "nome_en": "Human Development Index (HDI)", "origem": "UNDP HDRO"}
    log(f"  IDH para {len(idh)} países; códigos sem par: {hdr_sem or 'nenhum'}")

    # CIA World Factbook
    log("CIA World Factbook:")
    fb = carregar_factbook()
    mapa_cia, relato = casar_cia(nep, fb)
    for a3, gec in mapa_cia.items():
        v = fb[gec]
        for campo in ("governo", "idiomas", "chefe_estado", "independencia"):
            if v[campo] and v[campo].lower() not in ("none", "na", "n/a"):
                dados[a3]["texto"][campo] = {"v": v[campo], "f": "cia_factbook", "gec": gec}
    usados = set(mapa_cia.values())
    log(f"  {len(fb)} verbetes; casados: {len(mapa_cia)} países")
    for linha in relato:
        log(f"   - {linha}")
    log(f"  verbetes sem país no Natural Earth: {sorted(g for g in fb if g not in usados)}")

    for codigo, (nome, fonte) in TEXTOS.items():
        indicadores[codigo] = {"nome": nome, "unidade": None, "fonte": fonte}

    escrever_json(saida / "dados" / "paises_dados.json", dados)
    escrever_json(saida / "dados" / "indicadores.json", indicadores)

    sem_bm = sorted(a3 for a3 in dados if not any(c["f"] == "wdi" for c in dados[a3]["campos"].values()))
    log(f"países do Natural Earth sem dados do Banco Mundial ({len(sem_bm)}): {', '.join(sem_bm)}")

    fontes = {
        "fontes": {
            "wdi": {
                "nome": "World Development Indicators", "org": "Banco Mundial",
                "url": "https://datacatalog.worldbank.org/search/dataset/0037712/World-Development-Indicators",
                "licenca": "CC BY 4.0 (alguns indicadores de terceiros, como SIPRI e IISS, têm termos próprios)",
                "citacao": "World Bank (2026). World Development Indicators. API v2 (api.worldbank.org), "
                           "valor mais recente disponível por país (mrnev=1).",
                "acesso": acesso_wdi,
            },
            "bm_paises": {
                "nome": "Metadados de países e classificação por renda", "org": "Banco Mundial",
                "url": "https://api.worldbank.org/v2/country?format=json&per_page=400",
                "licenca": "CC BY 4.0",
                "citacao": "World Bank (2026). Country metadata and income classification, API v2.",
                "acesso": acesso_bm,
            },
            "pnud_idh": {
                "nome": "Human Development Report 2025: índices compostos, série histórica completa",
                "org": "PNUD (UNDP Human Development Report Office)", "url": HDR_URL,
                "licenca": "CC BY 3.0 IGO",
                "citacao": "UNDP (2025). Human Development Report 2025. Composite indices time series 1990–2023.",
                "acesso": acesso_hdr,
            },
            "cia_factbook": {
                "nome": "The World Factbook (espelho factbook.json)", "org": "CIA (EUA)",
                "url": f"{FACTBOOK_REPO}/tree/{FACTBOOK_COMMIT}",
                "licenca": "Domínio público (governo dos EUA)",
                "citacao": f"Central Intelligence Agency. The World Factbook, dados de {FACTBOOK_DATA} (última "
                           f"edição antes do encerramento em fevereiro de 2026), via github.com/factbook/factbook.json "
                           f"commit {FACTBOOK_COMMIT[:12]}.",
                "acesso": data_arquivo(CACHE / "factbook.json" / ".commit"),
            },
        },
        "arquivos": {
            "dados/paises_dados.json": {
                "fontes": ["wdi", "bm_paises", "pnud_idh", "cia_factbook", "naturalearth"],
                "processo": "chave ADM0_A3 do Natural Earth; Banco Mundial casado por ISO_A3_EH (XKX→KOS; Ilhas do "
                            "Canal sem par); WDI valor mais recente (mrnev=1) com o ano; IDH = último ano não vazio "
                            "da série do PNUD; Factbook casado por NAME_CIAWF/FIPS_10 + exceções, texto sem HTML e "
                            "sem tradução",
            },
            "dados/indicadores.json": {
                "fontes": ["wdi", "pnud_idh"],
                "processo": "nome e unidade em português escritos à mão; nome_en e origem vêm dos metadados da API",
            },
        },
    }
    escrever_json(FONTES_ARQ, fontes, indent=2)

    # Amostra
    b = dados.get("BRA", {})
    log("amostra BRA:")
    for k in ("SP.POP.TOTL", "NY.GDP.MKTP.CD", "MS.MIL.XPND.GD.ZS", "MS.MIL.XPND.CD", "HDI"):
        log(f"  {k}: {b['campos'].get(k)}")
    for k in ("capital", "renda", "governo", "chefe_estado"):
        log(f"  {k}: {b['texto'].get(k)}")


if __name__ == "__main__":
    sys.exit(main())

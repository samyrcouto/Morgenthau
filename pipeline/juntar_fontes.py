"""Junta os registros de fontes de cada etapa (pipeline/fontes/*.json) em public/assets/fontes.json.

Cada etapa do pipeline escreve o próprio arquivo de fontes; este script une tudo e avisa
quando duas etapas descrevem a mesma fonte de formas diferentes.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


# Nome curto em português mostrado na interface; o "nome" original (título oficial do conjunto de dados) fica como referência.
NOMES_CURTOS = {
    "nasa_gibs": "Serviço de imagens da NASA (GIBS)",
    "modis_mcd12q1": "Cobertura do solo — NASA MODIS",
    "modis_mod13a3": "Verdor da vegetação (NDVI) — NASA MODIS",
    "modis_mod10cm": "Cobertura de neve — NASA MODIS",
    "modis_terra_sst_9km": "Temperatura da superfície do mar — NASA MODIS",
    "ghrsst_mur": "Gelo marinho — GHRSST MUR (NASA)",
    "modis_mod06": "Nuvens — NASA MODIS",
    "nasa_black_marble": "Luzes noturnas — NASA Black Marble",
    "naturalearth": "Natural Earth (fronteiras, cidades, rios)",
    "naturalearth_fisico": "Natural Earth (terra, lagos e gelo)",
    "wdi": "Indicadores de Desenvolvimento Mundial — Banco Mundial",
    "bm_paises": "Classificação de países — Banco Mundial",
    "pnud_idh": "Relatório de Desenvolvimento Humano — PNUD",
    "wikidata": "Wikidata",
    "etopo2022": "Relevo e batimetria ETOPO 2022 — NOAA",
    "gldas21": "Clima de superfície GLDAS 2.1 — NASA",
    "merra2": "Reanálise climática MERRA-2 — NASA",
    "beck2018": "Método de Köppen-Geiger — Beck et al. (2018)",
}


def juntar() -> dict:
    fontes: dict = {}
    arquivos: dict = {}
    for p in sorted((RAIZ / "pipeline" / "fontes").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for k, v in d.get("fontes", {}).items():
            if k in fontes and fontes[k] != v:
                # mantém a primeira e completa campos que faltarem
                for campo, valor in v.items():
                    fontes[k].setdefault(campo, valor)
                print(f"aviso: fonte '{k}' descrita de formas diferentes em {p.name}; mantida a primeira", file=sys.stderr)
            else:
                fontes.setdefault(k, v)
        for k, v in d.get("arquivos", {}).items():
            arquivos[k] = v
    for k, v in fontes.items():
        if k in NOMES_CURTOS:
            v["curto"] = NOMES_CURTOS[k]
        else:
            print(f"aviso: fonte '{k}' sem nome curto em português", file=sys.stderr)
    faltando = sorted({f for a in arquivos.values() for f in a.get("fontes", []) if f not in fontes})
    if faltando:
        raise SystemExit(f"fontes citadas sem descrição: {faltando}")
    return {"fontes": fontes, "arquivos": arquivos}


if __name__ == "__main__":
    saida = RAIZ / "public" / "assets" / "fontes.json"
    dados = juntar()
    saida.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(dados['fontes'])} fontes, {len(dados['arquivos'])} arquivos -> {saida}")

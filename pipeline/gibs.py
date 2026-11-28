#!/usr/bin/env python3
"""Camadas de satélite da NASA, via GIBS, para o Morgenthau (formatos em docs/DADOS.md).

Gera em public/assets/:
  vegetacao/cobertura.png          7200×3600 L, classe IGBP (MCD12Q1, maioria em 0,05°)
  vegetacao/ndvi_mensal.png        atlas 4×3 de 1800×900, ndvi = b/250, 255 = água (MOD13A3)
  vegetacao/neve_mensal.png        atlas 4×3 de 1440×720, % de neve, 255 = oceano (MOD10CM)
  oceano/temperatura_mensal.png    atlas 4×3 de 1440×720, sst = b/6 − 2, 255 = terra (MODIS Terra 9 km)
  oceano/gelo_mensal.png           atlas 4×3 de 1440×720, % de gelo marinho, 255 = terra (MUR)
  atmosfera/nuvens_mensal.png      atlas 4×3 de 1440×720, fração de nuvens 0–250 (MOD06, média diária)
  noite/luzes.png                  4096×2048 L, brilho das luzes noturnas 0–255 (Black Marble 2016)
e registra as fontes em pipeline/fontes/gibs.json.

Os valores vêm da inversão exata das paletas oficiais do GIBS (ver comum_gibs.py).
Cache dos downloads em .cache/pipeline/gibs/ (reaproveitado nas execuções seguintes).

Uso (na raiz do repositório):
  /home/user/.venv-morg/bin/python pipeline/gibs.py                  # todos os produtos
  /home/user/.venv-morg/bin/python pipeline/gibs.py ndvi neve        # só alguns
  /home/user/.venv-morg/bin/python pipeline/gibs.py --previas DIR    # tudo + imagens coloridas de conferência
  /home/user/.venv-morg/bin/python pipeline/gibs.py --verificar      # só confere os arquivos existentes
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comum_gibs as cg  # noqa: E402

# ---------------------------------------------------------------------------
# Escolhas de dados (fixas para a execução ser reprodutível)
# ---------------------------------------------------------------------------

ACESSO = "2026-11-28"          # data de acesso ao GIBS registrada no fontes
ANO = 2023                     # ano de referência das camadas mensais (NDVI, neve, gelo, nuvens)
ANO_COBERTURA = 2024           # ano mais recente do MCD12Q1 no GIBS (capabilities: 2001–2024)
ANOS_SST = (2019, 2020, 2021, 2022, 2023)  # SST: média de 5 anos (a série Terra não tem jan/jun de 2023 nem set–dez de 2022)
DIA_GELO = 15                  # gelo marinho: dia 15 de cada mês
DIAS_NUVENS = tuple(range(1, 29))  # nuvens: média dos dias 1 a 28 de cada mês
LIMIAR_NOTURNO_NUVENS = 0.0005     # usa a camada noturna de nuvens só se faltar > 0,05 % das células no mês
ANO_LUZES = 2016               # Black Marble mais recente no GIBS (2012 e 2016)

# Limites físicos para os centros dos intervalos abertos da paleta de SST:
# [-INF, 0) usa o ponto de congelamento da água do mar (−1,9 °C) e [32, +INF) usa 35 °C.
SST_MIN_FISICO = -1.9
SST_MAX_FISICO = 35.0
# Sob o gelo marinho o MODIS e o MUR do GIBS não dão SST; a água em contato com o gelo fica no ponto de
# congelamento (−1,8 °C, mesma convenção do OISST da NOAA). Limiar de gelo: 15 % (borda do gelo usual).
SST_CONGELAMENTO = -1.8
GELO_LIMIAR = 15.0

CAMADA = {
    "cobertura": "MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual",
    "ndvi": "MODIS_Terra_L3_NDVI_Monthly",
    "neve": "MODIS_Terra_L3_Snow_Cover_Monthly_Average_Pct",
    "sst_dia": "MODIS_Terra_L3_SST_Thermal_9km_Day_Monthly",
    "sst_noite": "MODIS_Terra_L3_SST_Thermal_9km_Night_Monthly",
    "gelo": "GHRSST_L4_MUR_Sea_Ice_Concentration",
    "mur_sst": "GHRSST_L4_MUR_Sea_Surface_Temperature",
    "nuvens_dia": "MODIS_Terra_Cloud_Fraction_Day",
    "nuvens_noite": "MODIS_Terra_Cloud_Fraction_Night",
    "luzes": "VIIRS_Night_Lights",
}

# Nível do WMTS usado em cada produto (resolução = 0,5625° / 2^nível)
NIVEL = {
    "cobertura": 6,   # 0,0088°: ~32 amostras por célula de 0,05° para a classe majoritária
    "ndvi": 4,        # 0,0352°: ~32 amostras por célula de 0,2°
    "neve": 3,        # 0,0703°: ~13 amostras por célula de 0,25° (produto nativo de 0,05°)
    "sst": 3,         # 0,0703°: próximo dos 9 km nativos
    "gelo": 3,
    "nuvens": 2,      # 0,1406°: ~3 amostras por célula de 0,25° em cada um dos 28 dias
    "luzes": 5,       # 0,0176°: exatamente 5×5 pixels por célula de 4096×2048
}

ARQ = {
    "cobertura": "vegetacao/cobertura.png",
    "ndvi": "vegetacao/ndvi_mensal.png",
    "neve": "vegetacao/neve_mensal.png",
    "sst": "oceano/temperatura_mensal.png",
    "gelo": "oceano/gelo_mensal.png",
    "nuvens": "atmosfera/nuvens_mensal.png",
    "luzes": "noite/luzes.png",
}

PRODUTOS = ["cobertura", "ndvi", "neve", "sst", "gelo", "nuvens", "luzes"]
RELATORIO = cg.CACHE / "relatorio.json"
FONTES_JSON = Path(__file__).resolve().parent / "fontes" / "gibs.json"


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def lut_valores(entradas: list[cg.Entrada], func) -> np.ndarray:
    """Tabela ordinal → valor (float32, NaN = sem dado) a partir de func(entrada)."""
    lut = np.full(256, np.nan, dtype=np.float32)
    for i, e in enumerate(entradas):
        v = func(e)
        if v is not None:
            lut[i] = v
    return lut


def pct(n, d) -> float:
    return round(100.0 * n / d, 3) if d else 0.0


class Contador:
    """Conta as células do domínio preenchidas em cada etapa (para o relatório)."""

    def __init__(self):
        self.etapas: dict[str, int] = {}
        self.dominio = 0

    def add(self, etapa: str, n: int) -> None:
        self.etapas[etapa] = self.etapas.get(etapa, 0) + int(n)

    def resumo(self) -> dict:
        return {k: pct(v, self.dominio) for k, v in self.etapas.items()}


def preencher_lacunas(pilha: np.ndarray, dominio: np.ndarray, cont: Contador,
                      raio_local: float | None = 2, temporal: bool = True,
                      fixo: tuple[np.ndarray, float] | None = None) -> np.ndarray:
    """Regras de DADOS.md: vizinho mais próximo e/ou média temporal.

    1. vizinho mais próximo no mesmo mês, até `raio_local` células;
    2. mês mais próximo com dado no mesmo pixel (se `temporal`);
    3. `fixo = (mascara, valor)`: células da máscara ainda sem dado recebem o valor;
    4. vizinho mais próximo sem limite.
    """
    pilha = pilha.copy()
    n = pilha.shape[0]
    cont.dominio += int(dominio.sum()) * n
    falta0 = sum(int((dominio & np.isnan(p)).sum()) for p in pilha)
    cont.add("lacunas_antes_do_preenchimento", falta0)
    if raio_local is not None:
        antes = sum(int((dominio & np.isnan(p)).sum()) for p in pilha)
        for m in range(n):
            pilha[m] = cg.preencher_vizinho(pilha[m], dominio, raio_max=raio_local)
        cont.add(f"vizinho_ate_{raio_local:g}_celulas", antes - sum(int((dominio & np.isnan(p)).sum()) for p in pilha))
    if temporal and n > 1:
        antes = sum(int((dominio & np.isnan(p)).sum()) for p in pilha)
        pilha = cg.preencher_temporal(pilha, dominio)
        cont.add("mes_mais_proximo", antes - sum(int((dominio & np.isnan(p)).sum()) for p in pilha))
    if fixo is not None:
        masc, valor = fixo
        antes = sum(int((dominio & np.isnan(p)).sum()) for p in pilha)
        for m in range(n):
            alvo = dominio & masc & np.isnan(pilha[m])
            pilha[m][alvo] = valor
        cont.add("valor_fixo", antes - sum(int((dominio & np.isnan(p)).sum()) for p in pilha))
    antes = sum(int((dominio & np.isnan(p)).sum()) for p in pilha)
    for m in range(n):
        pilha[m] = cg.preencher_vizinho(pilha[m], dominio)
    cont.add("vizinho_sem_limite", antes - sum(int((dominio & np.isnan(p)).sum()) for p in pilha))
    return pilha


# ---------------------------------------------------------------------------
# Cobertura do solo (IGBP)
# ---------------------------------------------------------------------------

def classe_igbp(e: cg.Entrada) -> int | None:
    """Classe IGBP da entrada do colormap (0/17 → 0 = água). None = sem dado/não classificado."""
    if e.nodata or e.fonte is None:
        return None
    if e.fonte.strip() == "0,17":
        return 0
    v = int(e.fonte)
    return v if 0 <= v <= 17 else None


def moda_por_celula(mos: np.ndarray, classe_de: np.ndarray, largura: int, altura: int) -> np.ndarray:
    """Classe majoritária das amostras em cada célula (empate → menor classe). 255 = nenhuma amostra válida."""
    h, w = mos.shape
    cx = cg.inicios_de_bloco(cg.indices_destino(w, largura), largura)
    cy = cg.inicios_de_bloco(cg.indices_destino(h, altura), altura)
    classes = sorted({int(c) for c in classe_de if c != 255})
    saida = np.full((altura, largura), 255, dtype=np.uint8)
    passo = 120
    for t0 in range(0, altura, passo):
        t1 = min(altura, t0 + passo)
        s0 = cy[t0]
        s1 = cy[t1] if t1 < altura else h
        faixa = classe_de[mos[s0:s1]]
        inicios = cy[t0:t1] - s0
        contagem = np.zeros((len(classes), t1 - t0, largura), dtype=np.uint16)
        for k, c in enumerate(classes):
            col = np.add.reduceat(faixa == c, cx, axis=1, dtype=np.uint16)
            contagem[k] = np.add.reduceat(col, inicios, axis=0, dtype=np.uint16)
        melhor = contagem.argmax(axis=0)
        maximo = contagem.max(axis=0)
        saida[t0:t1] = np.where(maximo > 0, np.array(classes, dtype=np.uint8)[melhor], 255)
    return saida


def gerar_cobertura(rel: dict) -> np.ndarray:
    cache = cg.CACHE / "intermediarios" / f"cobertura_{ANO_COBERTURA}_n{NIVEL['cobertura']}.npy"
    if cache.exists():
        return np.load(cache)
    camada = CAMADA["cobertura"]
    data = dt.date(ANO_COBERTURA, 1, 1)
    assert cg.data_disponivel(camada, data), f"{camada} sem {data}"
    entradas = cg.carregar_colormap("MODIS_IGBP_Land_Cover_Type")
    classe_de = np.full(256, 255, dtype=np.uint8)
    for i, e in enumerate(entradas):
        c = classe_igbp(e)
        if c is not None:
            classe_de[i] = c
    est = cg.Estatistica()
    log(f"cobertura: baixando {camada} {data} (nível {NIVEL['cobertura']})")
    mos = cg.mosaico_ordinais(camada, data.isoformat(), NIVEL["cobertura"], entradas, est)
    log("cobertura: classe majoritária em 0,05°")
    cob = moda_por_celula(mos, classe_de, 7200, 3600)
    del mos
    sem = cob == 255
    n_sem = int(sem.sum())
    if n_sem:
        v = np.where(sem, np.nan, cob.astype(np.float32))
        v = cg.preencher_vizinho(v, np.ones_like(sem))
        cob = v.astype(np.uint8)
    rel["cobertura"] = {
        "camada": camada, "datas": [data.isoformat()], "nivel": NIVEL["cobertura"],
        "pct_cor_inexata": round(est.pct_inexato(), 6), "ladrilhos_ausentes": est.ladrilhos_ausentes,
        "pct_celulas_preenchidas_vizinho": pct(n_sem, cob.size),
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.save(cache, cob)
    return cob


def mascaras(cob: np.ndarray) -> dict:
    """Máscaras derivadas da cobertura (0 = água): fração de água por célula das grades do jogo."""
    agua = cob == 0
    return {
        "agua005": agua,
        "terra_1800": cg.fracao_em_blocos(~agua, 1800, 900) >= 0.5,
        "gelo_perm_1800": cg.fracao_em_blocos(cob == 15, 1800, 900) >= 0.5,
        "terra_1440": cg.fracao_em_blocos(~agua, 1440, 720) >= 0.5,
    }


# ---------------------------------------------------------------------------
# NDVI mensal (MOD13A3)
# ---------------------------------------------------------------------------

def gerar_ndvi(masc: dict, rel: dict) -> np.ndarray:
    camada = CAMADA["ndvi"]
    entradas = cg.carregar_colormap("MODIS_L3_NDVI")
    # centro do intervalo em unidades de NDVI; negativos → 0 (DADOS.md)
    lut = lut_valores(entradas, lambda e: None if e.nodata else max(0.0, cg.centro(e.valor)))
    est = cg.Estatistica()
    nivel = NIVEL["ndvi"]
    agua005 = masc["agua005"]
    meses, datas = [], []
    for m in range(1, 13):
        data = dt.date(ANO, m, 1)
        assert cg.data_disponivel(camada, data), f"{camada} sem {data}"
        log(f"ndvi: {data}")
        mos = cg.mosaico_ordinais(camada, data.isoformat(), nivel, entradas, est)
        h, w = mos.shape

        def faixa(y0, y1, mos=mos, h=h, w=w):
            v = lut[mos[y0:y1]]
            v[cg.mascara_em_amostras(agua005, w, h, y0, y1)] = np.nan  # só amostras de terra
            return v

        soma, n = cg.media_por_celula(faixa, h, w, 1800, 900)
        meses.append(np.where(n > 0, soma / np.maximum(n, 1), np.nan).astype(np.float32))
        datas.append(data.isoformat())
    pilha = np.stack(meses)
    terra = masc["terra_1800"]
    cont = Contador()
    # Gelo permanente (IGBP 15) sem nenhum dado no ano: NDVI de neve/gelo é ≤ 0, codificado como 0.
    pilha = preencher_lacunas(pilha, terra, cont, raio_local=2, temporal=True,
                              fixo=(masc["gelo_perm_1800"], 0.0))
    saida = []
    for m in range(12):
        b = np.clip(np.rint(np.nan_to_num(pilha[m]) * 250.0), 0, 250).astype(np.uint8)
        b[~terra] = 255
        saida.append(b)
    rel["ndvi"] = {"camada": camada, "datas": datas, "nivel": nivel,
                   "pct_cor_inexata": round(est.pct_inexato(), 6), "ladrilhos_ausentes": est.ladrilhos_ausentes,
                   "preenchimento_pct_celulas_terra": cont.resumo()}
    return cg.montar_atlas(saida)


# ---------------------------------------------------------------------------
# Neve mensal (MOD10CM)
# ---------------------------------------------------------------------------

def valor_neve(e: cg.Entrada) -> float | None:
    if e.valor is None or e.nodata:
        return None  # classes (sem dado, noite, nuvem, água, ...) não têm `value`
    a, b = cg.intervalo(e.valor)
    return a if a == b and 0 <= a <= 100 else None


def gerar_neve(masc: dict, rel: dict) -> np.ndarray:
    camada = CAMADA["neve"]
    entradas = cg.carregar_colormap("MODIS_NDSI_Snow_Cover")
    lut = lut_valores(entradas, valor_neve)
    est = cg.Estatistica()
    nivel = NIVEL["neve"]
    meses, datas = [], []
    for m in range(1, 13):
        data = dt.date(ANO, m, 1)
        assert cg.data_disponivel(camada, data), f"{camada} sem {data}"
        log(f"neve: {data}")
        mos = cg.mosaico_ordinais(camada, data.isoformat(), nivel, entradas, est)
        h, w = mos.shape
        soma, n = cg.media_por_celula(lambda y0, y1, mos=mos: lut[mos[y0:y1]], h, w, 1440, 720)
        meses.append(np.where(n > 0, soma / np.maximum(n, 1), np.nan).astype(np.float32))
        datas.append(data.isoformat())
    pilha = np.stack(meses)
    terra = masc["terra_1440"]
    cont = Contador()
    pilha = preencher_lacunas(pilha, terra, cont, raio_local=2, temporal=True)
    saida = []
    for m in range(12):
        b = np.clip(np.rint(np.nan_to_num(pilha[m])), 0, 100).astype(np.uint8)
        b[~terra] = 255
        saida.append(b)
    rel["neve"] = {"camada": camada, "datas": datas, "nivel": nivel,
                   "pct_cor_inexata": round(est.pct_inexato(), 6), "ladrilhos_ausentes": est.ladrilhos_ausentes,
                   "preenchimento_pct_celulas_terra": cont.resumo()}
    return cg.montar_atlas(saida)


# ---------------------------------------------------------------------------
# Temperatura da superfície do mar (MODIS Terra 9 km, média de 5 anos)
# ---------------------------------------------------------------------------

def linhas_de_ladrilho(lacunas: np.ndarray, nivel: int) -> list[int]:
    """Linhas de ladrilhos do nível que cobrem as linhas da grade com lacunas."""
    altura = lacunas.shape[0]
    _, h, _, nlin = cg.dimensoes(nivel)
    ys = np.nonzero(lacunas.any(axis=1))[0]
    lin = {int(((y + 0.5) / altura * h) // cg.LADRILHO) for y in ys}
    return sorted(li for li in lin if li < nlin)


def media_anos(camada: str, entradas, lut, nivel: int, mes: int, est: cg.Estatistica,
               datas: list, linhas: list[int] | None = None, dia: int = 1) -> np.ndarray:
    """Média (peso igual por ano) das médias por célula de 1440×720 nos ANOS_SST (data ano-mês-dia)."""
    anuais = []
    for ano in ANOS_SST:
        data = dt.date(ano, mes, dia)
        if not cg.data_disponivel(camada, data):
            continue
        mos = cg.mosaico_ordinais(camada, data.isoformat(), nivel, entradas, est, linhas=linhas)
        h, w = mos.shape
        soma, n = cg.media_por_celula(lambda y0, y1, mos=mos: lut[mos[y0:y1]], h, w, 1440, 720)
        anuais.append(np.where(n > 0, soma / np.maximum(n, 1), np.nan))
        datas.append(data.isoformat())
    if not anuais:
        return np.full((720, 1440), np.nan, dtype=np.float32)
    pilha = np.stack(anuais)
    validos = (~np.isnan(pilha)).sum(0)
    return np.where(validos > 0, np.nansum(pilha, 0) / np.maximum(validos, 1), np.nan).astype(np.float32)


def gerar_sst(masc: dict, rel: dict) -> np.ndarray:
    entradas = cg.carregar_colormap("MODIS_Sea_Surface_Temperature")
    lut = lut_valores(entradas, lambda e: None if e.nodata else cg.centro(e.valor, SST_MIN_FISICO, SST_MAX_FISICO))
    ent_mur = cg.carregar_colormap("GHRSST_Sea_Surface_Temperature")
    lut_mur = lut_valores(ent_mur, lambda e: None if e.nodata else cg.centro(e.valor, SST_MIN_FISICO, SST_MAX_FISICO))
    est_d, est_n, est_m = cg.Estatistica(), cg.Estatistica(), cg.Estatistica()
    nivel = NIVEL["sst"]
    agua = ~masc["terra_1440"]
    meses, datas_d, datas_n, datas_m = [], [], [], []
    n_noite = n_mur = 0
    for m in range(1, 13):
        log(f"sst: mês {m:02d} (dia, {ANOS_SST[0]}–{ANOS_SST[-1]})")
        v = media_anos(CAMADA["sst_dia"], entradas, lut, nivel, m, est_d, datas_d)
        lacunas = agua & np.isnan(v)
        if lacunas.any():
            # Onde nenhum ano tem passagem diurna válida (noite polar, nuvem persistente),
            # usa o produto noturno do mesmo sensor, só nas linhas de ladrilhos necessárias.
            linhas = linhas_de_ladrilho(lacunas, nivel)
            log(f"sst: mês {m:02d} noturno nas linhas de ladrilho {linhas}")
            vn = media_anos(CAMADA["sst_noite"], entradas, lut, nivel, m, est_n, datas_n, linhas=linhas)
            usar = lacunas & ~np.isnan(vn)
            v[usar] = vn[usar]
            n_noite += int(usar.sum())
        lacunas = agua & np.isnan(v)
        if lacunas.any():
            # Mares cobertos de gelo: o MODIS não mede SST sob o gelo. A análise L4 do GHRSST MUR
            # (sem lacunas; sob o gelo, perto do congelamento) no dia DIA_GELO dos mesmos anos fecha o buraco.
            # Vizinho mais próximo levaria a água quente do Atlântico para baixo do gelo do Ártico.
            linhas = linhas_de_ladrilho(lacunas, nivel)
            log(f"sst: mês {m:02d} MUR L4 nas linhas de ladrilho {linhas}")
            vm = media_anos(CAMADA["mur_sst"], ent_mur, lut_mur, nivel, m, est_m, datas_m, linhas=linhas,
                            dia=DIA_GELO)
            usar = lacunas & ~np.isnan(vm)
            v[usar] = vm[usar]
            n_mur += int(usar.sum())
        meses.append(v)
    pilha = np.stack(meses)
    # Sob o gelo marinho (≥ 15 %, MUR do mesmo mês de ANO) a água fica no ponto de congelamento.
    gelo = calcular_gelo(masc, {})
    n_cong = 0
    for m in range(12):
        sob_gelo = agua & np.isnan(pilha[m]) & (np.nan_to_num(gelo[m]) >= GELO_LIMIAR)
        pilha[m][sob_gelo] = SST_CONGELAMENTO
        n_cong += int(sob_gelo.sum())
    cont = Contador()
    cont.add("noturno_no_lugar_do_diurno", n_noite)
    cont.add("mur_l4_no_lugar_do_modis", n_mur)
    cont.add("congelamento_sob_gelo", n_cong)
    pilha = preencher_lacunas(pilha, agua, cont, raio_local=None, temporal=False)
    saida = []
    for m in range(12):
        b = np.clip(np.rint((np.nan_to_num(pilha[m]) + 2.0) * 6.0), 0, 254).astype(np.uint8)
        b[~agua] = 255
        saida.append(b)
    resumo = cont.resumo()
    rel["sst"] = {"camada": CAMADA["sst_dia"], "camadas_lacunas": [CAMADA["sst_noite"], CAMADA["mur_sst"]],
                  "datas": sorted(set(datas_d)), "datas_noturnas": sorted(set(datas_n)),
                  "datas_mur": sorted(set(datas_m)), "nivel": nivel,
                  "pct_cor_inexata": round(est_d.pct_inexato(), 6),
                  "pct_cor_inexata_noturno": round(est_n.pct_inexato(), 6),
                  "pct_cor_inexata_mur": round(est_m.pct_inexato(), 6),
                  "ladrilhos_ausentes": est_d.ladrilhos_ausentes + est_n.ladrilhos_ausentes + est_m.ladrilhos_ausentes,
                  "preenchimento_pct_celulas_agua": resumo,
                  "meses_sem_algum_ano": {f"{m:02d}": [a for a in ANOS_SST if not cg.data_disponivel(
                      CAMADA["sst_dia"], dt.date(a, m, 1))] for m in range(1, 13)}}
    return cg.montar_atlas(saida)


# ---------------------------------------------------------------------------
# Gelo marinho (GHRSST MUR, dia 15)
# ---------------------------------------------------------------------------

_GELO: dict = {}


def calcular_gelo(masc: dict, rel: dict) -> np.ndarray:
    """Concentração de gelo marinho (%) por célula de 1440×720 em cada mês (NaN em terra)."""
    if "pilha" in _GELO:
        rel["gelo"] = _GELO["rel"]
        return _GELO["pilha"]
    camada = CAMADA["gelo"]
    nivel = NIVEL["gelo"]
    entradas = cg.carregar_colormap("GHRSST_Sea_Ice_Concentration")
    lut = lut_valores(entradas, lambda e: None if e.nodata else cg.centro(e.valor))
    est = cg.Estatistica()
    # Água do próprio MUR. O MUR só grava gelo onde há gelo, e o GIBS esconde a SST do MUR sob o gelo:
    # água = SST do MUR com valor em 15/fev ou 15/set (mínimos de gelo no sul e no norte) ou gelo com valor na data.
    # Água do MUR sem gelo = 0 %.
    ent_sst = cg.carregar_colormap("GHRSST_Sea_Surface_Temperature")
    nd_sst = [i for i, e in enumerate(ent_sst) if e.nodata]
    datas_masc = [dt.date(ANO, 2, DIA_GELO), dt.date(ANO, 9, DIA_GELO)]
    est_m = cg.Estatistica()
    agua_mur = None
    for d in datas_masc:
        log(f"gelo: máscara de água do MUR ({CAMADA['mur_sst']} {d})")
        mos_sst = cg.mosaico_ordinais(CAMADA["mur_sst"], d.isoformat(), nivel, ent_sst, est_m)
        am = ~np.isin(mos_sst, nd_sst)
        agua_mur = am if agua_mur is None else (agua_mur | am)
        del mos_sst
    agua = ~masc["terra_1440"]
    meses, datas = [], []
    for m in range(1, 13):
        data = dt.date(ANO, m, DIA_GELO)
        assert cg.data_disponivel(camada, data), f"{camada} sem {data}"
        log(f"gelo: {data}")
        mos = cg.mosaico_ordinais(camada, data.isoformat(), nivel, entradas, est)
        h, w = mos.shape

        def faixa(y0, y1, mos=mos):
            v = lut[mos[y0:y1]]
            am = agua_mur[y0:y1] | ~np.isnan(v)
            v = np.where(np.isnan(v) & am, 0.0, v).astype(np.float32)
            v[~am] = np.nan
            return v

        soma, n = cg.media_por_celula(faixa, h, w, 1440, 720)
        meses.append(np.where(n > 0, soma / np.maximum(n, 1), np.nan).astype(np.float32))
        datas.append(data.isoformat())
    pilha = np.stack(meses)
    cont = Contador()
    # Células de água do jogo (IGBP) sem nenhuma amostra de água do MUR no mês:
    #  1. vizinho mais próximo até 3 células (diferença entre as linhas de costa);
    #  2. ligadas ao oceano e sem água do MUR em nenhum mês = plataformas de gelo da Antártida
    #     (água no IGBP/MOD44W, terra no MUR) → 100 %, cobertas de gelo o ano todo;
    #  3. ligadas ao oceano (falhas do campo de gelo do MUR) → vizinho mais próximo sem limite;
    #  4. lagos interiores (não ligados ao oceano): o MUR não tem gelo de lago → 0 % de gelo marinho.
    cont.dominio = int(agua.sum()) * 12
    cont.add("sem_agua_no_mur", sum(int((agua & np.isnan(p)).sum()) for p in pilha))
    oceano = cg.componente_oceanica(agua)
    nunca_mur = agua & np.all(np.isnan(pilha), axis=0)
    for m in range(12):
        antes = int((agua & np.isnan(pilha[m])).sum())
        pilha[m] = cg.preencher_vizinho(pilha[m], agua, raio_max=3)
        depois = int((agua & np.isnan(pilha[m])).sum())
        cont.add("vizinho_ate_3_celulas", antes - depois)
        plataforma = nunca_mur & oceano & np.isnan(pilha[m])
        pilha[m][plataforma] = 100.0
        cont.add("plataforma_de_gelo_100", int(plataforma.sum()))
        antes = int((agua & np.isnan(pilha[m])).sum())
        pilha[m] = cg.preencher_vizinho(pilha[m], agua & oceano)
        depois = int((agua & np.isnan(pilha[m])).sum())
        cont.add("vizinho_sem_limite_oceano", antes - depois)
        cont.add("lago_interior_zero", depois)
        pilha[m][agua & np.isnan(pilha[m])] = 0.0
        pilha[m][~agua] = np.nan
    rel["gelo"] = {"camada": camada, "camada_mascara": CAMADA["mur_sst"],
                   "datas_mascara": [d.isoformat() for d in datas_masc],
                   "datas": datas, "nivel": nivel,
                   "pct_cor_inexata": round(est.pct_inexato(), 6),
                   "pct_cor_inexata_mascara": round(est_m.pct_inexato(), 6),
                   "ladrilhos_ausentes": est.ladrilhos_ausentes + est_m.ladrilhos_ausentes,
                   "preenchimento_pct_celulas_agua": cont.resumo()}
    _GELO["pilha"], _GELO["rel"] = pilha, rel["gelo"]
    return pilha


def gerar_gelo(masc: dict, rel: dict) -> np.ndarray:
    pilha = calcular_gelo(masc, rel)
    agua = ~masc["terra_1440"]
    saida = []
    for m in range(12):
        b = np.clip(np.rint(np.nan_to_num(pilha[m])), 0, 100).astype(np.uint8)
        b[~agua] = 255
        saida.append(b)
    return cg.montar_atlas(saida)


# ---------------------------------------------------------------------------
# Nuvens (MOD06, fração diária, média de 28 dias por mês)
# ---------------------------------------------------------------------------

def valor_nuvem(e: cg.Entrada) -> float | None:
    if e.nodata or e.valor is None:
        return None
    a, b = cg.intervalo(e.valor)
    return a if a == b else (a + b) / 2


def somar_dias(camada: str, entradas, lut, nivel: int, mes: int, est: cg.Estatistica, datas: list,
               linhas: list[int] | None = None) -> tuple[np.ndarray, np.ndarray]:
    soma = np.zeros((720, 1440))
    n = np.zeros((720, 1440))
    for d in DIAS_NUVENS:
        data = dt.date(ANO, mes, d)
        if not cg.data_disponivel(camada, data):
            continue
        mos = cg.mosaico_ordinais(camada, data.isoformat(), nivel, entradas, est, linhas=linhas)
        h, w = mos.shape
        s, c = cg.media_por_celula(lambda y0, y1, mos=mos: lut[mos[y0:y1]], h, w, 1440, 720)
        soma += s
        n += c
        datas.append(data.isoformat())
    return soma, n


def gerar_nuvens(rel: dict) -> np.ndarray:
    entradas = cg.carregar_colormap("MODIS_Cloud_Fraction")
    lut = lut_valores(entradas, valor_nuvem)
    est_d, est_n = cg.Estatistica(), cg.Estatistica()
    nivel = NIVEL["nuvens"]
    tudo = np.ones((720, 1440), dtype=bool)
    meses, datas_d, datas_n = [], [], []
    n_noite = 0
    obs_por_celula = []
    for m in range(1, 13):
        log(f"nuvens: {ANO}-{m:02d} (dias {DIAS_NUVENS[0]}–{DIAS_NUVENS[-1]}, diurno)")
        soma, n = somar_dias(CAMADA["nuvens_dia"], entradas, lut, nivel, m, est_d, datas_d)
        v = np.where(n > 0, soma / np.maximum(n, 1), np.nan)
        obs_por_celula.append(float(np.median(n)))
        lacunas = np.isnan(v)
        if lacunas.mean() > LIMIAR_NOTURNO_NUVENS:
            # A camada diurna do GIBS já cobre a noite polar (passagens descendentes do Terra); o produto
            # noturno só entra se faltar uma área relevante no mês (não ocorreu em 2023: só o polo).
            linhas = linhas_de_ladrilho(lacunas, nivel)
            log(f"nuvens: {ANO}-{m:02d} noturno nas linhas de ladrilho {linhas}")
            sn, nn = somar_dias(CAMADA["nuvens_noite"], entradas, lut, nivel, m, est_n, datas_n, linhas=linhas)
            usar = lacunas & (nn > 0)
            v[usar] = sn[usar] / nn[usar]
            n_noite += int(usar.sum())
        meses.append(v.astype(np.float32))
    pilha = np.stack(meses)
    cont = Contador()
    cont.add("noturno_no_lugar_do_diurno", n_noite)
    pilha = preencher_lacunas(pilha, tudo, cont, raio_local=None, temporal=False)
    saida = [np.clip(np.rint(pilha[m] * 2.5), 0, 250).astype(np.uint8) for m in range(12)]
    rel["nuvens"] = {"camada": CAMADA["nuvens_dia"], "camada_lacunas": CAMADA["nuvens_noite"],
                     "datas": f"{ANO}-MM-{DIAS_NUVENS[0]:02d} a {ANO}-MM-{DIAS_NUVENS[-1]:02d}",
                     "n_dias_diurnos": len(set(datas_d)), "n_dias_noturnos": len(set(datas_n)),
                     "meses_com_noturno": sorted({d[:7] for d in datas_n}), "nivel": nivel,
                     "mediana_amostras_por_celula": obs_por_celula,
                     "pct_cor_inexata": round(est_d.pct_inexato(), 6),
                     "pct_cor_inexata_noturno": round(est_n.pct_inexato(), 6),
                     "ladrilhos_ausentes": est_d.ladrilhos_ausentes + est_n.ladrilhos_ausentes,
                     "preenchimento_pct_celulas": cont.resumo()}
    return cg.montar_atlas(saida)


# ---------------------------------------------------------------------------
# Luzes noturnas (Black Marble 2016, só as luzes)
# ---------------------------------------------------------------------------

def gerar_luzes(rel: dict) -> np.ndarray:
    camada = CAMADA["luzes"]
    nivel = NIVEL["luzes"]
    data = dt.date(ANO_LUZES, 1, 1)
    assert cg.data_disponivel(camada, data)
    log(f"luzes: {camada} {data} (nível {nivel})")
    largura, altura, ncol, nlin = cg.dimensoes(nivel)
    lista = cg.baixar_mosaico(camada, data.isoformat(), nivel)
    alfa = np.zeros((nlin * cg.LADRILHO, ncol * cg.LADRILHO), dtype=np.uint8)
    modos = {}
    for li, co, caminho, ok in lista:
        if not ok:
            raise cg.ErroDownload(f"ladrilho ausente {caminho}")
        im = Image.open(caminho)
        modos[im.mode] = modos.get(im.mode, 0) + 1
        alfa[li * 512:(li + 1) * 512, co * 512:(co + 1) * 512] = np.asarray(im.convert("RGBA"))[..., 3]
    alfa = alfa[:altura, :largura]
    f = largura // 4096
    assert largura == 4096 * f and altura == 2048 * f
    media = alfa.reshape(2048, f, 4096, f).mean(axis=(1, 3))
    rel["luzes"] = {"camada": camada, "datas": [data.isoformat()], "nivel": nivel, "modos_png": modos,
                    "processo": "canal alfa (opacidade das luzes) em média de 5×5 pixels"}
    return np.clip(np.rint(media), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Fontes (pipeline/fontes/gibs.json)
# ---------------------------------------------------------------------------

ROTULOS_PREENCHIMENTO = {
    "lacunas_antes_do_preenchimento": "sem dado depois das fontes",
    "noturno_no_lugar_do_diurno": "produto noturno no lugar do diurno",
    "mur_l4_no_lugar_do_modis": "MUR L4 no lugar do MODIS",
    "congelamento_sob_gelo": "ponto de congelamento sob o gelo",
    "vizinho_ate_2_celulas": "vizinho até 2 células",
    "vizinho_ate_3_celulas": "vizinho até 3 células",
    "mes_mais_proximo": "mês mais próximo",
    "valor_fixo": "gelo permanente = 0",
    "vizinho_sem_limite": "vizinho mais próximo sem limite",
    "vizinho_sem_limite_oceano": "vizinho mais próximo no oceano",
    "sem_agua_no_mur": "sem água do MUR",
    "plataforma_de_gelo_100": "plataforma de gelo = 100 %",
    "lago_interior_zero": "lago interior = 0 %",
}


def num(x: float, casas: int = 2) -> str:
    """Número com vírgula decimal (pt-BR)."""
    return f"{x:.{casas}f}".rstrip("0").rstrip(".").replace(".", ",") if casas else f"{x:.0f}"


def texto_preenchimento(d: dict) -> str:
    return "; ".join(f"{ROTULOS_PREENCHIMENTO.get(k, k)} {num(v)} %" for k, v in d.items()) or "nenhuma"


LICENCA_NASA = ("Dados da NASA (EOSDIS): uso livre e aberto, sem restrição; "
                "pede-se atribuição à NASA e citação do produto")


def meses_incompletos_sst(faltas: dict) -> str:
    nomes = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    partes = [f"{nomes[int(m) - 1]} sem {', '.join(str(a) for a in anos)}" for m, anos in sorted(faltas.items()) if anos]
    if not partes:
        return "todos os meses com os 5 anos"
    return "lacunas da série Terra: " + "; ".join(partes) + "; esses meses usam 4 anos"


def escrever_fontes(rel: dict) -> None:
    fontes = {
        "nasa_gibs": {
            "nome": "NASA Global Imagery Browse Services (GIBS), WMTS EPSG:4326 'best'",
            "org": "NASA ESDIS",
            "url": "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best/1.0.0/WMTSCapabilities.xml",
            "licenca": LICENCA_NASA,
            "citacao": "We acknowledge the use of imagery provided by services from NASA's Global Imagery "
                       "Browse Services (GIBS), part of NASA's Earth Science Data and Information System (ESDIS). "
                       "Paletas: https://gibs.earthdata.nasa.gov/colormaps/v1.3/",
            "acesso": ACESSO,
        },
        "modis_mcd12q1": {
            "nome": "MODIS/Terra+Aqua Land Cover Type Yearly L3 Global 500m SIN Grid V061 (MCD12Q1), esquema IGBP",
            "org": "NASA LP DAAC (USGS EROS)",
            "url": "https://doi.org/10.5067/MODIS/MCD12Q1.061",
            "licenca": LICENCA_NASA,
            "citacao": "Friedl, M., Sulla-Menashe, D. (2022). MODIS/Terra+Aqua Land Cover Type Yearly L3 Global "
                       "500m SIN Grid V061. NASA EOSDIS Land Processes DAAC. doi:10.5067/MODIS/MCD12Q1.061",
            "acesso": ACESSO,
        },
        "modis_mod13a3": {
            "nome": "MODIS/Terra Vegetation Indices Monthly L3 Global 1km SIN Grid V061 (MOD13A3), NDVI",
            "org": "NASA LP DAAC (USGS EROS)",
            "url": "https://doi.org/10.5067/MODIS/MOD13A3.061",
            "licenca": LICENCA_NASA,
            "citacao": "Didan, K. (2021). MODIS/Terra Vegetation Indices Monthly L3 Global 1km SIN Grid V061. "
                       "NASA EOSDIS Land Processes DAAC. doi:10.5067/MODIS/MOD13A3.061",
            "acesso": ACESSO,
        },
        "modis_mod10cm": {
            "nome": "MODIS/Terra Snow Cover Monthly L3 Global 0.05Deg CMG, Version 61 (MOD10CM)",
            "org": "NASA NSIDC DAAC",
            "url": "https://doi.org/10.5067/MODIS/MOD10CM.061",
            "licenca": LICENCA_NASA,
            "citacao": "Hall, D. K., Riggs, G. A. (2021). MODIS/Terra Snow Cover Monthly L3 Global 0.05Deg CMG, "
                       "Version 61. NASA National Snow and Ice Data Center DAAC. doi:10.5067/MODIS/MOD10CM.061",
            "acesso": ACESSO,
        },
        "modis_terra_sst_9km": {
            "nome": "MODIS Terra Level 3 SST Thermal IR Monthly 9km, Daytime e Nighttime, V2019.0",
            "org": "NASA OBPG / PO.DAAC",
            "url": "https://doi.org/10.5067/MODST-MO9D9",
            "licenca": LICENCA_NASA,
            "citacao": "NASA Ocean Biology Processing Group (2020). MODIS Terra Level 3 SST Thermal IR Monthly "
                       "9km Daytime V2019.0. PO.DAAC. doi:10.5067/MODST-MO9D9; Nighttime: doi:10.5067/MODST-MO9N9",
            "acesso": ACESSO,
        },
        "ghrsst_mur": {
            "nome": "GHRSST Level 4 MUR Global Foundation Sea Surface Temperature Analysis v4.1 (sea_ice_fraction)",
            "org": "NASA JPL / PO.DAAC (gelo marinho de origem EUMETSAT OSI SAF)",
            "url": "https://doi.org/10.5067/GHGMR-4FJ04",
            "licenca": LICENCA_NASA,
            "citacao": "JPL MUR MEaSUREs Project (2015). GHRSST Level 4 MUR Global Foundation Sea Surface "
                       "Temperature Analysis (v4.1). PO.DAAC. doi:10.5067/GHGMR-4FJ04",
            "acesso": ACESSO,
        },
        "modis_mod06": {
            "nome": "MODIS/Terra Clouds 5-Min L2 Swath 1km and 5km (MOD06_L2) C6.1, fração de nuvens",
            "org": "NASA LAADS DAAC (MODIS Atmosphere Team)",
            "url": "https://doi.org/10.5067/MODIS/MOD06_L2.061",
            "licenca": LICENCA_NASA,
            "citacao": "Platnick, S., et al. (2017). MODIS Atmosphere L2 Cloud Product (06_L2). NASA MODIS "
                       "Adaptive Processing System, Goddard Space Flight Center. doi:10.5067/MODIS/MOD06_L2.061",
            "acesso": ACESSO,
        },
        "nasa_black_marble": {
            "nome": "Black Marble 2016, luzes noturnas (VIIRS Day/Night Band, Suomi NPP), camada só de luzes",
            "org": "NASA Earth Observatory / NASA GSFC",
            "url": "https://earthobservatory.nasa.gov/features/NightLights",
            "licenca": LICENCA_NASA,
            "citacao": "Román, M. O., et al. (2018). NASA's Black Marble nighttime lights product suite. "
                       "Remote Sensing of Environment 210, 113–143. doi:10.1016/j.rse.2018.03.017. "
                       "Imagem: NASA Earth Observatory, Black Marble 2016",
            "acesso": ACESSO,
        },
    }

    def r(chave, campo, padrao=None):
        return rel.get(chave, {}).get(campo, padrao)

    arquivos = {
        ARQ["cobertura"]: {
            "fontes": ["modis_mcd12q1", "nasa_gibs"],
            "datas": [f"{ANO_COBERTURA}"],
            "processo": (
                f"GIBS {CAMADA['cobertura']}, ano {ANO_COBERTURA} (o mais recente), ladrilhos WMTS do nível "
                f"{NIVEL['cobertura']} (0,0088°) decodificados pelo índice da paleta e pelo colormap oficial "
                "MODIS_IGBP_Land_Cover_Type (v1.3); classe majoritária das amostras (~32) de cada célula de 0,05° "
                "(como no MCD12C1). O GIBS junta as classes 0 e 17 (água) numa cor só: saída 0 = água. "
                "Não classificado (255 no produto) não vota; células sem classe recebem a do vizinho mais "
                f"próximo ({num(r('cobertura', 'pct_celulas_preenchidas_vizinho', 0))} % das células)."),
        },
        ARQ["ndvi"]: {
            "fontes": ["modis_mod13a3", "modis_mcd12q1", "nasa_gibs"],
            "datas": r("ndvi", "datas", []),
            "processo": (
                f"GIBS {CAMADA['ndvi']}, 12 meses de {ANO} (composições mensais do dia 1), nível {NIVEL['ndvi']} "
                "(0,035°); paleta MODIS_L3_NDVI invertida para o centro de cada intervalo, negativos → 0; média das "
                "amostras de terra (máscara IGBP de 0,05°) em cada célula de 0,2°. Água (≥ 50 % de água IGBP) = 255. "
                "Lacunas de terra (noite polar, nuvens): vizinho mais próximo até 2 células, depois o mês mais "
                "próximo com dado no mesmo pixel, depois gelo permanente (IGBP 15) sem dado = 0, depois vizinho "
                f"mais próximo. Células de terra × meses (a Antártida não tem NDVI): "
                f"{texto_preenchimento(r('ndvi', 'preenchimento_pct_celulas_terra', {}))}."),
        },
        ARQ["neve"]: {
            "fontes": ["modis_mod10cm", "modis_mcd12q1", "nasa_gibs"],
            "datas": r("neve", "datas", []),
            "processo": (
                f"GIBS {CAMADA['neve']}, 12 meses de {ANO}, nível {NIVEL['neve']} (0,07°); paleta "
                "MODIS_NDSI_Snow_Cover invertida (0–100 %; classes de noite, nuvem, água e sem dado = sem dado); "
                "média das amostras válidas em cada célula de 0,25°. Oceano e lagos (≥ 50 % de água IGBP) = 255. "
                "Lacunas de terra: vizinho mais próximo até 2 células, depois o mês mais próximo com dado no mesmo "
                f"pixel, depois vizinho mais próximo. Células de terra × meses: "
                f"{texto_preenchimento(r('neve', 'preenchimento_pct_celulas_terra', {}))}."),
        },
        ARQ["sst"]: {
            "fontes": ["modis_terra_sst_9km", "ghrsst_mur", "modis_mcd12q1", "nasa_gibs"],
            "datas": sorted(set(r("sst", "datas", []) + r("sst", "datas_noturnas", []) + r("sst", "datas_mur", []))),
            "processo": (
                f"GIBS {CAMADA['sst_dia']} (diurno, 9 km), média mensal de {ANOS_SST[0]}–{ANOS_SST[-1]} "
                f"(peso igual por ano; {meses_incompletos_sst(r('sst', 'meses_sem_algum_ano', {}))}), nível "
                f"{NIVEL['sst']} (0,07°); paleta MODIS_Sea_Surface_Temperature invertida para o centro de cada faixa "
                f"de 0,15 °C (faixas abertas: [−∞,0) → {num((SST_MIN_FISICO + 0) / 2)} °C, [32,+∞) → "
                f"{num((32 + SST_MAX_FISICO) / 2)} °C); média por célula de 0,25°. Onde nenhum ano tem dado diurno, "
                f"usa {CAMADA['sst_noite']} (mesmos anos); sob o gelo marinho (sem SST do MODIS), a análise L4 "
                f"{CAMADA['mur_sst']} do dia {DIA_GELO} do mês nos mesmos anos (mesma paleta); onde ainda falta e o "
                f"gelo marinho do mês ({ANO}, MUR) é ≥ {num(GELO_LIMIAR)} %, ponto de congelamento {num(SST_CONGELAMENTO)} °C "
                f"(convenção do OISST); o resto por vizinho mais próximo. Terra (≥ 50 % de terra "
                f"IGBP) = 255. sst_C = b/6 − 2. Células de água × meses: "
                f"{texto_preenchimento(r('sst', 'preenchimento_pct_celulas_agua', {}))}."),
        },
        ARQ["gelo"]: {
            "fontes": ["ghrsst_mur", "modis_mcd12q1", "nasa_gibs"],
            "datas": r("gelo", "datas", []),
            "processo": (
                f"GIBS {CAMADA['gelo']}, dia {DIA_GELO} de cada mês de {ANO}, nível {NIVEL['gelo']} (0,07°); paleta "
                "GHRSST_Sea_Ice_Concentration invertida (centro de cada faixa de 1 %). O MUR só grava gelo onde há "
                f"gelo: água do MUR (onde {CAMADA['mur_sst']} tem valor em {', '.join(r('gelo', 'datas_mascara', []))}, "
                "mínimos de gelo no sul e no norte, ou onde há gelo) sem gelo = 0 %. "
                "Média por célula de 0,25°. Água do jogo sem água do MUR no mês: vizinho mais próximo até 3 células; "
                "ligada ao oceano e sem água do MUR em nenhum mês (plataformas de gelo da Antártida, que o IGBP "
                "marca como água e o MUR como terra) = 100 %; outras falhas no oceano por vizinho mais próximo; "
                "lagos interiores = 0 % (o MUR não tem gelo de lago). Terra (≥ 50 % de terra IGBP) = 255. "
                f"Células de água × meses: {texto_preenchimento(r('gelo', 'preenchimento_pct_celulas_agua', {}))}."),
        },
        ARQ["nuvens"]: {
            "fontes": ["modis_mod06", "nasa_gibs"],
            "datas": [f"{ANO}-{m:02d}-{DIAS_NUVENS[0]:02d}/{ANO}-{m:02d}-{DIAS_NUVENS[-1]:02d}" for m in range(1, 13)],
            "processo": (
                f"GIBS {CAMADA['nuvens_dia']} (fração diária de nuvens do MOD06), dias {DIAS_NUVENS[0]}–"
                f"{DIAS_NUVENS[-1]} de cada mês de {ANO}, nível {NIVEL['nuvens']} (0,14°); paleta MODIS_Cloud_Fraction "
                "invertida (0–100 %); média de todas as observações válidas do mês em cada célula de 0,25° "
                "(fecha as faixas sem passagem do satélite). Não há camada mensal de fração de nuvens no GIBS. "
                "A camada diurna já cobre a noite polar (passagens descendentes do Terra); "
                f"{CAMADA['nuvens_noite']} só entraria se faltasse mais de {num(LIMIAR_NOTURNO_NUVENS * 100)} % das células "
                f"no mês (não ocorreu). Lacunas restantes (só nos polos) por vizinho mais próximo. Valor = fração × 2,5. "
                "Células × meses: "
                f"{texto_preenchimento(r('nuvens', 'preenchimento_pct_celulas', {}))}."),
        },
        ARQ["luzes"]: {
            "fontes": ["nasa_black_marble", "nasa_gibs"],
            "datas": [f"{ANO_LUZES}"],
            "processo": (
                f"GIBS {CAMADA['luzes']} ('Black Marble - Nighttime Lights only', {ANO_LUZES}), nível "
                f"{NIVEL['luzes']} (0,0176°); brilho = canal alfa (opacidade das luzes), média exata de 5×5 pixels "
                "por célula. O alfa acompanha a luminância do VIIRS_Black_Marble (correlação 0,99) sem o fundo "
                "de superfície que o Black Marble colorido traz (desertos e gelo apareceriam acesos)."),
        },
    }
    FONTES_JSON.parent.mkdir(parents=True, exist_ok=True)
    # Só registra os arquivos que existem (o relatório guarda os números das execuções anteriores).
    arquivos = {k: v for k, v in arquivos.items() if (cg.ASSETS / k).exists()}
    doc = {"fontes": fontes, "arquivos": arquivos}
    FONTES_JSON.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Verificação e prévias
# ---------------------------------------------------------------------------

def ler(produto: str) -> np.ndarray:
    return np.asarray(Image.open(cg.ASSETS / ARQ[produto]))


def valor_em(arr: np.ndarray, lat: float, lon: float, mes: int | None = None) -> int:
    if mes is not None:
        arr = cg.celula_atlas(arr, mes)
    y, x = cg.pixel(lat, lon, arr.shape[1], arr.shape[0])
    return int(arr[y, x])


def verificar() -> None:
    print("\n== Verificação ==")
    nomes_igbp = {0: "água", 2: "floresta perene de folhosas", 12: "agricultura", 13: "urbano (Manaus)",
                  15: "neve e gelo", 16: "árido"}
    if (cg.ASSETS / ARQ["cobertura"]).exists():
        cob = ler("cobertura")
        for nome, (lat, lon), esperado in [("Amazônia", (-3, -60), 2), ("Amazônia", (-5, -63), 2),
                                           ("Saara", (23, 10), 16),
                                           ("Iowa", (42, -93.5), 12), ("Groenlândia", (75, -40), 15)]:
            v = valor_em(cob, lat, lon)
            y, x = cg.pixel(lat, lon, cob.shape[1], cob.shape[0])
            janela = cob[y - 5:y + 6, x - 5:x + 6].ravel()  # 0,55° em volta
            maioria = int(np.bincount(janela).argmax())
            print(f"cobertura {nome:12s} ({lat}, {lon}): {v} ({nomes_igbp.get(v, '?')}), maioria em 0,55°: "
                  f"{maioria}; esperado {esperado} {'OK' if esperado in (v, maioria) else 'DIFERENTE'}")
    if (cg.ASSETS / ARQ["ndvi"]).exists():
        nd = ler("ndvi")
        for nome, (lat, lon) in [("Iowa", (42, -93.5)), ("Amazônia", (-3, -60)), ("Amazônia", (-5, -63))]:
            j, jl = valor_em(nd, lat, lon, 0), valor_em(nd, lat, lon, 6)
            print(f"ndvi {nome:9s} ({lat}, {lon}) jan {j / 250:.3f}  jul {jl / 250:.3f}")
    if (cg.ASSETS / ARQ["neve"]).exists():
        ne = ler("neve")
        print(f"neve Moscou (55.75, 37.62): jan {valor_em(ne, 55.75, 37.62, 0)} %  jul {valor_em(ne, 55.75, 37.62, 6)} %")
    if (cg.ASSETS / ARQ["sst"]).exists():
        ss = ler("sst")
        for nome, (lat, lon) in [("Pacífico eq. (0,-150)", (0, -150)), ("Pacífico eq. (0,180)", (0, 180)),
                                 ("Pacífico eq. (0,160)", (0, 160)),
                                 ("Atlântico N (50,-30)", (50, -30))]:
            j, jl = valor_em(ss, lat, lon, 0), valor_em(ss, lat, lon, 6)
            f = lambda b: "terra" if b == 255 else f"{b / 6 - 2:.1f} °C"  # noqa: E731
            print(f"sst {nome:22s} jan {f(j)}  jul {f(jl)}")
    if (cg.ASSETS / ARQ["gelo"]).exists():
        ge = ler("gelo")
        for nome, (lat, lon) in [("Ártico (85,0)", (85, 0)), ("Mar de Weddell (-70,-40)", (-70, -40))]:
            print(f"gelo {nome:26s} mar {valor_em(ge, lat, lon, 2)} %  set {valor_em(ge, lat, lon, 8)} %")
    if (cg.ASSETS / ARQ["nuvens"]).exists():
        nu = ler("nuvens")
        for nome, (lat, lon) in [("Amazônia (-3,-60)", (-3, -60)), ("Atlântico Sul (-45,-20)", (-45, -20)),
                                 ("Saara (23,10)", (23, 10))]:
            anual = np.mean([valor_em(nu, lat, lon, m) for m in range(12)]) / 2.5
            jan, jul = valor_em(nu, lat, lon, 0) / 2.5, valor_em(nu, lat, lon, 6) / 2.5
            print(f"nuvens {nome:24s} média anual {anual:.0f} %  (jan {jan:.0f} %, jul {jul:.0f} %)")
    if (cg.ASSETS / ARQ["luzes"]).exists():
        lu = ler("luzes")
        for nome, (lat, lon) in [("Tóquio", (35.68, 139.69)), ("Nova York", (40.71, -74.0)),
                                 ("São Paulo", (-23.55, -46.63)), ("Saara", (23, 10)), ("Antártida", (-80, 0))]:
            print(f"luzes {nome:10s} {valor_em(lu, lat, lon)}")


def gradiente(v: np.ndarray, paradas: list[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    xs = np.array([p[0] for p in paradas])
    cores = np.array([p[1] for p in paradas], dtype=np.float32)
    out = np.zeros(v.shape + (3,), dtype=np.float32)
    for c in range(3):
        out[..., c] = np.interp(v, xs, cores[:, c])
    return out.astype(np.uint8)


def previas(destino: Path) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    cinza_terra, azul_mar = (90, 90, 90), (20, 40, 80)

    def salvar(rgb, nome):
        Image.fromarray(rgb).save(destino / nome, optimize=True)
        log(f"prévia {destino / nome}")

    if (cg.ASSETS / ARQ["cobertura"]).exists():
        ent = cg.carregar_colormap("MODIS_IGBP_Land_Cover_Type")
        pal = np.zeros((256, 3), dtype=np.uint8)
        pal[255] = (255, 0, 255)
        for e in ent:
            c = classe_igbp(e)
            if c is not None:
                pal[c] = e.rgb
        pal[17] = pal[0]
        cob = ler("cobertura")
        salvar(pal[cob], "cobertura.png")
    if (cg.ASSETS / ARQ["ndvi"]).exists():
        nd = ler("ndvi")
        for m, nome in [(0, "ndvi_jan.png"), (6, "ndvi_jul.png")]:
            c = cg.celula_atlas(nd, m)
            rgb = gradiente(c / 250.0, [(0, (200, 180, 150)), (0.2, (210, 200, 120)), (0.4, (150, 190, 80)),
                                        (0.6, (60, 150, 40)), (0.8, (20, 100, 20)), (1, (0, 60, 0))])
            rgb[c == 255] = azul_mar
            salvar(rgb, nome)
    if (cg.ASSETS / ARQ["sst"]).exists():
        ss = cg.celula_atlas(ler("sst"), 0)
        t = ss / 6.0 - 2
        rgb = gradiente(t, [(-2, (60, 0, 120)), (5, (0, 60, 200)), (12, (0, 180, 220)), (18, (80, 220, 80)),
                            (24, (250, 220, 0)), (28, (250, 120, 0)), (32, (180, 0, 0))])
        rgb[ss == 255] = cinza_terra
        salvar(rgb, "sst_jan.png")
    if (cg.ASSETS / ARQ["nuvens"]).exists():
        nu = cg.celula_atlas(ler("nuvens"), 0)
        rgb = gradiente(nu / 250.0, [(0, (10, 30, 70)), (1, (255, 255, 255))])
        salvar(rgb, "nuvens_jan.png")
    if (cg.ASSETS / ARQ["gelo"]).exists():
        ge = ler("gelo")
        for m, nome in [(2, "gelo_mar.png"), (8, "gelo_set.png")]:
            c = cg.celula_atlas(ge, m)
            rgb = gradiente(c.astype(np.float32), [(0, azul_mar), (15, (60, 90, 160)), (100, (255, 255, 255))])
            rgb[c == 255] = cinza_terra
            salvar(rgb, nome)
    if (cg.ASSETS / ARQ["neve"]).exists():
        ne = ler("neve")
        for m, nome in [(0, "neve_jan.png"), (6, "neve_jul.png")]:
            c = cg.celula_atlas(ne, m)
            rgb = gradiente(c.astype(np.float32), [(0, (120, 100, 70)), (100, (255, 255, 255))])
            rgb[c == 255] = azul_mar
            salvar(rgb, nome)
    if (cg.ASSETS / ARQ["luzes"]).exists():
        lu = ler("luzes")
        salvar(np.stack([lu, (lu * 0.9).astype(np.uint8), (lu * 0.6).astype(np.uint8)], -1), "luzes.png")


# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("produtos", nargs="*", help=f"produtos a gerar: {', '.join(PRODUTOS)} (padrão: todos)")
    ap.add_argument("--verificar", action="store_true",
                    help="não gera nada: só confere (e, com --previas, desenha) os arquivos existentes")
    ap.add_argument("--previas", type=Path, help="também grava imagens coloridas de conferência nesta pasta")
    args = ap.parse_args()

    if args.verificar:
        if args.previas:
            previas(args.previas)
        verificar()
        return

    produtos = args.produtos or PRODUTOS
    desconhecidos = [p for p in produtos if p not in PRODUTOS]
    if desconhecidos:
        ap.error(f"produto desconhecido: {', '.join(desconhecidos)}")
    rel = json.loads(RELATORIO.read_text(encoding="utf-8")) if RELATORIO.exists() else {}
    rel_novo: dict = {}
    t0 = time.time()
    cob = gerar_cobertura(rel_novo)
    if "cobertura" not in rel_novo and "cobertura" in rel:
        rel_novo["cobertura"] = rel["cobertura"]  # veio do cache intermediário
    masc = mascaras(cob)
    if "cobertura" in produtos:
        cg.salvar_png_l(cob, cg.ASSETS / ARQ["cobertura"])
    geradores = {
        "ndvi": lambda: gerar_ndvi(masc, rel_novo),
        "neve": lambda: gerar_neve(masc, rel_novo),
        "sst": lambda: gerar_sst(masc, rel_novo),
        "gelo": lambda: gerar_gelo(masc, rel_novo),
        "nuvens": lambda: gerar_nuvens(rel_novo),
        "luzes": lambda: gerar_luzes(rel_novo),
    }
    for p in produtos:
        if p == "cobertura":
            continue
        arr = geradores[p]()
        cg.salvar_png_l(arr, cg.ASSETS / ARQ[p])
        log(f"{p}: gravado {ARQ[p]} {arr.shape[1]}×{arr.shape[0]}")
    rel_final = {**rel, **{k: v for k, v in rel_novo.items() if k in produtos or k not in rel}}
    RELATORIO.parent.mkdir(parents=True, exist_ok=True)
    RELATORIO.write_text(json.dumps(rel_final, ensure_ascii=False, indent=2), encoding="utf-8")
    escrever_fontes(rel_final)
    log(f"downloads: {cg.BAIXADOR.baixados} novos, {cg.BAIXADOR.do_cache} do cache, "
        f"{cg.BAIXADOR.ausentes} ausentes (404); {time.time() - t0:.0f} s")
    if args.previas:
        previas(args.previas)
    verificar()


if __name__ == "__main__":
    main()

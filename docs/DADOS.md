# Formatos dos dados do jogo (contrato entre `pipeline/` e o motor)

Tudo fica em `public/assets/`. O motor só lê estes arquivos; o pipeline só escreve estes arquivos.

## Regras gerais

- **Grade:** equiretangular (plate carrée). Coluna 0 = longitude −180°, linha 0 = latitude +90°.
  Cada pixel representa a célula centrada em `lon = -180 + (x + 0.5) * 360 / W`, `lat = 90 - (y + 0.5) * 180 / H`.
- **PNG sem perdas, sem canal alfa** e sem chunks de gama/ICC (`gAMA`, `iCCP`, `sRGB`), para que o navegador devolva os bytes exatos.
  Imagens de 1 canal são PNG em tons de cinza (modo `L`, 8 bits).
- **Valor 255 = sem dado** em todas as imagens de 1 canal, salvo onde indicado.
- **Atlas mensal:** 12 meses lado a lado em uma imagem, 4 colunas × 3 linhas.
  O mês `m` (0 = janeiro) fica na coluna `m % 4` e na linha `floor(m / 4)`. Cada célula tem `W × H` da camada.
- **Lacunas preenchidas.** Onde a fonte tem buracos (nuvens, faixas sem passagem de satélite), o pipeline preenche com vizinho mais próximo e/ou média temporal.
  Só fica 255 onde a variável não existe (ex.: temperatura do mar sobre a terra).
- Cada arquivo gerado é registrado em `public/assets/fontes.json` (formato no fim).

## Rasters

| Arquivo | Tamanho | Codificação | Fonte |
| --- | --- | --- | --- |
| `relevo/altitude.png` | 4096×2048, RGB | `h_m = (R*256 + G) * 0.5 - 12000`. `B` = máscara de água: `0` oceano/mar, `128` lago, `255` terra | NOAA ETOPO 2022 (60″, média por área); máscara do Natural Earth 10m (land, lakes) |
| `vegetacao/cobertura.png` | 7200×3600, L | Classe IGBP 0–17 (0 = água, 255 = sem dado) | MODIS MCD12C1 (GIBS `MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual`) |
| `vegetacao/ndvi_mensal.png` | atlas, célula 1800×900, L | `ndvi = b / 250` (0..1; negativos → 0), 255 = água | MODIS Terra NDVI mensal (GIBS `MODIS_Terra_L3_NDVI_Monthly`) |
| `vegetacao/neve_mensal.png` | atlas, célula 1440×720, L | % de cobertura de neve 0–100, 255 = sem dado/oceano | MODIS Terra (GIBS `MODIS_Terra_L3_Snow_Cover_Monthly_Average_Pct`) |
| `clima/temperatura_mensal.png` | atlas, célula 1440×720, L | `t_C = b / 2 - 60`, 255 = oceano | Climatologia 2014–2023 do NASA GLDAS 2.1 (GIBS), MERRA-2 onde o GLDAS não cobre (Antártida) |
| `clima/chuva_mensal.png` | atlas, célula 1440×720, L | `p_mm = (b / 5)^2`, 255 = oceano | GLDAS 2.1; nos meses muito secos, refinado com a chuva corrigida do MERRA-2 |
| `clima/koppen.png` | 1440×720, L | Classe Köppen-Geiger 1–30 (tabela abaixo), 0 = oceano | Calculado da climatologia acima (regras de Beck et al., 2018) |
| `oceano/temperatura_mensal.png` | atlas, célula 1440×720, L | `sst_C = b / 6 - 2`, 255 = terra | MODIS Terra SST 9 km mensal (GIBS `MODIS_Terra_L3_SST_Thermal_9km_Day_Monthly`) |
| `oceano/gelo_mensal.png` | atlas, célula 1440×720, L | Concentração de gelo marinho 0–100 %, 255 = terra | GIBS `GHRSST_L4_MUR_Sea_Ice_Concentration` (dia 15 de cada mês) |
| `atmosfera/nuvens_mensal.png` | atlas, célula 1440×720, L | Fração de nuvens 0–250 (= 0–100 %) | MODIS Terra cloud fraction (GIBS), média de vários dias por mês |
| `noite/luzes.png` | 4096×2048, L | Brilho noturno 0–255 | NASA Black Marble 2016, só as luzes (GIBS `VIIRS_Night_Lights`, canal alfa) |
| `territorio/provincias.png` | 8192×4096, RGB | Índice da província `i = R*256 + G` (0 = sem província/água). `B` = 0 | Natural Earth 10m admin-1 rasterizado |

Classes IGBP: 0 água, 1 floresta perene de coníferas, 2 floresta perene de folhosas, 3 floresta decídua de coníferas,
4 floresta decídua de folhosas, 5 floresta mista, 6 arbustos densos, 7 arbustos abertos, 8 savana arborizada, 9 savana,
10 campos, 11 áreas úmidas permanentes, 12 agricultura, 13 urbano, 14 mosaico agricultura/vegetação, 15 neve e gelo, 16 árido/sem vegetação, 17 água.

Classes Köppen (Beck et al. 2018): 1 Af, 2 Am, 3 Aw, 4 BWh, 5 BWk, 6 BSh, 7 BSk, 8 Csa, 9 Csb, 10 Csc, 11 Cwa, 12 Cwb, 13 Cwc,
14 Cfa, 15 Cfb, 16 Cfc, 17 Dsa, 18 Dsb, 19 Dsc, 20 Dsd, 21 Dwa, 22 Dwb, 23 Dwc, 24 Dwd, 25 Dfa, 26 Dfb, 27 Dfc, 28 Dfd, 29 ET, 30 EF.

## Vetores e território (`vetores/`, `territorio/`)

Coordenadas `[lon, lat]` com 4 casas decimais (~11 m). JSON compacto (sem espaços).

- `vetores/litoral.json`: `{"linhas": [[[lon,lat],...], ...]}` (Natural Earth 10m coastline).
- `vetores/rios.json`: `{"linhas": [{"n": nome, "r": scalerank, "c": [[lon,lat],...]}, ...]}` (rivers_lake_centerlines 10m).
- `vetores/lagos.json`: `{"poligonos": [{"n": nome, "r": scalerank, "c": [anel externo, buracos...]}]}`.
- `vetores/cidades.json`: `{"cidades": [{"n": nome, "pais": adm0_a3, "pop": pop_max, "cap": 0|1|2, "lon", "lat", "r": scalerank}]}`.
  `cap`: 1 = capital nacional, 2 = capital de província/estado. Populated places 10m.
- `vetores/regioes.json`: `{"rotulos": [{"n": nome, "tipo": featurecla, "lon", "lat", "r": scalerank}]}`.
  Cordilheiras, desertos, planaltos (geography_regions_points/polys) e mares e oceanos (geography_marine_polys) viram pontos de rótulo.
- `territorio/provincias.json`: lista indexada (índice = id no raster; o índice 0 é `null`):
  `{"id": adm1_code, "n": nome, "pais": adm0_a3, "tipo": type_en, "iso": iso_3166_2, "area_km2", "rotulo": [lon,lat], "bbox": [w,s,e,n]}`.
  Partes de países sem admin-1 viram uma província com o nome do país.
- `territorio/paises.json`: `{adm0_a3: {"n": nome em português, "n_en", "iso2", "iso3", "soberano", "tipo", "cor": mapcolor9, "rotulo": [lon,lat], "bbox", "area_km2", "provincias": [índices]}}`.
- `territorio/fronteiras.json`: fronteiras terrestres entre países (`{"linhas": [...]}`, arcos compartilhados) e
  `"disputadas"` (Natural Earth breakaway/disputed areas: `[{"n", "c": polígono}]`).

## Dados dos países (`dados/`)

- `dados/paises_dados.json`: `{adm0_a3: {"campos": {codigo: {"v": valor, "ano": "2023", "f": id_fonte}}, "texto": {codigo: {"v": "texto", "f": id_fonte}}}}`.
  - Números do Banco Mundial (WDI), em unidades originais: `SP.POP.TOTL`, `NY.GDP.MKTP.CD`, `NY.GDP.PCAP.CD`, `NY.GDP.MKTP.KD.ZG`,
    `FP.CPI.TOTL.ZG`, `SL.UEM.TOTL.ZS`, `MS.MIL.XPND.GD.ZS`, `MS.MIL.XPND.CD`, `MS.MIL.TOTL.P1`, `SP.DYN.LE00.IN`, `SP.DYN.TFRT.IN`,
    `SP.URB.TOTL.IN.ZS`, `EN.POP.DNST`, `AG.SRF.TOTL.K2`, `AG.LND.FRST.ZS`, `AG.LND.ARBL.ZS`, `EG.ELC.ACCS.ZS`, `EG.ELC.RNEW.ZS`,
    `IT.NET.USER.ZS`, `NE.EXP.GNFS.ZS`, `NE.IMP.GNFS.ZS`, `SI.POV.GINI`, `EN.GHG.CO2.PC.CE.AR5` (CO2 per capita; use o código vigente).
    Valor mais recente disponível (`mrnev=1`) com o ano.
  - IDH (`HDI`) do PNUD (Human Development Report, série histórica).
  - Texto: capital, região e nível de renda (Banco Mundial); tipo de governo, idiomas, chefe de Estado e independência (CIA World Factbook).
- `dados/indicadores.json`: `{codigo: {"nome": em português, "unidade": "US$", "fonte": id}}`.

## `fontes.json`

```json
{
  "fontes": {
    "etopo2022": {"nome": "ETOPO 2022 Global Relief Model", "org": "NOAA NCEI", "url": "...", "licenca": "Domínio público (US Gov)",
                  "citacao": "NOAA NCEI (2022). ETOPO 2022 15 Arc-Second Global Relief Model. doi:10.25921/fd45-gt74", "acesso": "2026-11-28"}
  },
  "arquivos": {"relevo/altitude.png": {"fontes": ["etopo2022", "naturalearth"], "processo": "média por área de 60″ para 4096×2048; ..."}}
}
```

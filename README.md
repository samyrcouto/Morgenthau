# Morgenthau

Jogo de estratégia geopolítica. **Fase 1: simulação da Terra em escala 1:1.**

## 🌍 Ver o projeto (sem instalar nada)

**[Abrir o preview →](https://claude.ai/artifact/DQqhBDG4rgSuHtPcueeVNt)**

O preview é atualizado neste mesmo link a cada mudança no projeto.
O link é privado: para outra pessoa abrir, use o botão "Compartilhar" da página.
Ele roda sem acesso à internet, então usa o mapa Natural Earth II no lugar das fotos de satélite e não tem luzes noturnas nem dados do Banco Mundial.

Versão completa, com fotos de satélite e dados: <https://samyrcouto.github.io/Morgenthau/>.
Fica no ar depois de ativar **Settings → Pages → Source: GitHub Actions** neste repositório.

O globo usa o elipsoide **WGS84** em tamanho real (raio equatorial 6 378 137 m, achatamento 1/298,257223563).
Sol e Lua ficam nas posições reais das efemérides, e a Terra gira pelos modelos IAU 2006.
As fronteiras são vetoriais e têm duas resoluções.

## Rodar

```bash
npm install
npm run dev        # http://localhost:5173
npm test           # testes de exatidão das fronteiras e geodésia
npm run build      # gera dist/ (site estático)
npm run build:preview  # gera dist-preview/: versão autocontida, que roda sem acesso à internet
```

Opcional: copie `.env.example` para `.env` e preencha `VITE_CESIUM_ION_TOKEN`. O token é gratuito em <https://ion.cesium.com/tokens>.
Ele ativa o **relevo 3D mundial** e a imagem Bing.

## O que já existe (Fase 1)

| Área | Implementação |
| --- | --- |
| Motor do globo | [CesiumJS](https://cesium.com/platform/cesiumjs/) 1.147: WGS84 1:1, precisão dupla, ladrilhos sob demanda |
| Imagens | Esri World Imagery (até ~0,5 m/pixel), NASA Black Marble (a Terra inteira à noite), Bing (com token) |
| Dia e noite | Iluminação pela posição real do Sol, atmosfera dinâmica e luzes das cidades (NASA Black Marble) |
| Sol e Lua | Efemérides Simon 1994. O painel mostra o ponto subsolar, a fase e a distância da Lua |
| Tempo | Relógio e linha do tempo: tempo real, acelerado ou ao contrário |
| Fronteiras (zoom distante) | Natural Earth 1:10m, 258 países e territórios, nomes em português |
| Fronteiras (zoom próximo) | geoBoundaries **CGAZ** (±15 m), carregado por ladrilho de 10°. Áreas disputadas aparecem tracejadas |
| País no ponto | Raio para leste na topologia de alta resolução, exato na resolução dos dados |
| Medição | Distância geodésica no elipsoide e azimute inicial |
| Referencial | Terra fixa (padrão) ou inercial (ICRF, câmera parada em relação às estrelas) |
| Dados | Indicadores do Banco Mundial: população, PIB, gasto militar, efetivo militar etc. |

### Exatidão das fronteiras

A suíte `tests/` testa cidades vizinhas separadas por fronteiras de poucos quilômetros: Foz do Iguaçu, Ciudad del Este e Puerto Iguazú; Vaticano e Roma; Basileia e Saint-Louis; Mônaco.

| Dados | Acertos |
| --- | --- |
| Natural Earth 1:110m (versão anterior) | 12/20 |
| Natural Earth 1:10m | 18/20 |
| geoBoundaries CGAZ (alta resolução) | **20/20** |

## Estrutura

```
src/
  main.ts              interface e interação
  globe/viewer.ts      criação do globo (imagens, luz, Sol, Lua, referencial inercial, relevo)
  globe/overlay.ts     camada vetorial rasterizada por ladrilho (fronteiras, mapa político, grade)
  globe/astro.ts       ponto subsolar, fase e distância da Lua
  geo/countries.ts     países (Natural Earth): índice espacial, ponto-no-polígono, área geodésica
  geo/hd.ts            fronteiras de alta resolução (CGAZ) por ladrilho
  geo/link.ts          liga os grupos CGAZ aos países do Natural Earth
  data/worldbank.ts    API do Banco Mundial (cache, tempo-limite, novas tentativas)
scripts/
  build-countries.mjs  gera public/data/countries.topo.json
  build-hd.mjs         gera public/data/hd/ (baixa ~400 MB do CGAZ na primeira vez)
```

## Dados e licenças

- **Natural Earth**: domínio público.
- **geoBoundaries CGAZ**: CC BY 4.0, Runfola et al. (2020), *geoBoundaries: A global database of political administrative boundaries*, PLoS ONE.
  As áreas disputadas seguem a referência do Departamento de Estado dos EUA usada pelo CGAZ.
- **Esri World Imagery**: o uso sem chave é para desenvolvimento e uso não comercial.
  Para publicar o jogo comercialmente, use uma conta ArcGIS ou outra fonte de imagens.
- **NASA GIBS** (Black Marble): domínio público.
- **Banco Mundial**: CC BY 4.0.

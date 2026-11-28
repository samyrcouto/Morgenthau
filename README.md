# Morgenthau

Jogo de grande estratégia geopolítica num planeta Terra feito de **dados reais**.

## 🌍 Ver o jogo (sem instalar nada)

**[Abrir o preview →](https://claude.ai/artifact/DQqhBDG4rgSuHtPcueeVNt)**

O preview é atualizado neste mesmo link a cada mudança no projeto.
O link é privado: para outra pessoa abrir, use o botão "Compartilhar" da página.

Também pode ser publicado no GitHub Pages: <https://samyrcouto.github.io/Morgenthau/>.
Para isso, ative **Settings → Pages → Source: GitHub Actions** neste repositório.

## O que é

- **Fase atual: M1 · O Mundo.** O escopo completo está em [`docs/ESCOPO.md`](docs/ESCOPO.md).
- **O planeta é desenhado por um motor próprio** (TypeScript, Three.js e shaders GLSL nossos).
  Não é Google Earth nem Cesium, e não usa fotos de satélite.
  Atmosfera, clima, oceano, relevo, vegetação e território são calculados a partir de dados científicos e oficiais, e mudam com o calendário do jogo.

| Atributo | Como funciona | Dados reais |
| --- | --- | --- |
| Atmosfera | Espalhamento de luz Rayleigh e Mie calculado no shader: céu azul, pôr do sol, halo | — |
| Clima real | Temperatura e chuva de cada mês, e zonas de Köppen calculadas delas | NASA GLDAS (climatologia de 10 anos) |
| Nuvens | Cobertura de nuvens do mês; forma animada e levada pelos ventos reais (alísios, ventos de oeste) | NASA MODIS |
| Oceano | Cor pela profundidade, temperatura da superfície, gelo marinho, brilho do Sol e ondas | NOAA ETOPO 2022, MODIS SST, GHRSST |
| Relevo | Altitude e fundo do mar com exagero ajustável e sombreamento | NOAA ETOPO 2022 |
| Vegetação | Bioma, verdor mês a mês (as estações mudam a cor) e neve do mês | MODIS IGBP, NDVI e neve |
| Textura | Cor do terreno calculada dos dados (bioma, verdor, rocha, neve, areia) e detalhe procedural | — |
| Mapas | 8 modos: físico, político, relevo, clima, temperatura, chuva, vegetação, oceano | — |
| Território | 4.606 províncias reais, cada uma com um dono; as fronteiras são desenhadas a partir da posse | Natural Earth 1:10m |
| Dados dos países | Economia, sociedade, militar e governo, com fonte e ano em cada número; quando existe, a fonte oficial do próprio país aparece em destaque | Banco Mundial, PNUD (IDH), Wikidata com referências oficiais dos países |
| API | `GameAPI`: países, províncias, posse e ambiente em qualquer ponto, sempre com a fonte ([`docs/API.md`](docs/API.md)) | — |

## Como jogar

| Ação | Comando |
| --- | --- |
| Mover o mapa | Arrastar, ou `W A S D` / setas |
| Zoom | Roda do mouse ou `Q` / `E` |
| Aproximar de um ponto | Duplo clique |
| Selecionar país e província | Clique |
| Modos de mapa | `1` a `8` |
| Pausar | `Espaço` |
| Velocidade | `+` / `−` |
| Ajuda e lista de fontes | `H` |

## Desenvolvimento

```bash
npm install
npm run dev     # http://localhost:5173
npm test
npm run build
```

Para regenerar os dados a partir das fontes oficiais (Python 3, pacotes em `pipeline/requirements.txt`):

```bash
npm run dados
```

## Estrutura

```
docs/        escopo do jogo, formatos dos dados, API
pipeline/    Python: baixa as fontes oficiais e gera public/assets/ (com fontes.json)
public/assets/  dados do jogo (relevo, clima, vegetação, oceano, nuvens, território, países)
src/core/    geografia e calendário/Sol (puro, testado)
src/dados/   carregamento e texturas
src/render/  cena, câmera, rótulos, rios e shaders (superfície, atmosfera, nuvens)
src/jogo/    estado do território e modos de mapa
src/api/     GameAPI
src/ui/      interface do jogo
```

## Fontes e licenças

A lista completa, com citação, link, licença e data de acesso, fica em `public/assets/fontes.json` e na tela de ajuda do jogo (`H`).
Resumo:
- **Natural Earth**: domínio público.
- **NOAA ETOPO 2022**: domínio público.
- **NASA** (MODIS, GLDAS, VIIRS Black Marble e GIBS): uso livre, com atribuição.
- **Banco Mundial**: CC BY 4.0.
- **PNUD**: CC BY 3.0 IGO.
- **Wikidata**: CC0. Cada valor guarda a referência original; quando ela é um órgão do próprio país (governo, instituto de estatística), o jogo mostra "oficial".

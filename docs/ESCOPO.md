# Morgenthau: escopo do jogo

> *"A política internacional, como toda política, é uma luta pelo poder."* (Hans J. Morgenthau)

## Visão

**Morgenthau** é um jogo de grande estratégia geopolítica.
O tabuleiro é a Terra de verdade: relevo, oceanos, clima, vegetação e fronteiras vêm de dados científicos e oficiais.
O mundo é desenhado por um motor próprio, com visual de jogo.
Não é um visualizador de mapas nem uma cópia do Google Earth ou do Cesium.
Os dados reais são a **referência** que torna o mundo crível. A apresentação, as regras e a interface são de jogo.

## Pilares

1. **Mundo vivo e verdadeiro.** Atmosfera, clima, oceano, relevo e vegetação vêm de dados reais e mudam com o calendário do jogo.
   As estações trocam a cor da vegetação, a neve avança e recua, o gelo marinho cresce no inverno.
2. **Território é a peça do jogo.** O mundo é dividido em províncias reais (Natural Earth admin-1).
   Cada província tem um dono, e as fronteiras desenhadas são consequência de quem possui o quê.
3. **Informação confiável.** Todo número mostrado tem fonte, ano e licença.
   Nada é inventado; quando um dado não existe, o jogo diz "sem dado".
4. **Clareza estratégica.** Modos de mapa e uma interface de jogo transformam muitos dados em decisões legíveis.

## Sistemas

| Sistema | O que faz | Fase |
| --- | --- | --- |
| Planeta (render) | Esfera com relevo deslocado e exagero ajustável; shaders próprios | M1 |
| Atmosfera | Espalhamento Rayleigh e Mie (céu azul, pôr do sol laranja, halo), névoa | M1 |
| Clima real | Climatologia mensal 2014–2023 da NASA (GLDAS e MERRA-2) e classes de Köppen calculadas dela | M1 |
| Nuvens | Cobertura de nuvens real por mês (MODIS) e ruído animado para a forma | M1 |
| Oceano | Cor pela profundidade real (ETOPO), temperatura da superfície por mês (MODIS), gelo marinho, brilho do Sol e ondas | M1 |
| Relevo | ETOPO 2022 (terra e fundo do mar), sombreamento e altitude | M1 |
| Vegetação | Cobertura do solo (MODIS IGBP), verdor mensal (NDVI) e neve mensal | M1 |
| Textura | Cor do terreno calculada a partir dos dados (bioma, verdor, altitude, inclinação, neve), sem fotos de satélite | M1 |
| Tempo | Calendário, velocidades 1 a 5, pausa, posição real do Sol, dia e noite, estações | M1 |
| Território | Mapa de IDs de províncias, tabela província → dono, fronteiras e destaque desenhados no shader | M1 (ver), M2 (mudar dono) |
| Modos de mapa | Físico, político, relevo, clima (Köppen), temperatura, chuva, vegetação, oceano | M1 |
| Dados de países | Banco Mundial e PNUD (séries harmonizadas), Wikidata com referências oficiais dos países e Natural Earth, com fonte em cada campo | M1 |
| API | `GameAPI`: acesso tipado a países, províncias, clima e relevo em qualquer ponto, e fontes | M1 |
| UI/UX | HUD de jogo: data e velocidade, barra de modos de mapa, painel do país com abas, dicas, atalhos | M1 |
| Economia e população | Simulação a partir dos dados reais de partida | M3 |
| Diplomacia e conflito | Relações, alianças, guerra, ocupação de províncias | M4 |
| IA e campanha | Nações controladas pelo computador, objetivos, eventos | M5 |

## Marcos

- **M1: O Mundo** (atual). O planeta inteiro com dados reais, tempo correndo, modos de mapa, dados de países com fontes e a API.
- **M2: Território jogável.** Escolher uma nação, selecionar províncias, transferir posse e redesenhar fronteiras em tempo real. Salvar e carregar.
- **M3: Nação.** Economia, população e recursos simulados a partir dos números reais.
- **M4: Poder.** Diplomacia, exércitos, guerra e ocupação.
- **M5: Campanha.** IA das nações, eventos históricos e cenários.

## Decisões técnicas

- **TypeScript, Three.js (WebGL2) e Vite.** O motor é nosso: o Three.js só cuida do básico (malhas, câmera, texturas), e terreno, oceano, atmosfera, nuvens e fronteiras são shaders próprios.
- **Roda no navegador e sem internet.** Tudo o que o jogo usa vem empacotado em `public/assets/`.
  O preview publicado bloqueia sites externos, e um jogo não deve depender de servidores de terceiros para abrir.
  A API pode, opcionalmente, atualizar dados ao vivo quando há internet.
- **Pipeline de dados reprodutível** (`pipeline/`, Python).
  Baixa as fontes oficiais, processa e grava os arquivos do jogo, com `fontes.json` registrando a origem de cada arquivo.
- **Grade única** para todos os rasters: equiretangular, longitude −180→180 da esquerda para a direita, latitude 90→−90 de cima para baixo (formato em `docs/DADOS.md`).

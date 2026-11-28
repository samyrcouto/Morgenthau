# Morgenthau: guia para agentes

Jogo de estratégia geopolítica. Fase atual: **simulação da Terra 1:1** (ver README.md).

## Convenções
- Toda a interface, os comentários e os commits são em **português do Brasil**.
- TypeScript estrito. O módulo `src/geo/*` é puro (sem Cesium e sem DOM) para rodar nos testes em Node.
- As versões das dependências são fixas (sem `^`). Atualize o Cesium de propósito e teste visualmente.
- Coordenadas: graus decimais `[lon, lat]` (ordem GeoJSON). Medidas em metros no elipsoide WGS84 do Cesium.
- Exatidão primeiro. Toda mudança em dados de fronteira precisa manter `npm test` verde, e um caso novo vira teste em `tests/`.

## Comandos
- `npm run dev`, `npm test`, `npm run typecheck`, `npm run build`.
- `npm run data:countries` e `npm run data:hd` regeneram `public/data/`. Esses arquivos são versionados.

## Arquitetura das fronteiras
- Zoom distante: Natural Earth 1:10m (`countries.topo.json`, carregado inteiro).
- Zoom próximo: geoBoundaries CGAZ em ladrilhos de 10° (`public/data/hd/c_COL_ROW.json`).
  Cada trecho de arco guarda o grupo à esquerda e à direita.
  "Em que país estou" é um raio para leste: o primeiro cruzamento decide, sem carregar polígonos inteiros.
- O desenho é uma `ImageryLayer` (`globe/overlay.ts`) rasterizada sob demanda.
  As linhas acompanham o relevo e não disputam profundidade com o globo.

## Preview (obrigatório a cada mudança)
- O README tem o link fixo do preview: <https://claude.ai/artifact/DQqhBDG4rgSuHtPcueeVNt>. Ele não muda.
- Depois de cada mudança visível no projeto, rode `npm run build:preview` e republique `dist-preview/index.html`
  nesse mesmo artifact (passando a URL acima), enviando os arquivos novos ou alterados de `dist-preview/`.
  Os arquivos que não forem reenviados continuam publicados.
- O preview bloqueia sites externos: tudo o que ele usa precisa estar dentro de `dist-preview/`.
  Recursos da internet (imagens de satélite, Banco Mundial) ficam desativados no modo `offline`.

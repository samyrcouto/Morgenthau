# Morgenthau: guia para agentes

Jogo de grande estratégia geopolítica num planeta Terra feito de dados reais.
Leia `docs/ESCOPO.md` (visão, pilares, marcos), `docs/DADOS.md` (formatos) e `docs/API.md`.

## Princípios
- **É um jogo, não um visualizador de mapas.** Não usar Cesium, Google Earth nem fotos de satélite como textura.
  O visual vem dos nossos shaders, alimentados por dados reais.
- **Dado real, com fonte.** Todo número mostrado vem de `public/assets/` e tem fonte, ano e licença em `fontes.json`.
  Nunca inventar valor; mostrar "sem dado".
- **Licença.** Só versionar dados que podem ser redistribuídos (domínio público, NASA, CC BY).
  Exemplo: o WorldClim proíbe redistribuição e por isso não é usado.
- **Roda sem internet.** O jogo só lê `public/assets/`. Acesso à internet é opcional (`GameAPI.aoVivo*`).

## Convenções
- Interface, comentários, commits e documentação em **português do Brasil**.
- TypeScript estrito; versões de dependências fixas (sem `^`).
- Planeta de raio 1, norte em +Y, `lonLatParaVetor` em `src/core/geo.ts`. Rasters na grade de `docs/DADOS.md`.
- `src/core/` é puro (sem Three.js nem DOM) e testado em `tests/`.

## Estrutura
- `pipeline/`: Python. Baixa as fontes oficiais e gera `public/assets/`. Rodar com `npm run dados`.
  Usa os pacotes de `pipeline/requirements.txt`; o cache fica em `.cache/`.
- `src/dados/`: carrega e decodifica os arquivos e cria as texturas da GPU.
- `src/render/`: cena, câmera, rótulos e rios. Os shaders ficam em `src/render/shaders/`: superfície, céu e nuvens.
- `src/jogo/`: estado do território (província → dono) e modos de mapa.
- `src/api/`: `GameAPI`.
- `src/ui/`: HUD, painel do país e estilos.

## Comandos
- `npm run dev`, `npm test`, `npm run typecheck`, `npm run build`.
- `npm run build:preview` gera `dist-preview/`, que é publicado como preview.

## Preview (obrigatório a cada mudança visível)
- Link fixo no README: <https://claude.ai/artifact/DQqhBDG4rgSuHtPcueeVNt>.
- Depois de cada mudança visível, rode `npm run build:preview` e republique `dist-preview/index.html` nesse mesmo artifact,
  passando a URL e enviando os arquivos novos ou alterados de `dist-preview/`.
  Arquivos que não forem reenviados continuam publicados. Limites: 16 MB por arquivo, 64 MB e 255 arquivos por envio, 511 arquivos no total.
- O preview bloqueia sites externos: tudo precisa estar dentro de `dist-preview/`, incluindo as fontes tipográficas.

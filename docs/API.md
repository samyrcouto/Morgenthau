# GameAPI

`src/api/api.ts`. É a porta de entrada para tudo o que o jogo sabe sobre o mundo.
As regras do jogo (fases M2 em diante) devem ler e alterar o mundo por aqui, e não direto nos arquivos.
No navegador ela fica disponível no console como `morgenthau.api`.

Todo valor que vem de uma fonte externa traz a fonte junto (`{ v, ano, fonte: { id, nome, org, url, licenca, citacao } }`).

## Países

| Método | Retorna |
| --- | --- |
| `paises()` | Lista `{ id, nome, iso3 }` (id = ADM0_A3 do Natural Earth) |
| `pais(id)` | Dados de território, `provinciasAtuais` (posse atual) e `dados` (indicadores e textos) |
| `indicador(pais, codigo)` | Número com ano e fonte. Códigos do Banco Mundial (`SP.POP.TOTL`, `NY.GDP.MKTP.CD`, `MS.MIL.XPND.GD.ZS`…) e `HDI` (PNUD) |
| `texto(pais, codigo)` | Texto com fonte: `capital`, `regiao`, `renda`, `governo`, `idiomas`, `chefe_estado`, `chefe_governo`, `moeda`, `fundacao`. Valores podem trazer `ref` (URL da referência), `oficial` (publicado pelo próprio país) e `org` (órgão citado) |
| `aoVivoBancoMundial(iso3, codigo)` | Valor mais recente direto da API do Banco Mundial (só com internet; não altera o pacote do jogo) |

## Território

| Método | Retorna |
| --- | --- |
| `provincia(indice)` | Província (admin-1 do Natural Earth) com o dono atual |
| `provinciaEm(lon, lat)` / `paisEm(lon, lat)` | Província ou país dono em um ponto |
| `transferir(provincia, pais)` | Muda o dono. As fronteiras e as cores do mapa político se redesenham na hora |

## Ambiente (dados reais em qualquer ponto)

`ambienteEm(lon, lat, ms?)` devolve, para a data do jogo (ou `ms`):

```ts
{
  superficie: "oceano" | "lago" | "terra", altitude_m,
  cobertura,                // classe de cobertura do solo (MODIS IGBP)
  koppen: { codigo, nome }, // zona climática
  temperatura_ar_C, chuva_mm_mes, ndvi, neve_pct,              // terra
  temperatura_mar_C, gelo_marinho_pct,                          // oceano
  nuvens_pct,
  fontes: [ids]
}
```

Os valores mensais são interpolados entre os meses vizinhos conforme o dia do ano.

## Fontes

`fonte(id)` e `fontes()` devolvem o registro completo de `public/assets/fontes.json` (organização, URL, licença, citação e data de acesso), e também a lista de quais arquivos do jogo vêm de quais fontes.

## Exemplos (console do navegador)

```js
morgenthau.api.indicador("BRA", "MS.MIL.XPND.GD.ZS")   // gasto militar do Brasil, % do PIB, com ano e fonte
morgenthau.api.ambienteEm(-60, -3)                      // Amazônia hoje no jogo
morgenthau.api.transferir(morgenthau.api.provinciaEm(-54.6, -25.5).indice, "PRY")  // muda o dono de uma província
```

// Modos de mapa: cada um mostra uma camada de dados reais, com legenda e fonte.
export interface Modo {
  id: number; nome: string; tecla: string; icone: string; descricao: string;
  legenda: { tipo: "rampa"; cores: string[]; rotulos: string[]; unidade: string } | { tipo: "classes"; itens: [string, string][] } | { tipo: "texto"; texto: string };
  arquivos: string[];
}

const KOPPEN_GRUPOS: [string, string][] = [
  ["#0000ff", "A · Tropical (Af, Am, Aw)"], ["#ff0000", "B · Árido (BW, BS)"], ["#c8ff50", "C · Temperado (Cf, Cs, Cw)"],
  ["#37c8ff", "D · Continental (Df, Ds, Dw)"], ["#b2b2b2", "E · Polar (ET, EF)"],
];

export const MODOS: Modo[] = [
  { id: 0, nome: "Físico", tecla: "1", icone: "🌍", descricao: "A Terra como ela é neste mês: biomas, verdor da vegetação, neve, profundidade e temperatura do mar, gelo e nuvens.",
    legenda: { tipo: "texto", texto: "Cores calculadas dos dados (não são fotos): cobertura do solo MODIS + verdor NDVI do mês + neve do mês; oceano pela profundidade ETOPO e temperatura MODIS." },
    arquivos: ["vegetacao/cobertura.png", "vegetacao/ndvi_mensal.png", "vegetacao/neve_mensal.png", "relevo/altitude.png", "oceano/temperatura_mensal.png", "oceano/gelo_mensal.png", "atmosfera/nuvens_mensal.png"] },
  { id: 1, nome: "Político", tecla: "2", icone: "🏛️", descricao: "Quem possui cada província. As fronteiras são desenhadas a partir da posse e mudam quando o território muda de dono.",
    legenda: { tipo: "texto", texto: "Cores vizinhas nunca se repetem (MAPCOLOR9 do Natural Earth). Linha dourada: seleção." },
    arquivos: ["territorio/provincias.png"] },
  { id: 2, nome: "Relevo", tecla: "3", icone: "⛰️", descricao: "Altitude da terra e profundidade do mar (ETOPO 2022).",
    legenda: { tipo: "rampa", cores: ["#0a1f52", "#2666b3", "#8ccde6", "#529052", "#dbc785", "#9e7350", "#f2f2f2"], rotulos: ["−6000", "−1000", "0", "500", "2000", "3500", "5000+"], unidade: "m" },
    arquivos: ["relevo/altitude.png"] },
  { id: 3, nome: "Clima", tecla: "4", icone: "🌦️", descricao: "Zonas climáticas de Köppen-Geiger, calculadas da climatologia real 2014–2023 (NASA GLDAS e MERRA-2).",
    legenda: { tipo: "classes", itens: KOPPEN_GRUPOS }, arquivos: ["clima/koppen.png"] },
  { id: 4, nome: "Temperatura", tecla: "5", icone: "🌡️", descricao: "Temperatura média do ar no mês atual do jogo (média 2014–2023, NASA GLDAS), interpolada dia a dia.",
    legenda: { tipo: "rampa", cores: ["#4d1a73", "#2659d9", "#d9edf2", "#fab333", "#b31414"], rotulos: ["−40", "−20", "0", "20", "40"], unidade: "°C" },
    arquivos: ["clima/temperatura_mensal.png"] },
  { id: 5, nome: "Chuva", tecla: "6", icone: "🌧️", descricao: "Chuva média do mês atual do jogo (média 2014–2023, NASA GLDAS e MERRA-2).",
    legenda: { tipo: "rampa", cores: ["#d9bf8c", "#bfd973", "#40a659", "#2673cc", "#592699"], rotulos: ["0", "40", "150", "340", "600+"], unidade: "mm/mês" },
    arquivos: ["clima/chuva_mensal.png"] },
  { id: 6, nome: "Vegetação", tecla: "7", icone: "🌿", descricao: "Verdor da vegetação (NDVI) no mês atual do jogo, medido por satélite (MODIS).",
    legenda: { tipo: "rampa", cores: ["#9e8057", "#ccc773", "#8cb84d", "#388c33", "#0f4d1a"], rotulos: ["0", "0,2", "0,45", "0,7", "0,9"], unidade: "NDVI" },
    arquivos: ["vegetacao/ndvi_mensal.png"] },
  { id: 7, nome: "Oceano", tecla: "8", icone: "🌊", descricao: "Temperatura da superfície do mar e gelo marinho no mês atual do jogo.",
    legenda: { tipo: "rampa", cores: ["#4d1a73", "#2659d9", "#d9edf2", "#fab333", "#b31414"], rotulos: ["−2", "6", "15", "23", "32"], unidade: "°C · branco = gelo" },
    arquivos: ["oceano/temperatura_mensal.png", "oceano/gelo_mensal.png"] },
];

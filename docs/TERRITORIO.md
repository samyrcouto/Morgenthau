# Território: províncias do jogo

> Gerado por `pipeline/natural_earth.py` a partir das regras de `pipeline/regras_territorio.py`. Não edite à mão.

As províncias partem do admin-1 do Natural Earth 10m (4.596 feições), com três ajustes para que uma
província seja equivalente a um estado ou região:

1. **Equivalência a estados.** Onde o admin-1 é um nível abaixo (municípios, departamentos, províncias dentro de
   regiões), as feições são dissolvidas na subdivisão equivalente, pelos atributos do próprio NE
   (`region`, `region_cod`, `geonunit`) ou por tabela explícita.
2. **Territórios minúsculos** (cidades-Estado, microestados, ilhas com subdivisões de poucos km²) viram uma
   província só.
3. **Cidades não têm província própria.** Uma unidade que é cidade (pelo tipo do NE ou por tabela) é fundida à
   província vizinha do mesmo país com a maior fronteira comum; sem vizinha (enclaves, ilhas), vai para a mais
   próxima do mesmo país. A cidade continua em `vetores/cidades.json`.

Partes de um país que nenhuma feição admin-1 cobre vão para a província mais próxima do mesmo país; países sem
nenhum admin-1 viram uma província única. Em `provincias.json`, `partes` lista os `adm1_code` originais.

**Total:** 4596 feições admin-1 → **3033 províncias**.

## Palestina

Por decisão do projeto, a Palestina (`PSX`) é um país soberano: `soberano = "PSX"`, tipo "País soberano".
No Natural Earth 5.1.1 ela aparece como `Indeterminate`, com `SOV_A3 = IS1`. Suas províncias são a
Cisjordânia (`WEB+00?`) e a Faixa de Gaza (`GAZ+00?`). As áreas disputadas com Israel continuam em
`fronteiras.json` → `disputadas`.

## 1. Países com províncias agrupadas

| País | Antes | Depois | Decisão |
| --- | ---: | ---: | --- |
| Antígua e Barbuda (`ATG`) | 8 | 2 | 6 paróquias de Antígua (mediana de 44 km²) viram uma província; Barbuda, com conselho próprio, fica separada; a rocha de Redonda vai com Antígua. |
| Azerbaijão (`AZE`) | 78 | 10 | O admin-1 do NE são 78 distritos e cidades (mediana de 1.114 km²); agrupados nas 10 regiões econômicas do campo region_cod (divisão anterior à reforma de 2021). |
| Espanha (`ESP`) | 52 | 17 | O admin-1 do NE são as 50 províncias e as 2 cidades autônomas; o nível equivalente a estado são as 17 comunidades autônomas (campo region). Ceuta e Melilla seguem a regra das cidades. |
| França (`FRA`) | 101 | 18 | O admin-1 do NE são os 101 departamentos; o nível equivalente a estado são as 13 regiões metropolitanas e as 5 ultramarinas (campo region/region_cod do NE). |
| Reino Unido (`GBR`) | 232 | 12 | O admin-1 do NE são 232 condados, autoridades unitárias e boroughs; o nível equivalente são as 9 regiões da Inglaterra (campo region) e as nações Escócia, País de Gales e Irlanda do Norte (geonunit). |
| Itália (`ITA`) | 110 | 20 | O admin-1 do NE são as 110 províncias; o nível equivalente a estado são as 20 regiões (region_cod). |
| São Cristóvão e Nevis (`KNA`) | 14 | 2 | 14 paróquias de poucos km²; agrupadas nas duas ilhas (campo region), já que Névis tem governo próprio. |
| Kosovo (`KOS`) | 30 | 7 | O admin-1 do NE são 30 municípios (mediana de 348 km²); agrupados nos 7 distritos (campo region). |
| Sri Lanka (`LKA`) | 25 | 9 | O admin-1 do NE são os 25 distritos; o primeiro nível do Sri Lanka são as 9 províncias, com conselho provincial (region_cod = ISO 3166-2:LK). |
| Letônia (`LVA`) | 119 | 5 | O admin-1 do NE são 119 municípios (mediana de 373 km²); o nível equivalente são as 5 regiões de planejamento (campo region). |
| Moldávia (`MDA`) | 40 | 5 | O admin-1 do NE são 35 distritos e 3 cidades (mediana de 801 km²); agrupados nas regiões de desenvolvimento Norte, Centro e Sul, na Gagaúzia e na Transnístria (tabela por código). |
| Macedônia do Norte (`MKD`) | 84 | 8 | O admin-1 do NE são 84 municípios (mediana de 229 km²); o nível equivalente são as 8 regiões estatísticas (campo region; 15 municípios sem region foram atribuídos por tabela). |
| Malta (`MLT`) | 68 | 3 | O admin-1 do NE são 68 conselhos locais (mediana de 3 km²); agrupados nas regiões do campo region do NE (Gozo, Malta Majjistral, Malta Xlokk). |
| Filipinas (`PHL`) | 118 | 17 | O admin-1 do NE são 81 províncias e 37 cidades independentes; o nível equivalente são as 17 regiões (region_cod = ISO 3166-2:PH). ARMM aparece como Bangsamoro, que a substituiu em 2019. |
| Eslovênia (`SVN`) | 193 | 12 | O admin-1 do NE são 193 municípios (mediana de 75 km²); o nível equivalente são as 12 regiões estatísticas (campo region). |
| Uganda (`UGA`) | 112 | 4 | O admin-1 do NE são 112 distritos (mediana de 1.663 km²); agrupados nas 4 regiões (campo region; ISO 3166-2:UG). |

## 2. Territórios com uma província só

| País | Antes | Motivo |
| --- | ---: | --- |
| Anguilla (`AIA`) | 15 | ilha de 87 km² com 15 distritos |
| Åland (`ALD`) | 11 | arquipélago autônomo de 942 km² com 12 municípios |
| Andorra (`AND`) | 7 | microestado (7 paróquias) |
| Samoa Americana (`ASM`) | 5 | ilhas somando 180 km² com 5 distritos |
| Bermudas (`BMU`) | 11 | ilha de 62 km² com 11 paróquias e municípios |
| Barbados (`BRB`) | 11 | ilha de 444 km² com 11 paróquias |
| Dominica (`DMA`) | 10 | ilha de 730 km² com 10 paróquias |
| Granada (`GRD`) | 7 | ilha de 347 km² com 6 paróquias e uma dependência |
| Hong Kong (`HKG`) | 18 | cidade (região administrativa especial) |
| Santa Lúcia (`LCA`) | 11 | ilha de 605 km² com 11 quarters |
| Liechtenstein (`LIE`) | 11 | microestado (11 municípios de 8 km² em média) |
| Macau (`MAC`) | 1 | cidade (região administrativa especial) |
| Mônaco (`MCO`) | 1 | cidade-Estado |
| Montserrat (`MSR`) | 3 | ilha de 100 km² com 3 paróquias |
| Nauru (`NRU`) | 14 | ilha de 21 km² com 14 distritos |
| Palau (`PLW`) | 16 | ilhas somando 492 km² com 16 estados de 30 km² em média |
| Singapura (`SGP`) | 5 | cidade-Estado |
| San Marino (`SMR`) | 9 | microestado (9 castelli de 7 km² em média) |
| Seychelles (`SYC`) | 26 | ilhas somando 436 km² com 26 distritos de 7 km² em média |
| Vaticano (`VAT`) | 1 | cidade-Estado |
| São Vicente e Granadinas (`VCT`) | 6 | ilhas somando 368 km² com 6 paróquias |

## 3. Cidades fundidas

| País | Cidade (adm1_code) | Fundida em | Critério | Por quê |
| --- | --- | --- | --- | --- |
| Alemanha | Berlim (`DEU-1599`) | Brandemburgo (`DEU-3487`) | maior fronteira comum (159 km) | Berlim (cidade-estado) |
| Alemanha | Bremen (`DEU-1575`) | Baixa Saxônia (`DEU-1576`) | maior fronteira comum (125 km) | Bremen (cidade-estado, duas partes) |
| Alemanha | Hamburgo (`DEU-1578`) | Schleswig-Holstein (`DEU-1579`) | maior fronteira comum (87 km) | Hamburgo (cidade-estado) |
| Angola | Luanda (`AGO-1880`) | Bengo (`AGO-1877`) | maior fronteira comum (138 km) | Luanda |
| Argentina | Ciudad de Buenos Aires (`ARG-5493`) | Buenos Aires (`ARG-1295`) | maior fronteira comum (54 km) | tipo Federal District |
| Argélia | Argel (`DZA-2195`) | Blida (`DZA-2209`) | maior fronteira comum (23 km) | Argel |
| Armênia | Erevan (`ARM-1675`) | Kotayk (`ARM-1673`) | maior fronteira comum (33 km) | tipo City |
| Austrália | Território da Capital Australiana (`AUS-2653`) | Nova Gales do Sul (`AUS-2654`) | maior fronteira comum (246 km) | Território da Capital Australiana (Camberra) |
| Bahamas | Nova Providência (`BHS-5009`) | North Andros (`BHS-5019`) | sem vizinha no país; a mais próxima | tipo Capital |
| Benin | Littoral (`BEN-2175`) | Atlantique (`BEN-2174`) | maior fronteira comum (15 km) | Littoral (Cotonou) |
| Bielorrússia | Minsk (`BLR-4825`) | Voblast de Minsk (`BLR-2345`) | maior fronteira comum (105 km) | Minsk (cidade) |
| Botsuana | Francistown (`BWA-5502`) | Nordeste (`BWA-4853`) | maior fronteira comum (44 km) | tipo City |
| Botsuana | Gaborone (`BWA-5501`) | Sudeste (`BWA-2648`) | maior fronteira comum (39 km) | tipo City |
| Botsuana | Jwaneng (`BWA-5506`) | Sul (`BWA-2649`) | maior fronteira comum (56 km) | tipo Town |
| Botsuana | Lobatse (`BWA-5503`) | Sudeste (`BWA-2648`) | maior fronteira comum (23 km) | tipo Town |
| Botsuana | Selebi-Phikwe (`BWA-5504`) | Central (`BWA-2630`) | maior fronteira comum (28 km) | tipo Town |
| Botsuana | Sowa (`BWA-5505`) | Central (`BWA-2630`) | maior fronteira comum (35 km) | tipo Township |
| Brasil | Distrito Federal (`BRA-599`) | Goiás (`BRA-1294`) | maior fronteira comum (323 km) | tipo Federal District |
| Bulgária | Província da Cidade de Sófia (`BGR-2243`) | Sófia (`BGR-2244`) | maior fronteira comum (165 km) | Sófia (cidade) |
| Burundi | Bujumbura Mairie (`BDI-3364`) | Bujumbura Rural (`BDI-4854`) | maior fronteira comum (67 km) | Bujumbura |
| Bélgica | Brussels (`BEL-3474`) | Brabante Flamengo (`BEL-3475`) | maior fronteira comum (58 km) | tipo Capital Region |
| Camboja | Phnom Penh (`KHM-1789`) | Kandal (`KHM-1786`) | maior fronteira comum (86 km) | Phnom Penh |
| Catar | Doha (`QAT-1099`) | Al Rayyan (`QAT-1100`) | maior fronteira comum (33 km) | Doha |
| Cazaquistão | Almaty City (`KAZ-4829`) | Almaty (`KAZ-3207`) | maior fronteira comum (67 km) | tipo City |
| Cazaquistão | Nur-Sultã (`KAZ-4830`) | Aqmola (`KAZ-3202`) | maior fronteira comum (95 km) | tipo City |
| Chade | Jamena (`TCD-4857`) | Chari-Baguirmi (`TCD-5580`) | maior fronteira comum (35 km) | tipo Capital |
| China | Chongqing (`CHN-1154`) | Sichuan (`CHN-1809`) | maior fronteira comum (865 km) | Chongqing (município) |
| China | Pequim (`CHN-1155`) | Hebei (`CHN-1811`) | maior fronteira comum (680 km) | Pequim (município) |
| China | Tianjin (`CHN-1816`) | Hebei (`CHN-1811`) | maior fronteira comum (525 km) | Tianjin (município) |
| China | Xangai (`CHN-1819`) | Jiangsu (`CHN-1818`) | maior fronteira comum (91 km) | Xangai (município) |
| Colômbia | Bogotá (`COL-1399`) | Cundinamarca (`COL-1398`) | maior fronteira comum (270 km) | tipo Federal District |
| Coreia do Norte | Pyongyang (`PRK-3305`) | Pyongan Sul (`PRK-3313`) | maior fronteira comum (168 km) | tipo Special City |
| Coreia do Sul | Busan (`KOR-2507`) | Gyeongsang do Sul (`KOR-2505`) | maior fronteira comum (37 km) | tipo Metropolitan City |
| Coreia do Sul | Cidade de Sejong (`KOR-5129`) | Chungcheong do Sul (`KOR-2502`) | maior fronteira comum (68 km) | tipo Special self-governing city |
| Coreia do Sul | Daegu (`KOR-2504`) | Gyeongsang do Norte (`KOR-2509`) | maior fronteira comum (92 km) | tipo Metropolitan City |
| Coreia do Sul | Daejeon (`KOR-2503`) | Chungcheong do Sul (`KOR-2502`) | maior fronteira comum (51 km) | tipo Metropolitan City |
| Coreia do Sul | Gwangju (`KOR-2500`) | Jeolla do Sul (`KOR-2506`) | maior fronteira comum (45 km) | tipo Metropolitan City |
| Coreia do Sul | Incheon (`KOR-2495`) | Gyeonggi (`KOR-2498`) | maior fronteira comum (35 km) | tipo Metropolitan City |
| Coreia do Sul | Seul (`KOR-2497`) | Gyeonggi (`KOR-2498`) | maior fronteira comum (112 km) | tipo Capital Metropolitan City |
| Coreia do Sul | Ulsan (`KOR-2508`) | Gyeongsang do Norte (`KOR-2509`) | maior fronteira comum (53 km) | tipo Metropolitan City |
| Croácia | Grad Zagreb (`HRV-1589`) | Zagrebacka (`HRV-1588`) | maior fronteira comum (117 km) | tipo City |
| Cuba | Havana (`CUB-1428`) | Mayabeque (`CUB-5489`) | maior fronteira comum (69 km) | Havana |
| Djibuti | Djibouti (`DJI-1567`) | Arta (`DJI-1568`) | maior fronteira comum (33 km) | tipo City |
| Espanha | Ceuta (`ESP-5815`) | Andaluzia (`ESP-andalucia`) | sem vizinha no país; a mais próxima | tipo Autonomous City |
| Espanha | Melilla (`ESP-5835`) | Andaluzia (`ESP-andalucia`) | sem vizinha no país; a mais próxima | tipo Autonomous City |
| Estados Unidos | District of Columbia (`USA-3556`) | Maryland (`USA-3557`) | maior fronteira comum (40 km) | tipo Federal District |
| Etiópia | Adis Abeba (`ETH-3133`) | Oromia (`ETH-3131`) | maior fronteira comum (99 km) | Adis Abeba |
| Etiópia | Dire Dawa (`ETH-3135`) | Somali (`ETH-3134`) | maior fronteira comum (94 km) | Dire Dawa |
| Etiópia | Harari (`ETH-3136`) | Oromia (`ETH-3131`) | maior fronteira comum (81 km) | Harari (cidade de Harar) |
| Geórgia | Tiblíssi (`GEO-3036`) | Kvemo Kartli (`GEO-3037`) | maior fronteira comum (58 km) | tipo Independent City |
| Guiné | Conacri (`GIN-5630`) | Prefeitura de Dubreka (`GIN-5635`) | maior fronteira comum (5 km) | Conacri |
| Guiné-Bissau | Bissau (`GNB-769`) | Biombo (`GNB-5500`) | maior fronteira comum (19 km) | Bissau |
| Gâmbia | Banjul (`GMB-2153`) | Costa Oeste (`GMB-5512`) | maior fronteira comum (23 km) | tipo Independent City |
| Hungria | Budapeste (`HUN-3160`) | Pest (`HUN-3164`) | maior fronteira comum (92 km) | tipo Capital City |
| Hungria | Békéscsaba (`HUN-4919`) | Békés (`HUN-3171`) | maior fronteira comum (63 km) | tipo Urban county |
| Hungria | Debrecen (`HUN-4924`) | Hajdú-Bihar (`HUN-3173`) | maior fronteira comum (136 km) | tipo Urban county |
| Hungria | Dunaújváros (`HUN-4925`) | Fejér (`HUN-3162`) | maior fronteira comum (29 km) | tipo Urban county |
| Hungria | Eger (`HUN-4920`) | Heves (`HUN-3174`) | maior fronteira comum (54 km) | tipo Urban county |
| Hungria | Győr (`HUN-4905`) | Győr-Moson-Sopron (`HUN-3156`) | maior fronteira comum (62 km) | tipo Urban county |
| Hungria | Hódmezővásárhely (`HUN-4917`) | Csongrád-Csanád (`HUN-3172`) | maior fronteira comum (108 km) | tipo Urban county |
| Hungria | Kaposvár (`HUN-4912`) | Somogy (`HUN-3157`) | maior fronteira comum (62 km) | tipo Urban county |
| Hungria | Kecskemét (`HUN-4915`) | Bács-Kiskun (`HUN-3161`) | maior fronteira comum (58 km) | tipo Urban county |
| Hungria | Miskolc (`HUN-4922`) | Borsod-Abaúj-Zemplén (`HUN-3168`) | maior fronteira comum (86 km) | tipo Urban county |
| Hungria | Nagykanizsa (`HUN-4911`) | Zala (`HUN-3159`) | maior fronteira comum (51 km) | tipo Urban county |
| Hungria | Nyíregyháza (`HUN-4923`) | Szabolcs-Szatmár-Bereg (`HUN-3169`) | maior fronteira comum (77 km) | tipo Urban county |
| Hungria | Pécs (`HUN-4913`) | Baranya (`HUN-3155`) | maior fronteira comum (65 km) | tipo Urban county |
| Hungria | Salgótarján (`HUN-4921`) | Nógrád (`HUN-3166`) | maior fronteira comum (32 km) | tipo Urban county |
| Hungria | Sopron (`HUN-4904`) | Győr-Moson-Sopron (`HUN-3156`) | maior fronteira comum (18 km) | tipo Urban county |
| Hungria | Szeged (`HUN-4916`) | Csongrád-Csanád (`HUN-3172`) | maior fronteira comum (76 km) | tipo Urban county |
| Hungria | Szekszárd (`HUN-4914`) | Tolna (`HUN-3165`) | maior fronteira comum (66 km) | tipo Urban county |
| Hungria | Szolnok (`HUN-4918`) | Jász-Nagykun-Szolnok (`HUN-3175`) | maior fronteira comum (67 km) | tipo Urban county |
| Hungria | Szombathely (`HUN-4903`) | Vas (`HUN-3138`) | maior fronteira comum (49 km) | tipo Urban county |
| Hungria | Székesfehérvár (`HUN-4908`) | Fejér (`HUN-3162`) | maior fronteira comum (73 km) | tipo Urban county |
| Hungria | Tatabánya (`HUN-4906`) | Komárom-Esztergom (`HUN-3163`) | maior fronteira comum (31 km) | tipo Urban county |
| Hungria | Veszprém (`HUN-4909`) | Veszprém (`HUN-3158`) | maior fronteira comum (66 km) | tipo Urban county |
| Hungria | Zalaegerszeg (`HUN-4910`) | Zala (`HUN-3159`) | maior fronteira comum (42 km) | tipo Urban county |
| Hungria | Érd (`HUN-4907`) | Pest (`HUN-3164`) | maior fronteira comum (36 km) | tipo Urban county |
| Ilhas Salomão | Honiara (`SLB-5130`) | Guadalcanal (`SLB-1263`) | maior fronteira comum (18 km) | Honiara |
| Indonésia | Jacarta (`IDN-1227`) | Java Ocidental (`IDN-1223`) | maior fronteira comum (58 km) | tipo Special district |
| Iraque | Bagdad (`IRQ-3063`) | Diyala (`IRQ-3243`) | maior fronteira comum (60 km) | Bagdá |
| Irlanda | Cork (`IRL-5569`) | Cork (`IRL-78`) | maior fronteira comum (28 km) | tipo City |
| Irlanda | Dublin (`IRL-5575`) | Fingal (`IRL-5574`) | maior fronteira comum (21 km) | Dublin (cidade) |
| Irlanda | Galway (`IRL-5568`) | Galway (`IRL-713`) | maior fronteira comum (25 km) | tipo City |
| Irlanda | Limerick (`IRL-5570`) | Limerick (`IRL-726`) | maior fronteira comum (13 km) | tipo City |
| Irlanda | Waterford (`IRL-5571`) | Waterford (`IRL-1444`) | maior fronteira comum (20 km) | tipo City |
| Islândia | Reykjavík (`ISL-5131`) | Höfuðborgarsvæði (`ISL-709`) | maior fronteira comum (49 km) | Reykjavík |
| Iêmen | Amanat Al Asimah (`YEM-3498`) | Sana'a (`YEM-3496`) | maior fronteira comum (123 km) | Sanaã (cidade) |
| Jamaica | Kingston (`JAM-1377`) | Saint Andrew (`JAM-1382`) | maior fronteira comum (14 km) | Kingston |
| Laos | Vientiane [prefecture] (`LAO-3283`) | Vientiane (`LAO-3284`) | maior fronteira comum (132 km) | Prefeitura de Vientiane |
| Líbano | Beirute (`LBN-3024`) | Monte Líbano (`LBN-3025`) | maior fronteira comum (9 km) | Beirute |
| Maldivas | Malé (`MDV-5234`) | Kaafu Atoll (`MDV-5230`) | sem vizinha no país; a mais próxima | tipo Capital |
| Mali | Bamako (`MLI-2792`) | Koulikoro (`MLI-4860`) | maior fronteira comum (53 km) | Bamako |
| Malásia | Kuala Lumpur (`MYS-4831`) | Selangor (`MYS-1148`) | maior fronteira comum (67 km) | tipo Federal Territory |
| Malásia | Labuan (`MYS-4833`) | Sabá (`MYS-1186`) | sem vizinha no país; a mais próxima | tipo Federal Territory |
| Malásia | Putrajaya (`MYS-4832`) | Selangor (`MYS-1148`) | maior fronteira comum (31 km) | tipo Federal Territory |
| Mauritânia | Nouakchott (`MRT-2787`) | Trarza (`MRT-2788`) | maior fronteira comum (112 km) | Nouakchott |
| Maurício | Beau Bassin-Rose Hill (`MUS-5181`) | Plaines Wilhems (`MUS-5188`) | maior fronteira comum (6 km) | tipo City |
| Maurício | Curepipe (`MUS-5183`) | Plaines Wilhems (`MUS-5188`) | maior fronteira comum (14 km) | tipo City |
| Maurício | Port Louis (`MUS-5189`) | Pamplemousses (`MUS-5187`) | maior fronteira comum (13 km) | tipo City |
| Maurício | Port Louis city (`MUS-5190`) | Pamplemousses (`MUS-5187`) | maior fronteira comum (13 km) | tipo City |
| Maurício | Quatre Bornes (`MUS-5191`) | Plaines Wilhems (`MUS-5188`) | maior fronteira comum (8 km) | tipo City |
| Maurício | Vacoas-Phoenix (`MUS-5196`) | Plaines Wilhems (`MUS-5188`) | maior fronteira comum (16 km) | tipo City |
| Moldávia | Bălţi (`MDA-1618`) | Norte (`MDA-nord`) | maior fronteira comum (45 km) | tipo City |
| Moldávia | Chișinău (`MDA-1627`) | Centro (`MDA-centru`) | maior fronteira comum (78 km) | tipo City |
| Moldávia | Tighina (`MDA-1650`) | Sul (`MDA-sud`) | maior fronteira comum (61 km) | tipo City |
| Mongólia | Darhan-Uul (`MNG-3328`) | Selenge (`MNG-3326`) | maior fronteira comum (300 km) | Darkhan-Uul (cidade de Darkhan) |
| Mongólia | Govĭsümber (`MNG-3330`) | Töv (`MNG-3329`) | maior fronteira comum (64 km) | Govisümber (cidade de Choir) |
| Mongólia | Orhon (`MNG-3324`) | Bulgan (`MNG-3323`) | maior fronteira comum (81 km) | Orkhon (cidade de Erdenet) |
| Mongólia | Ulan Bator (`MNG-3331`) | Töv (`MNG-3329`) | maior fronteira comum (277 km) | Ulaanbaatar |
| Moçambique | Maputo (`MOZ-5854`) | Maputo (`MOZ-1927`) | maior fronteira comum (22 km) | Maputo (cidade) |
| México | Cidade do México (`MEX-2727`) | México (`MEX-2731`) | maior fronteira comum (128 km) | tipo Federal District |
| Nigéria | Território da Capital Federal (`NGA-3470`) | Níger (`NGA-2851`) | maior fronteira comum (173 km) | Território da Capital Federal (Abuja) |
| Noruega | Oslo (`NOR-921`) | Buskerud (`NOR-918`) | maior fronteira comum (50 km) | Oslo |
| Níger | Niamey (`NER-94`) | Tillabéri (`NER-4859`) | maior fronteira comum (105 km) | tipo Capital District |
| Papua-Nova Guiné | Port Moresby (`PNG-1254`) | Central (`PNG-1249`) | maior fronteira comum (44 km) | Distrito da Capital Nacional (Port Moresby) |
| Paquistão | Território da Capital Islamabad (`PAK-1110`) | Punjab (`PAK-1113`) | maior fronteira comum (115 km) | tipo Capital Territory |
| Paraguai | Assunção (`PRY-4837`) | Central (`PRY-607`) | maior fronteira comum (22 km) | tipo Capital District |
| Peru | Callao (`PER-3505`) | Lima (`PER-591`) | sem vizinha no país; a mais próxima | Callao |
| Peru | Lima Province (`PER-587`) | Lima (`PER-591`) | maior fronteira comum (230 km) | tipo Captial District |
| Quirguistão | Bisqueque (`KGZ-1115`) | Chuy (`KGZ-1116`) | maior fronteira comum (50 km) | Bishkek |
| Quênia | Nairóbi (`KEN-1196`) | Central (`KEN-1195`) | maior fronteira comum (67 km) | tipo National Capital Area |
| República Centro-Africana | Bangui (`CAF-1460`) | Ombella-M'Poko (`CAF-4856`) | maior fronteira comum (31 km) | tipo Autonomous Commune |
| República Democrática do Congo | Kinshasa (`COD-1884`) | Congo Central (`COD-1883`) | maior fronteira comum (222 km) | tipo Neutral City |
| República Dominicana | Distrito Nacional (`DOM-1985`) | Santo Domingo (`DOM-1394`) | maior fronteira comum (30 km) | tipo National District |
| Romênia | Bucareste (`ROU-128`) | Ilfov (`ROU-4844`) | maior fronteira comum (92 km) | tipo City |
| Ruanda | Kigali (`RWA-3495`) | Oriental (`RWA-3493`) | maior fronteira comum (55 km) | Kigali |
| Rússia | Moskva (`RUS-2365`) | Moskovskaya (`RUS-2364`) | maior fronteira comum (350 km) | tipo Federal City |
| Rússia | Sebastopol (`RUS-5482`) | República Autônoma da Crimeia (`RUS-283`) | maior fronteira comum (82 km) | tipo Federal City |
| Rússia | São Petersburgo (`RUS-2337`) | Leningrado (`RUS-2336`) | maior fronteira comum (208 km) | tipo Federal City |
| Senegal | Dakar (`SEN-759`) | Thiès (`SEN-768`) | maior fronteira comum (33 km) | Dakar |
| Serra Leoa | Western Area (`SLE-761`) | Província do Norte (`SLE-762`) | maior fronteira comum (22 km) | Área Ocidental (Freetown) |
| Somália | Banaadir (`SOM-2407`) | Shabeellaha Dhexe (`SOM-2410`) | maior fronteira comum (24 km) | Banaadir (Mogadíscio) |
| Suriname | Paramaribo (`SUR-72`) | Wanica (`SUR-74`) | maior fronteira comum (20 km) | Paramaribo |
| Suíça | Basileia-Cidade (`CHE-3425`) | Basileia-Campo (`CHE-3423`) | maior fronteira comum (14 km) | Basileia-Cidade (cantão urbano de 37 km²) |
| Sérvia | Belgrado (`SRB-836`) | Kolubara (`SRB-837`) | maior fronteira comum (79 km) | tipo City |
| Síria | Damasco (`SYR-4843`) | Rif Dimashq (`SYR-144`) | maior fronteira comum (48 km) | Damasco |
| Tailândia | Bangkok (`THA-416`) | Samut Prakan (`THA-422`) | maior fronteira comum (73 km) | Bangkok |
| Taiwan | Chiayi City (`TWN-1171`) | Chiayi (`TWN-1170`) | maior fronteira comum (35 km) | tipo Provincial City |
| Taiwan | Hsinchu City (`TWN-1161`) | Hsinchu (`TWN-1162`) | maior fronteira comum (28 km) | tipo Provincial City |
| Taiwan | Keelung (`TWN-1164`) | Novo Taipé (`TWN-1167`) | maior fronteira comum (34 km) | tipo Provincial City |
| Taiwan | Taipé (`TWN-1166`) | Novo Taipé (`TWN-1167`) | maior fronteira comum (72 km) | Taipé (cidade) |
| Tajiquistão | Duchambe (`TJK-5491`) | Karotegin (`TJK-368`) | maior fronteira comum (62 km) | tipo Independent City |
| Tanzânia | Dar es Salaam (`TZA-3378`) | Pwani (`TZA-3382`) | maior fronteira comum (138 km) | Dar es Salaam |
| Tchéquia | Praga (`CZE-1595`) | Boêmia Central (`CZE-1596`) | maior fronteira comum (97 km) | Praga |
| Trinidad e Tobago | Arima (`TTO-53`) | Tunapuna Piarco (`TTO-61`) | maior fronteira comum (14 km) | tipo City |
| Trinidad e Tobago | Chaguanas (`TTO-63`) | Couva Tabaquite Talparo (`TTO-58`) | maior fronteira comum (17 km) | tipo City |
| Trinidad e Tobago | Point Fortin (`TTO-60`) | Siparia (`TTO-52`) | maior fronteira comum (15 km) | tipo City |
| Trinidad e Tobago | Port of Spain (`TTO-64`) | San Juan-Laventille (`TTO-56`) | maior fronteira comum (6 km) | tipo City |
| Trinidad e Tobago | San Fernando (`TTO-62`) | Corporação Regional Princes Town (`TTO-57`) | maior fronteira comum (6 km) | tipo City |
| Tunísia | Túnis (`TUN-108`) | Manouba (`TUN-102`) | maior fronteira comum (45 km) | Túnis |
| Ucrânia | Kiev City (`UKR-4826`) | Kiev (`UKR-321`) | maior fronteira comum (270 km) | Kiev (cidade) |
| Uruguai | Montevidéu (`URY-21`) | Canelones (`URY-17`) | maior fronteira comum (50 km) | Montevidéu |
| Uzbequistão | Tasquente (`UZB-4828`) | Tashkent (`UZB-372`) | maior fronteira comum (67 km) | Tashkent (cidade) |
| Venezuela | Distrito Capital (`VEN-43`) | Miranda (`VEN-47`) | maior fronteira comum (47 km) | tipo Capital District |
| Vietnã | Can Tho (`VNM-499`) | An Giang (`VNM-498`) | maior fronteira comum (56 km) | Cần Thơ (município) |
| Vietnã | Cidade de Ho Chi Minh (`VNM-501`) | Long An (`VNM-503`) | maior fronteira comum (78 km) | tipo City|Municipality|Thanh Pho |
| Vietnã | Da Nang (`VNM-491`) | Quang Nam (`VNM-487`) | maior fronteira comum (56 km) | tipo City|Municipality|Thanh Pho |
| Vietnã | Haiphong (`VNM-4600`) | Hai Duong (`VNM-460`) | maior fronteira comum (51 km) | Haiphong (município) |
| Vietnã | Hanói (`VNM-462`) | Hoa Binh (`VNM-459`) | maior fronteira comum (83 km) | Hanói (município) |
| Zimbábue | Bulawayo (`ZWE-531`) | Matabelelândia Norte (`ZWE-526`) | maior fronteira comum (94 km) | tipo City |
| Zimbábue | Harare (`ZWE-525`) | Mashonaland Este (`ZWE-528`) | maior fronteira comum (87 km) | tipo City |
| Áustria | Viena (`AUT-2331`) | Baixa Áustria (`AUT-2330`) | maior fronteira comum (89 km) | Viena (cidade-estado) |
| Índia | Chandigarh (`IND-2427`) | Punjab (`IND-3249`) | maior fronteira comum (32 km) | Chandigarh (cidade) |
| Índia | Deli (`IND-2428`) | Haryana (`IND-2430`) | maior fronteira comum (129 km) | Délhi (território da capital) |

Unidades com tipo de cidade no NE que **não** são fundidas (tipo errado na fonte):

- `ARG-1295`: província de Buenos Aires (o NE marca como Federal District por engano)
- `ISL-704`: Suðurnes é região (tipo errado no NE)
- `KEN-889`: província Oriental (tipo errado no NE)
- `KOR-2506`: Jeolla do Sul é província (tipo errado no NE)
- `KOR-2509`: Gyeongsang do Norte é província (tipo errado no NE)
- `MDV-5243`: Addu é o atol inteiro (Seenu), não só a cidade

## 4. Checagem por dados

Países com mais de 30 unidades e área mediana abaixo de 5.000 km², ou com tipos municipais, distritais,
paroquiais (e afins). A decisão de cada um:

| País | Gatilho | Antes | Depois | Decisão |
| --- | --- | ---: | ---: | --- |
| Anguilla (`AIA`) | tipos district | 15 | 1 | uma província (seção 2) |
| Antígua e Barbuda (`ATG`) | tipos parish | 8 | 2 | agrupado (seção 1) |
| Argentina (`ARG`) | tipos district | 24 | 23 | mantido: províncias; só a Cidade Autônoma de Buenos Aires é fundida |
| Azerbaijão (`AZE`) | 78 unidades. mediana 1.114 km²; tipos district/municip | 78 | 10 | agrupado (seção 1) |
| Bahamas (`BHS`) | tipos district | 30 | 29 | mantido: 30 distritos insulares, o primeiro nível oficial (ilhas distantes entre si) |
| Barbados (`BRB`) | tipos parish | 11 | 1 | uma província (seção 2) |
| Belize (`BLZ`) | tipos district | 6 | 6 | mantido: 6 distritos, primeiro nível oficial |
| Bielorrússia (`BLR`) | tipos municip | 7 | 6 | mantido: regiões (voblasts); Minsk (cidade) é fundida |
| Botsuana (`BWA`) | tipos district | 15 | 9 | mantido: distritos; cidades e vilas são fundidas |
| Brasil (`BRA`) | tipos district | 27 | 26 | mantido: 26 estados; o Distrito Federal é fundido a Goiás |
| Brunei (`BRN`) | tipos district | 4 | 4 | mantido: 4 distritos, primeiro nível oficial |
| Butão (`BTN`) | tipos district | 20 | 20 | mantido: 20 dzongkhags, primeiro nível oficial |
| Bósnia e Herzegovina (`BIH`) | tipos canton | 18 | 18 | mantido: cantões da Federação e regiões da República Srpska, unidades com governo próprio |
| Camboja (`KHM`) | tipos municip | 24 | 23 | mantido: províncias; Phnom Penh é fundida |
| Catar (`QAT`) | tipos municip | 7 | 6 | mantido: municípios; Doha é fundida |
| China (`CHN`) | tipos municip | 32 | 28 | mantido: províncias e regiões autônomas; os 4 municípios são fundidos |
| Chipre (`CYP`) | tipos district | 5 | 5 | mantido: 5 distritos |
| Colômbia (`COL`) | tipos district | 34 | 33 | mantido: departamentos; Bogotá é fundida |
| Cuba (`CUB`) | tipos municip | 16 | 15 | mantido: províncias; Havana é fundida; Isla de la Juventud é ilha, não cidade |
| Dominica (`DMA`) | tipos parish | 10 | 1 | uma província (seção 2) |
| Eslovênia (`SVN`) | 193 unidades. mediana 75 km²; tipos commune/municip | 193 | 12 | agrupado (seção 1) |
| Essuatíni (`SWZ`) | tipos district | 4 | 4 | mantido: 4 distritos |
| Estados Unidos (`USA`) | tipos district | 51 | 50 | mantido: estados; o Distrito de Colúmbia é fundido |
| Estônia (`EST`) | tipos municip | 15 | 15 | mantido: 15 condados (Saare vem com tipo errado de município) |
| Filipinas (`PHL`) | 118 unidades. mediana 2.049 km²; tipos municip | 118 | 17 | agrupado (seção 1) |
| Granada (`GRD`) | tipos parish | 7 | 1 | uma província (seção 2) |
| Hungria (`HUN`) | 43 unidades. mediana 538 km² | 43 | 19 | mantido: 19 condados; as 23 cidades com direitos de condado e Budapeste são fundidas |
| Indonésia (`IDN`) | tipos district | 33 | 32 | mantido: províncias; Jacarta é fundida |
| Irlanda (`IRL`) | 34 unidades. mediana 1.848 km² | 34 | 29 | mantido: condados; as cidades são fundidas |
| Israel (`ISR`) | tipos district | 6 | 6 | mantido: 6 distritos |
| Itália (`ITA`) | 110 unidades. mediana 2.459 km² | 110 | 20 | agrupado (seção 1) |
| Jamaica (`JAM`) | tipos parish | 14 | 13 | mantido: 14 paróquias, primeiro nível oficial; Kingston é fundida |
| Kosovo (`KOS`) | tipos district | 30 | 7 | agrupado (seção 1) |
| Laos (`LAO`) | tipos municip | 17 | 16 | mantido: províncias; a Prefeitura de Vientiane é fundida |
| Lesoto (`LSO`) | tipos district | 10 | 10 | mantido: 10 distritos |
| Letônia (`LVA`) | 119 unidades. mediana 373 km²; tipos municip | 119 | 5 | agrupado (seção 1) |
| Luxemburgo (`LUX`) | tipos district | 3 | 3 | mantido: 3 distritos |
| Líbia (`LBY`) | tipos municip | 22 | 22 | mantido: 22 shabiyat (distritos), primeiro nível oficial |
| Macedônia do Norte (`MKD`) | 84 unidades. mediana 229 km²; tipos municip | 84 | 8 | agrupado (seção 1) |
| Malawi (`MWI`) | tipos district | 28 | 28 | mantido: 28 distritos: as 3 regiões não têm governo e seriam grandes demais |
| Mali (`MLI`) | tipos district | 9 | 8 | mantido: regiões; Bamako é fundida |
| Malta (`MLT`) | 68 unidades. mediana 3 km² | 68 | 3 | agrupado (seção 1) |
| Mauritânia (`MRT`) | tipos district | 13 | 12 | mantido: regiões; Nouakchott é fundida |
| Maurício (`MUS`) | tipos district | 16 | 10 | mantido: distritos; as cidades são fundidas; Rodrigues e Agaléga ficam |
| Moldávia (`MDA`) | 40 unidades. mediana 801 km²; tipos district | 40 | 5 | agrupado (seção 1) |
| Mongólia (`MNG`) | tipos municip | 22 | 18 | mantido: aimags; os 4 municípios (Ulaanbaatar, Orkhon, Darkhan-Uul, Govisümber) são fundidos |
| Montenegro (`MNE`) | tipos municip | 21 | 21 | mantido: 21 municípios, o único nível do país (n < 30) |
| Montserrat (`MSR`) | tipos parish | 3 | 1 | uma província (seção 2) |
| México (`MEX`) | tipos district | 33 | 32 | mantido: estados; a Cidade do México é fundida |
| Nepal (`NPL`) | tipos district | 14 | 14 | mantido: 14 zonas (divisão anterior às 7 províncias de 2015; o NE não traz as províncias) |
| Níger (`NER`) | tipos district | 8 | 7 | mantido: regiões; Niamey é fundida |
| Paraguai (`PRY`) | tipos district | 18 | 17 | mantido: departamentos; Assunção é fundida |
| Países Baixos (`NLD`) | tipos municip | 15 | 15 | mantido: 12 províncias; Bonaire, Santo Eustáquio e Saba são ilhas, não cidades |
| Peru (`PER`) | tipos district | 26 | 24 | mantido: departamentos; Lima (província) e Callao são fundidos |
| Portugal (`PRT`) | tipos district | 20 | 20 | mantido: 18 distritos e 2 regiões autônomas, o nível usado no país |
| Reino Unido (`GBR`) | 232 unidades. mediana 290 km²; tipos borough/district | 232 | 12 | agrupado (seção 1) |
| República Centro-Africana (`CAF`) | tipos commune | 17 | 16 | mantido: prefeituras; Bangui é fundida |
| República Dominicana (`DOM`) | 32 unidades. mediana 1.324 km²; tipos district | 32 | 31 | mantido: 31 províncias, o primeiro nível oficial (não há regiões com governo); o Distrito Nacional é fundido |
| Saint-Pierre e Miquelon (`SPM`) | tipos commune | 2 | 2 | mantido: 2 comunas insulares |
| Santa Lúcia (`LCA`) | tipos quarter | 11 | 1 | uma província (seção 2) |
| Sri Lanka (`LKA`) | tipos district | 25 | 9 | agrupado (seção 1) |
| Suriname (`SUR`) | tipos district | 10 | 9 | mantido: distritos; Paramaribo é fundida |
| Suíça (`CHE`) | tipos canton | 26 | 25 | mantido: 26 cantões (estados da federação); Basileia-Cidade é fundida |
| São Cristóvão e Nevis (`KNA`) | tipos parish | 14 | 2 | agrupado (seção 1) |
| São Vicente e Granadinas (`VCT`) | tipos parish | 6 | 1 | uma província (seção 2) |
| Sérvia (`SRB`) | tipos district | 25 | 24 | mantido: distritos (okrugs); Belgrado é fundida |
| Taiwan (`TWN`) | tipos municip | 21 | 17 | mantido: condados e municípios especiais; Taipé e as 3 cidades provinciais são fundidas; os demais municípios especiais absorveram condados rurais |
| Timor-Leste (`TLS`) | tipos district | 13 | 13 | mantido: 13 municípios, primeiro nível oficial |
| Ucrânia (`UKR`) | tipos municip | 25 | 24 | mantido: regiões (oblasts); Kiev (cidade) é fundida |
| Uganda (`UGA`) | 112 unidades. mediana 1.663 km²; tipos district | 112 | 4 | agrupado (seção 1) |
| Venezuela (`VEN`) | tipos district | 26 | 25 | mantido: estados; o Distrito Capital é fundido |
| Vietnã (`VNM`) | 63 unidades. mediana 4.593 km²; tipos municip | 63 | 58 | mantido: províncias; os 5 municípios centrais são fundidos (o NE é anterior à fusão de 2025 em 34 províncias) |

## 5. Províncias por país alterado

| País | Antes | Depois |
| --- | ---: | ---: |
| Angola (`AGO`) | 18 | 17 |
| Anguilla (`AIA`) | 15 | 1 |
| Åland (`ALD`) | 11 | 1 |
| Andorra (`AND`) | 7 | 1 |
| Argentina (`ARG`) | 24 | 23 |
| Armênia (`ARM`) | 11 | 10 |
| Samoa Americana (`ASM`) | 5 | 1 |
| Antígua e Barbuda (`ATG`) | 8 | 2 |
| Austrália (`AUS`) | 11 | 10 |
| Áustria (`AUT`) | 9 | 8 |
| Azerbaijão (`AZE`) | 78 | 10 |
| Burundi (`BDI`) | 17 | 16 |
| Bélgica (`BEL`) | 11 | 10 |
| Benin (`BEN`) | 12 | 11 |
| Bulgária (`BGR`) | 28 | 27 |
| Bahamas (`BHS`) | 30 | 29 |
| Ilha Baixo Novo (`BJN`) | 0 | 1 |
| Bielorrússia (`BLR`) | 7 | 6 |
| Bermudas (`BMU`) | 11 | 1 |
| Brasil (`BRA`) | 27 | 26 |
| Barbados (`BRB`) | 11 | 1 |
| Ilha Brasileira (`BRI`) | 0 | 1 |
| Bir Tawil (`BRT`) | 0 | 1 |
| Botsuana (`BWA`) | 15 | 9 |
| República Centro-Africana (`CAF`) | 17 | 16 |
| Suíça (`CHE`) | 26 | 25 |
| China (`CHN`) | 32 | 28 |
| Linha Verde (`CNM`) | 0 | 1 |
| República Democrática do Congo (`COD`) | 11 | 10 |
| Colômbia (`COL`) | 34 | 33 |
| Cuba (`CUB`) | 16 | 15 |
| Tchéquia (`CZE`) | 14 | 13 |
| Alemanha (`DEU`) | 16 | 13 |
| Djibuti (`DJI`) | 6 | 5 |
| Dominica (`DMA`) | 10 | 1 |
| República Dominicana (`DOM`) | 32 | 31 |
| Argélia (`DZA`) | 48 | 47 |
| Espanha (`ESP`) | 52 | 17 |
| Etiópia (`ETH`) | 11 | 8 |
| França (`FRA`) | 101 | 18 |
| Reino Unido (`GBR`) | 232 | 12 |
| Geórgia (`GEO`) | 12 | 11 |
| Guiné (`GIN`) | 34 | 33 |
| Gâmbia (`GMB`) | 6 | 5 |
| Guiné-Bissau (`GNB`) | 9 | 8 |
| Granada (`GRD`) | 7 | 1 |
| Hong Kong (`HKG`) | 18 | 1 |
| Croácia (`HRV`) | 21 | 20 |
| Hungria (`HUN`) | 43 | 19 |
| Indonésia (`IDN`) | 33 | 32 |
| Índia (`IND`) | 36 | 34 |
| Irlanda (`IRL`) | 34 | 29 |
| Iraque (`IRQ`) | 18 | 17 |
| Islândia (`ISL`) | 9 | 8 |
| Itália (`ITA`) | 110 | 20 |
| Jamaica (`JAM`) | 14 | 13 |
| Cazaquistão (`KAZ`) | 16 | 14 |
| Quênia (`KEN`) | 8 | 7 |
| Quirguistão (`KGZ`) | 8 | 7 |
| Camboja (`KHM`) | 24 | 23 |
| São Cristóvão e Nevis (`KNA`) | 14 | 2 |
| Coreia do Sul (`KOR`) | 17 | 9 |
| Kosovo (`KOS`) | 30 | 7 |
| Laos (`LAO`) | 17 | 16 |
| Líbano (`LBN`) | 6 | 5 |
| Santa Lúcia (`LCA`) | 11 | 1 |
| Liechtenstein (`LIE`) | 11 | 1 |
| Sri Lanka (`LKA`) | 25 | 9 |
| Letônia (`LVA`) | 119 | 5 |
| Moldávia (`MDA`) | 40 | 5 |
| Maldivas (`MDV`) | 21 | 20 |
| México (`MEX`) | 33 | 32 |
| Macedônia do Norte (`MKD`) | 84 | 8 |
| Mali (`MLI`) | 9 | 8 |
| Malta (`MLT`) | 68 | 3 |
| Mongólia (`MNG`) | 22 | 18 |
| Moçambique (`MOZ`) | 11 | 10 |
| Mauritânia (`MRT`) | 13 | 12 |
| Montserrat (`MSR`) | 3 | 1 |
| Maurício (`MUS`) | 16 | 10 |
| Malásia (`MYS`) | 16 | 13 |
| Níger (`NER`) | 8 | 7 |
| Nigéria (`NGA`) | 37 | 36 |
| Noruega (`NOR`) | 21 | 20 |
| Nauru (`NRU`) | 14 | 1 |
| Paquistão (`PAK`) | 8 | 7 |
| Peru (`PER`) | 26 | 24 |
| Filipinas (`PHL`) | 118 | 17 |
| Palau (`PLW`) | 16 | 1 |
| Papua-Nova Guiné (`PNG`) | 20 | 19 |
| Coreia do Norte (`PRK`) | 11 | 10 |
| Paraguai (`PRY`) | 18 | 17 |
| Catar (`QAT`) | 7 | 6 |
| Romênia (`ROU`) | 42 | 41 |
| Rússia (`RUS`) | 86 | 83 |
| Ruanda (`RWA`) | 5 | 4 |
| Recife de Masinloc (`SCR`) | 0 | 1 |
| Senegal (`SEN`) | 14 | 13 |
| Ilha Serranilla (`SER`) | 0 | 1 |
| Singapura (`SGP`) | 5 | 1 |
| Ilhas Salomão (`SLB`) | 10 | 9 |
| Serra Leoa (`SLE`) | 4 | 3 |
| San Marino (`SMR`) | 9 | 1 |
| Somália (`SOM`) | 13 | 12 |
| Campo de Gelo Patagônico Sul (`SPI`) | 0 | 1 |
| Sérvia (`SRB`) | 25 | 24 |
| Suriname (`SUR`) | 10 | 9 |
| Eslovênia (`SVN`) | 193 | 12 |
| Seychelles (`SYC`) | 26 | 1 |
| Síria (`SYR`) | 15 | 14 |
| Chade (`TCD`) | 22 | 21 |
| Tailândia (`THA`) | 77 | 76 |
| Tajiquistão (`TJK`) | 5 | 4 |
| Trinidad e Tobago (`TTO`) | 16 | 11 |
| Tunísia (`TUN`) | 23 | 22 |
| Taiwan (`TWN`) | 21 | 17 |
| Tanzânia (`TZA`) | 30 | 29 |
| Uganda (`UGA`) | 112 | 4 |
| Ucrânia (`UKR`) | 25 | 24 |
| Uruguai (`URY`) | 19 | 18 |
| Estados Unidos (`USA`) | 51 | 50 |
| Uzbequistão (`UZB`) | 14 | 13 |
| São Vicente e Granadinas (`VCT`) | 6 | 1 |
| Venezuela (`VEN`) | 26 | 25 |
| Vietnã (`VNM`) | 63 | 58 |
| Iêmen (`YEM`) | 21 | 20 |
| Zimbábue (`ZWE`) | 10 | 8 |

## 6. Partes sem admin-1

Pixels do admin-0 sem feição admin-1, levados à província mais próxima do mesmo país:

- Filipinas (`PHL`): 8 pixel(s)
- Ilhas Menores Distantes dos Estados Unidos (`UMI`): 1 pixel(s)

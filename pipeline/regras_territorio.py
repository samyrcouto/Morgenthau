"""Regras explícitas do território do Morgenthau (usadas por `pipeline/natural_earth.py`).

Tudo o que muda o admin-1 do Natural Earth está aqui, com a justificativa ao lado:
- equivalência de províncias a estados (dissolver municípios, departamentos e províncias em regiões);
- territórios minúsculos que viram uma província só;
- cidades que não têm província própria (são fundidas à vizinha);
- traduções para o português do Brasil (tipos de província, de país, de rótulo e notas de áreas disputadas).

`docs/TERRITORIO.md` é gerado a partir destas tabelas por `natural_earth.py`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Grupo:
    chave: str  # o id da província fica "<ADM0_A3>-<chave>"
    nome: str  # nome em português
    tipo: str  # tipo em português
    tipo_en: str  # tipo original/equivalente em inglês
    iso: str | None = None  # código ISO 3166-2, quando existe


# ---------------------------------------------------------------------------------------------------------------
# Tradução dos tipos (type_en do admin-1, TYPE do admin-0, featurecla dos rótulos)

TIPOS_PROVINCIA = {
    "Province": "Província", "District": "Distrito", "Region": "Região", "State": "Estado", "County": "Condado",
    "Department": "Departamento", "Departamento": "Departamento", "Commune|Municipality": "Município",
    "Municipality": "Município", "Prefecture": "Prefeitura", "Préfecture": "Prefeitura",
    "Metropolitan department": "Departamento metropolitano", "Statistical Region": "Região estatística",
    "Governorate": "Governadoria", "Parish": "Paróquia", "Unitary Authority": "Autoridade unitária",
    "Autonomous Community": "Comunidade autônoma", "Canton": "Cantão", "Metropolitan Borough": "Distrito metropolitano",
    "Highly Urbanized City": "Cidade altamente urbanizada", "City": "Cidade", "Autonomous Province": "Província autônoma",
    "London Borough": "Distrito de Londres", "Administrative County": "Condado administrativo",
    "Unitary District": "Distrito unitário", "Division": "Divisão", "Urban county": "Cidade com direitos de condado",
    "Municipality|Governarate": "Município (shabiyah)", "Unitary Authority (wales)": "Autoridade unitária (País de Gales)",
    "Republic": "República", "Atoll": "Atol", "Territory": "Território", "Voivodeship|Province": "Voivodia",
    "District|Regencies": "Município", "Administrative State": "Estado regional", "Quarter": "Quarteirão (quarter)",
    "Regional Council": "Conselho regional", "Administrative Zone": "Zona administrativa",
    "Union Territory": "Território da União", "Emirate": "Emirado", "Special Municipality": "Município especial",
    "Republican City": "Cidade republicana", "Autonomous Region": "Região autônoma", "Autonomous region": "Região autônoma",
    "Automonous Region": "Região autônoma", "Metropolitan City": "Cidade metropolitana",
    "Unitary Single-Tier County": "Condado unitário", "Federal District": "Distrito federal",
    "Overseas department": "Departamento ultramarino", "Commissiary": "Comissariado",
    "Independent Component City": "Cidade componente independente", "Unitary District (city)": "Distrito unitário (cidade)",
    "Dependency": "Dependência", "Intendancy": "Intendência", "Autonomous Republic": "República autônoma",
    "Capital District": "Distrito capital", "Captial District": "Distrito capital", "Capital": "Capital",
    "Indigenous Territory": "Território indígena", "Independent City": "Cidade independente",
    "Provincial City": "Cidade provincial", "Federal City": "Cidade federal", "Federal Territory": "Território federal",
    "Town": "Vila", "London Borough (royal)": "Distrito real de Londres", "Autonomous City": "Cidade autônoma",
    "London Borough (city)": "Distrito de Londres (cidade)", "Centrally Administered Area": "Área de administração central",
    "National Capital Area": "Área da capital nacional", "Economic Prefecture": "Prefeitura econômica",
    "City|Municipality|Thanh Pho": "Município (cidade central)", "Urban Prefecture": "Prefeitura urbana",
    "Commune": "Comuna", "Neutral City": "Cidade neutra", "Territorial Unit": "Unidade territorial",
    "Autonomous Territory": "Território autônomo", "Municipality|Prefecture": "Prefeitura municipal",
    "Autonomous Commune": "Comuna autônoma", "National Territory": "Território nacional",
    "Capital Region": "Região da capital", "Special district": "Distrito especial", "Special region": "Região especial",
    "Autonomous Sector": "Setor autônomo", "Metropolis": "Metrópole", "Circuit": "Circuito",
    "Principality": "Principado", "Independent Town": "Vila independente",
    "Autonomous Monastic State": "Estado monástico autônomo", "Federal Dependency": "Dependências federais",
    "National District": "Distrito nacional", "Island Area": "Área insular",
    "Special Island Authority": "Autoridade insular especial", "Capital Territory": "Território da capital",
    "City Corporation": "Corporação municipal", "Kingdom": "Reino", "Capital Metropolitan City": "Cidade metropolitana capital",
    "Special self-governing city": "Cidade autônoma especial", "Special City": "Cidade especial",
    "Capital City": "Cidade capital", "Township": "Município (township)", "Independent Municipality": "Município independente",
}

TIPOS_PAIS = {
    "Sovereign country": "País soberano", "Country": "País", "Dependency": "Dependência",
    "Indeterminate": "Território indeterminado", "Disputed": "Território disputado", "Sovereignty": "Soberania",
    "Lease": "Território arrendado",
}

TIPOS_ROTULO = {
    "island": "Ilha", "Island": "Ilha", "cape": "Cabo", "waterfall": "Cachoeira", "pole": "Polo", "plain": "Planície",
    "Plain": "Planície", "island group": "Arquipélago", "Island group": "Arquipélago", "Range/mtn": "Cordilheira",
    "Plateau": "Planalto", "Desert": "Deserto", "Pen/cape": "Península ou cabo", "Geoarea": "Região geográfica",
    "Coast": "Costa", "Delta": "Delta", "Peninsula": "Península", "Basin": "Bacia", "Continent": "Continente",
    "Valley": "Vale", "Lowland": "Baixada", "Tundra": "Tundra", "Isthmus": "Istmo", "Wetlands": "Áreas úmidas",
    "Gorge": "Desfiladeiro", "Foothills": "Contrafortes", "Lake": "Lago", "Depression": "Depressão",
    "Dragons-be-here": "Terra incógnita", "sea": "Mar", "gulf": "Golfo", "bay": "Baía", "strait": "Estreito",
    "sound": "Braço de mar", "channel": "Canal", "generic": "Águas", "lagoon": "Laguna", "fjord": "Fiorde",
    "ocean": "Oceano", "river": "Rio", "reef": "Recife", "inlet": "Enseada",
}

# ---------------------------------------------------------------------------------------------------------------
# 1) Equivalência a estados: países cujo admin-1 do Natural Earth é um nível abaixo do "estado/região".
#    Cada função recebe o registro admin-1 e devolve o Grupo, ou None para deixar a unidade como está
#    (por exemplo, uma cidade que a regra das cidades vai fundir depois).


def _tab(tabela: dict[str, tuple], tipo: str, tipo_en: str, chave_iso: bool = False):
    def g(valor: str) -> Grupo:
        if valor not in tabela:
            raise KeyError(valor)
        item = tabela[valor]
        chave, nome = item[0], item[1]
        iso = item[2] if len(item) > 2 else None
        t, te = (item[3], item[4]) if len(item) > 4 else (tipo, tipo_en)
        return Grupo(chave, nome, t, te, iso)
    return g


_FRA = {
    "FR-ARA": ("auvergne-rhone-alpes", "Auvergne-Ródano-Alpes", "FR-ARA"),
    "FR-BFC": ("bourgogne-franche-comte", "Borgonha-Franco-Condado", "FR-BFC"),
    "FR-BRE": ("bretagne", "Bretanha", "FR-BRE"),
    "FR-CVL": ("centre-val-de-loire", "Centro-Vale do Loire", "FR-CVL"),
    "FR-COR": ("corse", "Córsega", "FR-20R", "Coletividade territorial", "Territorial collectivity"),
    "FR-GES": ("grand-est", "Grande Leste", "FR-GES"),
    "FR-HDF": ("hauts-de-france", "Altos da França", "FR-HDF"),
    "FR-IDF": ("ile-de-france", "Île-de-France", "FR-IDF"),
    "FR-NOR": ("normandie", "Normandia", "FR-NOR"),
    "FR-NAQ": ("nouvelle-aquitaine", "Nova Aquitânia", "FR-NAQ"),
    "FR-OCC": ("occitanie", "Occitânia", "FR-OCC"),
    "FR-PDL": ("pays-de-la-loire", "País do Loire", "FR-PDL"),
    "FR-PAC": ("provence-alpes-cote-dazur", "Provença-Alpes-Costa Azul", "FR-PAC"),
    "FR-GUA": ("guadeloupe", "Guadalupe", "FR-971", "Região ultramarina", "Overseas region"),
    "FR-MTQ": ("martinique", "Martinica", "FR-972", "Região ultramarina", "Overseas region"),
    "FR-GUF": ("guyane", "Guiana Francesa", "FR-973", "Região ultramarina", "Overseas region"),
    "FR-LRE": ("la-reunion", "Reunião", "FR-974", "Região ultramarina", "Overseas region"),
    "FR-MAY": ("mayotte", "Mayotte", "FR-976", "Região ultramarina", "Overseas region"),
}
_ITA = {
    "IT-21": ("piemonte", "Piemonte", "IT-21"), "IT-23": ("valle-daosta", "Vale de Aosta", "IT-23", "Região autônoma", "Autonomous region"),
    "IT-25": ("lombardia", "Lombardia", "IT-25"),
    "IT-32": ("trentino-alto-adige", "Trentino-Alto Ádige", "IT-32", "Região autônoma", "Autonomous region"),
    "IT-34": ("veneto", "Vêneto", "IT-34"),
    "IT-36": ("friuli-venezia-giulia", "Friul-Veneza Júlia", "IT-36", "Região autônoma", "Autonomous region"),
    "IT-42": ("liguria", "Ligúria", "IT-42"), "IT-45": ("emilia-romagna", "Emília-Romanha", "IT-45"),
    "IT-52": ("toscana", "Toscana", "IT-52"), "IT-55": ("umbria", "Úmbria", "IT-55"), "IT-57": ("marche", "Marcas", "IT-57"),
    "IT-62": ("lazio", "Lácio", "IT-62"), "IT-65": ("abruzzo", "Abruzzo", "IT-65"), "IT-67": ("molise", "Molise", "IT-67"),
    "IT-72": ("campania", "Campânia", "IT-72"), "IT-75": ("puglia", "Apúlia", "IT-75"),
    "IT-77": ("basilicata", "Basilicata", "IT-77"), "IT-78": ("calabria", "Calábria", "IT-78"),
    "IT-82": ("sicilia", "Sicília", "IT-82", "Região autônoma", "Autonomous region"),
    "IT-88": ("sardegna", "Sardenha", "IT-88", "Região autônoma", "Autonomous region"),
}
_ESP = {
    "Andalucía": ("andalucia", "Andaluzia", "ES-AN"), "Aragón": ("aragon", "Aragão", "ES-AR"),
    "Asturias": ("asturias", "Astúrias", "ES-AS"), "Canary Is.": ("canarias", "Canárias", "ES-CN"),
    "Cantabria": ("cantabria", "Cantábria", "ES-CB"), "Castilla y León": ("castilla-y-leon", "Castela e Leão", "ES-CL"),
    "Castilla-La Mancha": ("castilla-la-mancha", "Castela-Mancha", "ES-CM"), "Cataluña": ("cataluna", "Catalunha", "ES-CT"),
    "Ceuta": ("ceuta", "Ceuta", "ES-CE", "Cidade autônoma", "Autonomous city"),
    "Melilla": ("melilla", "Melilla", "ES-ML", "Cidade autônoma", "Autonomous city"),
    "Extremadura": ("extremadura", "Estremadura", "ES-EX"), "Foral de Navarra": ("navarra", "Navarra", "ES-NC"),
    "Galicia": ("galicia", "Galícia", "ES-GA"), "Islas Baleares": ("baleares", "Ilhas Baleares", "ES-IB"),
    "La Rioja": ("la-rioja", "La Rioja", "ES-RI"), "Madrid": ("madrid", "Comunidade de Madrid", "ES-MD"),
    "Murcia": ("murcia", "Região de Múrcia", "ES-MC"), "País Vasco": ("pais-vasco", "País Basco", "ES-PV"),
    "Valenciana": ("valenciana", "Comunidade Valenciana", "ES-VC"),
}
_GBR_INGLATERRA = {
    "North East": ("north-east", "Nordeste da Inglaterra"), "North West": ("north-west", "Noroeste da Inglaterra"),
    "Yorkshire and the Humber": ("yorkshire-humber", "Yorkshire e Humber"),
    "East Midlands": ("east-midlands", "Midlands Orientais"), "West Midlands": ("west-midlands", "Midlands Ocidentais"),
    "East": ("east-of-england", "Leste da Inglaterra"), "Greater London": ("london", "Londres"),
    "South East": ("south-east", "Sudeste da Inglaterra"), "South West": ("south-west", "Sudoeste da Inglaterra"),
}
_GBR_NACOES = {
    "Scotland": Grupo("scotland", "Escócia", "País constituinte", "Constituent country", "GB-SCT"),
    "Wales": Grupo("wales", "País de Gales", "País constituinte", "Constituent country", "GB-WLS"),
    "Northern Ireland": Grupo("northern-ireland", "Irlanda do Norte", "País constituinte", "Constituent country", "GB-NIR"),
}
_SVN = {r: (re.sub(r"[^a-z]+", "-", r.lower().translate(str.maketrans("šžč", "szc"))).strip("-"), r) for r in (
    "Gorenjska", "Goriška", "Jugovzhodna Slovenija", "Koroška", "Notranjsko-kraška", "Obalno-kraška", "Osrednjeslovenska",
    "Podravska", "Pomurska", "Savinjska", "Spodnjeposavska", "Zasavska")}
_LVA = {"Kurzeme": ("kurzeme", "Curlândia"), "Latgale": ("latgale", "Latgália"), "Riga": ("riga", "Região de Riga"),
        "Vidzeme": ("vidzeme", "Vidzeme"), "Zemgale": ("zemgale", "Semigália")}
_MKD = {"Vardar": ("vardar", "Vardar"), "Eastern": ("east", "Leste"), "Southwestern": ("southwest", "Sudoeste"),
        "Southeastern": ("southeast", "Sudeste"), "Pelagonia": ("pelagonia", "Pelagônia"), "Polog": ("polog", "Polog"),
        "Northeastern": ("northeast", "Nordeste"), "Skopje": ("skopje", "Skopje"), "Greater Skopje": ("skopje", "Skopje")}
# Municípios da Macedônia do Norte sem região no NE (conferido no Escritório de Estatística do país).
_MKD_SEM_REGIAO = {
    "MKD-2993": "Southeastern", "MKD-2998": "Southeastern", "MKD-2997": "Southeastern", "MKD-2963": "Polog",
    "MKD-2957": "Polog", "MKD-2958": "Polog", "MKD-2959": "Polog", "MKD-2910": "Northeastern",
    "MKD-2956": "Southwestern", "MKD-2953": "Southwestern", "MKD-2902": "Southwestern", "MKD-2945": "Pelagonia",
    "MKD-2907": "Vardar", "MKD-2901": "Skopje", "MKD-2924": "Eastern",
}
_MLT = {"Gozo": ("gozo", "Gozo"), "Malta Majjistral": ("majjistral", "Malta Majjistral"),
        "Malta Xlokk": ("xlokk", "Malta Xlokk")}
_PHL = {
    "PH-00": ("ncr", "Região da Capital Nacional (Metro Manila)", "PH-00"),
    "PH-15": ("car", "Região Administrativa da Cordilheira", "PH-15"), "PH-01": ("ilocos", "Ilocos", "PH-01"),
    "PH-02": ("cagayan-valley", "Vale do Cagayan", "PH-02"), "PH-03": ("central-luzon", "Luzon Central", "PH-03"),
    "PH-40": ("calabarzon", "Calabarzon", "PH-40"), "PH-41": ("mimaropa", "Mimaropa", "PH-41"),
    "PH-05": ("bicol", "Bicol", "PH-05"), "PH-06": ("western-visayas", "Visayas Ocidentais", "PH-06"),
    "PH-07": ("central-visayas", "Visayas Centrais", "PH-07"), "PH-08": ("eastern-visayas", "Visayas Orientais", "PH-08"),
    "PH-09": ("zamboanga", "Península de Zamboanga", "PH-09"), "PH-10": ("northern-mindanao", "Mindanao do Norte", "PH-10"),
    "PH-11": ("davao", "Davao", "PH-11"), "PH-12": ("soccsksargen", "Soccsksargen", "PH-12"),
    "PH-13": ("caraga", "Caraga", "PH-13"),
    "PH-14": ("bangsamoro", "Bangsamoro", "PH-14", "Região autônoma", "Autonomous region"),
}
_AZE = {
    "AZ-01": ("absheron", "Absheron"), "AZ-02": ("ganja-gazakh", "Ganja-Gazakh"), "AZ-03": ("shaki-zaqatala", "Shaki-Zaqatala"),
    "AZ-04": ("lankaran", "Lankaran"), "AZ-05": ("guba-khachmaz", "Guba-Khachmaz"), "AZ-06": ("aran", "Aran"),
    "AZ-07": ("yukhari-garabakh", "Alto Karabakh"), "AZ-08": ("kalbajar-lachin", "Kalbajar-Lachin"),
    "AZ-09": ("daghlig-shirvan", "Shirvan Montanhoso"),
    "AZ-10": ("nakhchivan", "Naquichevão", "AZ-NX", "República autônoma", "Autonomous republic"),
}
_KOS = {"Pristina": ("pristina", "Pristina"), "Prizren": ("prizren", "Prizren"), "Peć": ("peja", "Peja"),
        "Đakovica": ("gjakova", "Gjakova"), "Kosovska Mitrovica": ("mitrovica", "Mitrovica"),
        "Gnjilane": ("gjilan", "Gjilan"), "Uroševac": ("ferizaj", "Ferizaj")}
_LKA = {"LK-1": ("western", "Província Ocidental", "LK-1"), "LK-2": ("central", "Província Central", "LK-2"),
        "LK-3": ("southern", "Província Meridional", "LK-3"), "LK-4": ("northern", "Província Setentrional", "LK-4"),
        "LK-5": ("eastern", "Província Oriental", "LK-5"), "LK-6": ("north-western", "Província do Noroeste", "LK-6"),
        "LK-7": ("north-central", "Província do Centro-Norte", "LK-7"), "LK-8": ("uva", "Uva", "LK-8"),
        "LK-9": ("sabaragamuwa", "Sabaragamuwa", "LK-9")}
_UGA = {"Central": ("central", "Região Central", "UG-C"), "Eastern": ("eastern", "Região Leste", "UG-E"),
        "Northern": ("northern", "Região Norte", "UG-N"), "Western": ("western", "Região Oeste", "UG-W")}
_MDA_REGIAO = {"nord": ("nord", "Norte"), "centru": ("centru", "Centro"), "sud": ("sud", "Sul"),
               "gagauzia": ("gagauzia", "Gagaúzia", "MD-GA", "Unidade territorial autônoma", "Autonomous territorial unit"),
               "transnistria": ("transnistria", "Transnístria", "MD-SN", "Unidade territorial da margem esquerda do Dniester",
                                "Territorial unit of the left bank of the Dniester")}
# Distritos da Moldávia → regiões de desenvolvimento (Lei 438/2006). Chișinău, Bălți e Bender ficam de fora:
# são cidades e a regra das cidades as funde à vizinha.
_MDA = {**{c: "nord" for c in ("MDA-1613", "MDA-1615", "MDA-1617", "MDA-1621", "MDA-1620", "MDA-1616", "MDA-1614",
                               "MDA-1653", "MDA-1619", "MDA-1622", "MDA-1635")},
        **{c: "centru" for c in ("MDA-1623", "MDA-1642", "MDA-1639", "MDA-1634", "MDA-1647", "MDA-1629", "MDA-1643",
                                 "MDA-1648", "MDA-1646", "MDA-1644", "MDA-1640", "MDA-1632")},
        **{c: "sud" for c in ("MDA-1641", "MDA-1631", "MDA-1624", "MDA-1651", "MDA-1649", "MDA-1633", "MDA-1630",
                              "MDA-1625")},
        "MDA-1626": "gagauzia",
        **{c: "transnistria" for c in ("MDA-1652", "MDA-1645", "MDA-1628", "MDA-1637", "MDA-1638")}}


def _gbr(r) -> Grupo:
    nacao = r.get("geonunit") or ("Northern Ireland" if r.get("region") == "Northern Ireland" else "")
    if nacao in _GBR_NACOES:
        return _GBR_NACOES[nacao]
    if nacao != "England":
        raise KeyError(f"GBR sem nação: {r['adm1_code']} {r.get('region')}")
    chave, nome = _GBR_INGLATERRA[r["region"]]
    return Grupo(chave, nome, "Região da Inglaterra", "Region of England")


def _mkd(r) -> Grupo:
    reg = r.get("region") or _MKD_SEM_REGIAO[r["adm1_code"]]
    chave, nome = _MKD[reg]
    return Grupo(chave, nome, "Região estatística", "Statistical region")


def _mda(r) -> Grupo | None:
    reg = _MDA.get(r["adm1_code"])
    if reg is None:
        return None
    return _tab(_MDA_REGIAO, "Região de desenvolvimento", "Development region")(reg)


# país → (função registro → Grupo|None, justificativa)
DISSOLVER = {
    "FRA": (lambda r: _tab(_FRA, "Região", "Region")(r["region_cod"].strip()),
            "O admin-1 do NE são os 101 departamentos; o nível equivalente a estado são as 13 regiões metropolitanas "
            "e as 5 ultramarinas (campo region/region_cod do NE)."),
    "ITA": (lambda r: _tab(_ITA, "Região", "Region")(r["region_cod"].strip()),
            "O admin-1 do NE são as 110 províncias; o nível equivalente a estado são as 20 regiões (region_cod)."),
    "ESP": (lambda r: _tab(_ESP, "Comunidade autônoma", "Autonomous community")(r["region"].strip()),
            "O admin-1 do NE são as 50 províncias e as 2 cidades autônomas; o nível equivalente a estado são as 17 "
            "comunidades autônomas (campo region). Ceuta e Melilla seguem a regra das cidades."),
    "GBR": (_gbr, "O admin-1 do NE são 232 condados, autoridades unitárias e boroughs; o nível equivalente são as 9 "
                  "regiões da Inglaterra (campo region) e as nações Escócia, País de Gales e Irlanda do Norte (geonunit)."),
    "SVN": (lambda r: _tab(_SVN, "Região estatística", "Statistical region")(r["region"].strip()),
            "O admin-1 do NE são 193 municípios (mediana de 75 km²); o nível equivalente são as 12 regiões "
            "estatísticas (campo region)."),
    "LVA": (lambda r: _tab(_LVA, "Região de planejamento", "Planning region")(r["region"].strip()),
            "O admin-1 do NE são 119 municípios (mediana de 373 km²); o nível equivalente são as 5 regiões de "
            "planejamento (campo region)."),
    "MKD": (_mkd, "O admin-1 do NE são 84 municípios (mediana de 229 km²); o nível equivalente são as 8 regiões "
                  "estatísticas (campo region; 15 municípios sem region foram atribuídos por tabela)."),
    "MLT": (lambda r: _tab(_MLT, "Região", "Region")(r["region"].strip()),
            "O admin-1 do NE são 68 conselhos locais (mediana de 3 km²); agrupados nas regiões do campo region do NE "
            "(Gozo, Malta Majjistral, Malta Xlokk)."),
    "PHL": (lambda r: _tab(_PHL, "Região", "Region")(r["region_cod"].strip()),
            "O admin-1 do NE são 81 províncias e 37 cidades independentes; o nível equivalente são as 17 regiões "
            "(region_cod = ISO 3166-2:PH). ARMM aparece como Bangsamoro, que a substituiu em 2019."),
    "AZE": (lambda r: _tab(_AZE, "Região econômica", "Economic region")(r["region_cod"].strip()),
            "O admin-1 do NE são 78 distritos e cidades (mediana de 1.114 km²); agrupados nas 10 regiões econômicas do "
            "campo region_cod (divisão anterior à reforma de 2021)."),
    "KOS": (lambda r: _tab(_KOS, "Distrito", "District")(r["region"].strip()),
            "O admin-1 do NE são 30 municípios (mediana de 348 km²); agrupados nos 7 distritos (campo region)."),
    "LKA": (lambda r: _tab(_LKA, "Província", "Province")(r["region_cod"].strip()),
            "O admin-1 do NE são os 25 distritos; o primeiro nível do Sri Lanka são as 9 províncias, com conselho "
            "provincial (region_cod = ISO 3166-2:LK)."),
    "UGA": (lambda r: _tab(_UGA, "Região", "Region")(r["region"].strip()),
            "O admin-1 do NE são 112 distritos (mediana de 1.663 km²); agrupados nas 4 regiões (campo region; "
            "ISO 3166-2:UG)."),
    "MDA": (_mda, "O admin-1 do NE são 35 distritos e 3 cidades (mediana de 801 km²); agrupados nas regiões de "
                  "desenvolvimento Norte, Centro e Sul, na Gagaúzia e na Transnístria (tabela por código)."),
    "KNA": (lambda r: Grupo("nevis", "Névis", "Ilha", "Island") if r.get("region") == "Nevis"
            else Grupo("saint-kitts", "São Cristóvão", "Ilha", "Island"),
            "14 paróquias de poucos km²; agrupadas nas duas ilhas (campo region), já que Névis tem governo próprio."),
    "ATG": (lambda r: Grupo("barbuda", "Barbuda", "Ilha", "Island") if r["adm1_code"] == "ATG-5091"
            else Grupo("antigua", "Antígua", "Ilha", "Island"),
            "6 paróquias de Antígua (mediana de 44 km²) viram uma província; Barbuda, com conselho próprio, fica "
            "separada; a rocha de Redonda vai com Antígua."),
}

# 2) Territórios minúsculos: o admin-1 é da escala de poucos pixels; o país inteiro vira uma província.
UNIFICAR = {
    "SGP": "cidade-Estado", "MCO": "cidade-Estado", "VAT": "cidade-Estado", "HKG": "cidade (região administrativa especial)",
    "MAC": "cidade (região administrativa especial)", "SMR": "microestado (9 castelli de 7 km² em média)",
    "LIE": "microestado (11 municípios de 8 km² em média)", "AND": "microestado (7 paróquias)",
    "AIA": "ilha de 87 km² com 15 distritos", "BMU": "ilha de 62 km² com 11 paróquias e municípios",
    "BRB": "ilha de 444 km² com 11 paróquias", "DMA": "ilha de 730 km² com 10 paróquias",
    "GRD": "ilha de 347 km² com 6 paróquias e uma dependência", "LCA": "ilha de 605 km² com 11 quarters",
    "VCT": "ilhas somando 368 km² com 6 paróquias", "MSR": "ilha de 100 km² com 3 paróquias",
    "NRU": "ilha de 21 km² com 14 distritos", "PLW": "ilhas somando 492 km² com 16 estados de 30 km² em média",
    "SYC": "ilhas somando 436 km² com 26 distritos de 7 km² em média", "ALD": "arquipélago autônomo de 942 km² com 12 municípios",
    "ASM": "ilhas somando 180 km² com 5 distritos",
}

# ---------------------------------------------------------------------------------------------------------------
# 3) Cidades não têm província própria. Uma unidade admin-1 (que não foi agrupada) é cidade se o seu type_en
#    estiver em CIDADE_TIPOS ou se o código estiver em CIDADES_INCLUIR; CIDADES_EXCLUIR corrige tipos errados.

CIDADE_TIPOS = {
    "city", "capital district", "captial district", "federal district", "national district", "capital territory",
    "capital city", "capital", "capital metropolitan city", "capital region", "metropolitan city", "special city",
    "special self-governing city", "independent city", "autonomous city", "federal city", "provincial city",
    "city|municipality|thanh pho", "municipality|prefecture", "urban county", "neutral city", "autonomous commune",
    "town", "township", "special district", "federal territory", "national capital area",
}
CIDADES_INCLUIR = {
    # cidades com tipo genérico no NE (município, província, estado, região...)
    "CHN-1155": "Pequim (município)", "CHN-1816": "Tianjin (município)", "CHN-1819": "Xangai (município)",
    "CHN-1154": "Chongqing (município)", "DEU-1599": "Berlim (cidade-estado)", "DEU-1578": "Hamburgo (cidade-estado)",
    "DEU-1575": "Bremen (cidade-estado, duas partes)", "AUT-2331": "Viena (cidade-estado)",
    "CZE-1595": "Praga", "CHE-3425": "Basileia-Cidade (cantão urbano de 37 km²)", "VNM-462": "Hanói (município)",
    "VNM-4600": "Haiphong (município)", "VNM-499": "Cần Thơ (município)", "KHM-1789": "Phnom Penh",
    "LAO-3283": "Prefeitura de Vientiane", "MNG-3331": "Ulaanbaatar", "MNG-3324": "Orkhon (cidade de Erdenet)",
    "MNG-3328": "Darkhan-Uul (cidade de Darkhan)", "MNG-3330": "Govisümber (cidade de Choir)",
    "UKR-4826": "Kiev (cidade)", "BLR-4825": "Minsk (cidade)", "TWN-1166": "Taipé (cidade)",
    "IND-2428": "Délhi (território da capital)", "IND-2427": "Chandigarh (cidade)", "THA-416": "Bangkok",
    "AUS-2653": "Território da Capital Australiana (Camberra)", "NGA-3470": "Território da Capital Federal (Abuja)",
    "ETH-3133": "Adis Abeba", "ETH-3135": "Dire Dawa", "ETH-3136": "Harari (cidade de Harar)",
    "PER-3505": "Callao", "IRL-5575": "Dublin (cidade)", "NOR-921": "Oslo",
    # unidades minúsculas que são a área urbana de uma capital (área < 0,15 × mediana do país e < 5.000 km²)
    "RWA-3495": "Kigali", "QAT-1099": "Doha", "BDI-3364": "Bujumbura", "URY-21": "Montevidéu", "TUN-108": "Túnis",
    "ISL-5131": "Reykjavík", "SUR-72": "Paramaribo", "SLE-761": "Área Ocidental (Freetown)",
    "PNG-1254": "Distrito da Capital Nacional (Port Moresby)", "SLB-5130": "Honiara", "MOZ-5854": "Maputo (cidade)",
    "SOM-2407": "Banaadir (Mogadíscio)", "GNB-769": "Bissau", "KGZ-1115": "Bishkek", "MRT-2787": "Nouakchott",
    "MLI-2792": "Bamako", "LBN-3024": "Beirute", "GIN-5630": "Conacri", "BEN-2175": "Littoral (Cotonou)",
    "BGR-2243": "Sófia (cidade)", "YEM-3498": "Sanaã (cidade)", "SYR-4843": "Damasco", "TZA-3378": "Dar es Salaam",
    "CUB-1428": "Havana", "AGO-1880": "Luanda", "DZA-2195": "Argel", "UZB-4828": "Tashkent (cidade)",
    "SEN-759": "Dakar", "IRQ-3063": "Bagdá", "JAM-1377": "Kingston",
}
CIDADES_EXCLUIR = {
    "ARG-1295": "província de Buenos Aires (o NE marca como Federal District por engano)",
    "KOR-2506": "Jeolla do Sul é província (tipo errado no NE)",
    "KOR-2509": "Gyeongsang do Norte é província (tipo errado no NE)",
    "KEN-889": "província Oriental (tipo errado no NE)",
    "MDV-5243": "Addu é o atol inteiro (Seenu), não só a cidade",
    "ISL-704": "Suðurnes é região (tipo errado no NE)",
}

# Países em que a checagem (> 30 unidades com mediana < 5.000 km², ou tipos municipais/distritais/paroquiais)
# acusou algo, mas o admin-1 do NE já é o primeiro nível equivalente a estado.
MANTIDOS = {
    "ARG": "províncias; só a Cidade Autônoma de Buenos Aires é fundida",
    "BHS": "30 distritos insulares, o primeiro nível oficial (ilhas distantes entre si)",
    "BIH": "cantões da Federação e regiões da República Srpska, unidades com governo próprio",
    "BLR": "regiões (voblasts); Minsk (cidade) é fundida",
    "BRA": "26 estados; o Distrito Federal é fundido a Goiás",
    "LAO": "províncias; a Prefeitura de Vientiane é fundida",
    "BLZ": "6 distritos, primeiro nível oficial", "BRN": "4 distritos, primeiro nível oficial",
    "BTN": "20 dzongkhags, primeiro nível oficial", "BWA": "distritos; cidades e vilas são fundidas",
    "CAF": "prefeituras; Bangui é fundida", "CHE": "26 cantões (estados da federação); Basileia-Cidade é fundida",
    "CHN": "províncias e regiões autônomas; os 4 municípios são fundidos", "COL": "departamentos; Bogotá é fundida",
    "CUB": "províncias; Havana é fundida; Isla de la Juventud é ilha, não cidade", "CYP": "5 distritos",
    "DOM": "31 províncias, o primeiro nível oficial (não há regiões com governo); o Distrito Nacional é fundido",
    "EST": "15 condados (Saare vem com tipo errado de município)", "HUN": "19 condados; as 23 cidades com direitos de "
    "condado e Budapeste são fundidas", "IDN": "províncias; Jacarta é fundida", "IRL": "condados; as cidades são fundidas",
    "ISR": "6 distritos", "JAM": "14 paróquias, primeiro nível oficial; Kingston é fundida",
    "KHM": "províncias; Phnom Penh é fundida", "LBY": "22 shabiyat (distritos), primeiro nível oficial",
    "LSO": "10 distritos", "LUX": "3 distritos", "MEX": "estados; a Cidade do México é fundida",
    "MLI": "regiões; Bamako é fundida", "MNE": "21 municípios, o único nível do país (n < 30)",
    "MNG": "aimags; os 4 municípios (Ulaanbaatar, Orkhon, Darkhan-Uul, Govisümber) são fundidos",
    "MRT": "regiões; Nouakchott é fundida", "MUS": "distritos; as cidades são fundidas; Rodrigues e Agaléga ficam",
    "MWI": "28 distritos: as 3 regiões não têm governo e seriam grandes demais", "NER": "regiões; Niamey é fundida",
    "NLD": "12 províncias; Bonaire, Santo Eustáquio e Saba são ilhas, não cidades",
    "NPL": "14 zonas (divisão anterior às 7 províncias de 2015; o NE não traz as províncias)",
    "NZL": "regiões", "PER": "departamentos; Lima (província) e Callao são fundidos", "PRT": "18 distritos e 2 regiões "
    "autônomas, o nível usado no país", "PRY": "departamentos; Assunção é fundida", "QAT": "municípios; Doha é fundida",
    "SPM": "2 comunas insulares", "SRB": "distritos (okrugs); Belgrado é fundida", "SUR": "distritos; Paramaribo é fundida",
    "SWZ": "4 distritos", "TLS": "13 municípios, primeiro nível oficial", "TWN": "condados e municípios especiais; "
    "Taipé e as 3 cidades provinciais são fundidas; os demais municípios especiais absorveram condados rurais",
    "UKR": "regiões (oblasts); Kiev (cidade) é fundida", "USA": "estados; o Distrito de Colúmbia é fundido",
    "VEN": "estados; o Distrito Capital é fundido", "VNM": "províncias; os 5 municípios centrais são fundidos "
    "(o NE é anterior à fusão de 2025 em 34 províncias)",
}

# Nomes de províncias admin-1 errados no NE (detectados pelo gn_name/woe_name).
PROVINCIAS_NOMES = {
    "VNM-451": "Bac Kan", "VNM-461": "Hung Yen", "VNM-497": "Dong Nai", "DOM-1985": "Distrito Nacional",
    "ARG-1302": "La Rioja", "BRA-599": "Distrito Federal",
    # "Coração" é o exônimo antigo de Coração/Khorasan; no Brasil se usa Khorasan.
    "IRN-3246": "Khorasan do Norte", "IRN-3245": "Khorasan Razavi", "IRN-3244": "Khorasan do Sul",
    # nomes descritivos que o name_pt deixou em inglês (ou truncou)
    "ETH-3129": "Nações, Nacionalidades e Povos do Sul", "SLE-762": "Província do Norte", "SLE-790": "Província do Leste",
    "GMB-5512": "Costa Oeste", "TTO-50": "Tobago Leste", "TTO-5090": "Tobago Oeste", "IRL-724": "Tipperary do Norte",
    "IRL-5572": "Tipperary do Sul", "TZA-3337": "Zanzibar Centro-Sul", "TZA-3383": "Zanzibar Norte",
    "TZA-3384": "Zanzibar Urbano-Oeste", "NZL-3399": "Baía de Plenty", "NZL-3401": "Marlborough",
    "TCA-5003": "Caicos do Meio",
}

# ---------------------------------------------------------------------------------------------------------------
# Notas das áreas disputadas (NOTE_BRK) em português.

_NOTAS_FIXAS = {
    "Since 1953 a 2 km buffer north of the military demarcation line, patrolled by North Korea":
        "Desde 1953, faixa de 2 km ao norte da linha de demarcação militar, patrulhada pela Coreia do Norte",
    "Since 1953 a 2 km buffer south of the military demarcation line, patrolled by South Korea":
        "Desde 1953, faixa de 2 km ao sul da linha de demarcação militar, patrulhada pela Coreia do Sul",
    "Since 1953 islands south of maritime Northern Limit Line, patrolled by South Korea including Yeonpyeong, "
    "Baengnyeong, and Daecheong Is.":
        "Desde 1953, ilhas ao sul da Linha Limite do Norte marítima, patrulhadas pela Coreia do Sul, entre elas "
        "Yeonpyeong, Baengnyeong e Daecheong",
    "UN Patrolled Zone in Syria": "Zona patrulhada pela ONU na Síria",
}
_PAISES_EXTRA = {
    "U.K.": "Reino Unido", "U.S.A.": "Estados Unidos", "U.S.A": "Estados Unidos", "UAE": "Emirados Árabes Unidos",
    "Azer.": "Azerbaijão", "the Seychelles": "Seychelles", "Seychelles": "Seychelles", "the Philippines": "Filipinas",
    "the United States": "Estados Unidos", "Tokelau": "Tokelau", "multiple": "vários países",
}


def traduzir_nota(nota: str | None, nomes_paises: dict[str, str]) -> tuple[str | None, bool]:
    """Traduz NOTE_BRK. Devolve (texto, traduzido?). Sem tradução segura, devolve o original e False."""
    if not nota:
        return None, True
    if nota in _NOTAS_FIXAS:
        return _NOTAS_FIXAS[nota], True
    nomes = {**nomes_paises, **_PAISES_EXTRA}

    def lista(txt: str) -> str | None:
        partes = [p.strip() for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", txt) if p.strip()]
        pt = [nomes.get(p) for p in partes]
        if not all(pt):
            return None
        return pt[0] if len(pt) == 1 else ", ".join(pt[:-1]) + " e " + pt[-1]

    # Formas com dois-pontos evitam a concordância do artigo com o nome do país ("pelo Brasil", "pela China").
    regras = [
        (r"admin\.? by (.+) for (.+)", lambda a, b: (lista(a), lista(b)), "administração: {0} ({1})"),
        (r"admin\.? by (.+)", lambda a: (lista(a),), "administração: {0}"),
        (r"claimed by (.+)", lambda a: (lista(a),), "reivindicação: {0}"),
        (r"ceded to (.+) by (.+)", lambda a, b: (lista(b), lista(a)), "cessão: {0} → {1}"),
        (r"leased to (.+) by (.+)", lambda a, b: (lista(b), lista(a)), "arrendamento: {0} → {1}"),
        (r"between (.+)", lambda a: (lista(a),), "disputa entre {0}"),
        (r"self admin\.?", lambda: (), "autoadministrado"),
        (r"under survey", lambda: (), "em demarcação"),
    ]
    saida = []
    for parte in [p.strip() for p in nota.split(";") if p.strip()]:
        for padrao, f, modelo in regras:
            m = re.fullmatch(padrao, parte, flags=re.IGNORECASE)
            if m:
                args = f(*m.groups())
                if any(a is None for a in args):
                    return nota, False
                saida.append(modelo.format(*args))
                break
        else:
            return nota, False
    texto = "; ".join(saida)
    return texto[:1].upper() + texto[1:], True

# ---------------------------------------------------------------------------------------------------------------
# Soberania decidida pelo projeto (sobrepõe SOV_A3/TYPE do Natural Earth): ADM0_A3 → (soberano, TYPE, motivo).
SOBERANIA = {
    "PSX": ("PSX", "Sovereign country", "decisão do projeto: Palestina independente (o NE marca Indeterminate, SOV_A3 IS1)"),
    # Estados-membros da ONU que o NE marca de outro jeito por causa de uma parte do território (Golã, Guantánamo, Baikonur)
    "ISR": ("ISR", "Sovereign country", "membro da ONU; o NE marca Disputed por causa das Colinas de Golã"),
    "CUB": ("CUB", "Sovereign country", "membro da ONU; o NE marca Sovereignty por causa de Guantánamo"),
    "KAZ": ("KAZ", "Sovereign country", "membro da ONU; o NE marca Sovereignty por causa de Baikonur"),
}

# Cor política (MAPCOLOR9) corrigida onde o NE repete a cor de um vizinho: ADM0_A3 → (cor, motivo).
CORES = {
    "PSX": (1, "o NE herdou a cor de Israel (5); 1 não é usada por ISR, JOR nem EGY"),
}

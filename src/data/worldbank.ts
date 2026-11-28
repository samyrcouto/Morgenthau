// Indicadores do Banco Mundial (API pública, sem chave), com cache, tempo-limite e novas tentativas.
export interface Indicator { code: string; label: string; div: number; unit: string }
export interface WBValue { value: number; date: string }
export interface WBCountry { capitalCity: string; region: string; incomeLevel: string; iso2: string }

export const INDICATORS: Indicator[] = [
  { code: "SP.POP.TOTL", label: "População", div: 1e6, unit: " mi" },
  { code: "NY.GDP.MKTP.CD", label: "PIB", div: 1e9, unit: " bi US$" },
  { code: "NY.GDP.PCAP.CD", label: "PIB per capita", div: 1, unit: " US$" },
  { code: "MS.MIL.XPND.GD.ZS", label: "Gasto militar", div: 1, unit: "% do PIB" },
  { code: "MS.MIL.TOTL.P1", label: "Efetivo militar", div: 1e3, unit: " mil" },
  { code: "SP.DYN.LE00.IN", label: "Expectativa de vida", div: 1, unit: " anos" },
  { code: "EG.ELC.RNEW.ZS", label: "Eletricidade renovável", div: 1, unit: "%" },
  { code: "NE.TRD.GNFS.ZS", label: "Comércio / PIB", div: 1, unit: "%" },
  { code: "AG.LND.TOTL.K2", label: "Área (oficial)", div: 1e3, unit: " mil km²" },
];

const API = "https://api.worldbank.org/v2/country/";
const cache = new Map<string, Promise<unknown>>();

async function getJSON(url: string, tries = 2): Promise<unknown> {
  const ac = new AbortController();
  const t = setTimeout(() => ac.abort(), 7000);
  try {
    const r = await fetch(url, { signal: ac.signal });
    if (!r.ok) throw new Error(String(r.status));
    return await r.json();
  } catch (e) {
    if (tries <= 0) throw e;
    await new Promise((ok) => setTimeout(ok, 700 * (3 - tries)));
    return getJSON(url, tries - 1);
  } finally {
    clearTimeout(t);
  }
}

/** undefined = falhou (rede); null = sem dado. */
function first<T>(url: string, map: (x: Record<string, any>) => T): Promise<T | null | undefined> {
  if (!cache.has(url)) {
    const p = getJSON(url).then((j) => {
      const row = Array.isArray(j) && Array.isArray(j[1]) ? j[1][0] : null;
      return row ? map(row) : null;
    }).catch(() => { cache.delete(url); return undefined; });
    cache.set(url, p);
  }
  return cache.get(url) as Promise<T | null | undefined>;
}

export const wbCountry = (iso3: string) =>
  first<WBCountry>(`${API}${iso3}?format=json`, (x) => ({
    capitalCity: x.capitalCity || "—",
    region: (x.region?.value || "—").trim(),
    incomeLevel: x.incomeLevel?.value || "—",
    iso2: x.iso2Code,
  }));

export const wbIndicator = (iso3: string, code: string) =>
  first<WBValue | null>(`${API}${iso3}/indicator/${code}?format=json&mrnev=1`, (x) => (x.value == null ? null : { value: +x.value, date: String(x.date) }));

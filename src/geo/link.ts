// Liga os grupos do CGAZ (alta resolução) aos países do Natural Earth (nomes, territórios, dados).
import type { Country, CountryDB } from "./countries";
import type { HDBorders } from "./hd";
import type { GroupLink } from "../globe/overlay";

const ALIAS: Record<string, string> = { XKX: "KOS" }; // código CGAZ -> ADM0_A3 do NE

export interface Located { country: Country | null; disputed?: string }

export function linkGroups(db: CountryDB, hd: HDBorders): GroupLink & { resolve(g: number, lon: number, lat: number): Located } {
  const byCode = new Map<string, Country>();
  // código ADM0 primeiro (FRA = França metropolitana + ultramar), ISO só como reserva
  for (const c of db.countries) byCode.set(c.id, c);
  for (const c of db.countries) if (c.iso3 && !byCode.has(c.iso3)) byCode.set(c.iso3, c);
  const country = hd.groups.map((g) => (g.type === "DISP" ? null : byCode.get(ALIAS[g.id] ?? g.id) ?? null));
  const groupIdx = new Map<Country, number>();
  country.forEach((c, i) => { if (c) groupIdx.set(c, i); });

  return {
    hd,
    country,
    groupOf: (c) => groupIdx.get(c) ?? -1,
    resolve(g, lon, lat) {
      if (g < 0) return { country: null };
      const grp = hd.groups[g], ne = db.find(lon, lat);
      if (grp.type === "DISP") return { country: ne, disputed: grp.name };
      const c = country[g];
      // o NE separa territórios (Porto Rico, Groenlândia…) que o CGAZ junta ao país soberano
      if (ne && c && ne !== c && groupIdx.get(ne) === undefined && ne.props.SOVEREIGNT === c.props.SOVEREIGNT) return { country: ne };
      return { country: c ?? ne };
    },
  };
}

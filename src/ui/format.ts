export const fmt = (v: number, d = 0) => v.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
export const esc = (s: string) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export function dms(deg: number, pos: string, neg: string): string {
  const a = Math.abs(deg), d = Math.floor(a), mf = (a - d) * 60, m = Math.floor(mf), s = (mf - m) * 60;
  return `${d}° ${String(m).padStart(2, "0")}′ ${s.toFixed(1).padStart(4, "0")}″ ${deg >= 0 ? pos : neg}`;
}
export const flag = (iso2?: string | null) =>
  iso2 && /^[A-Z]{2}$/.test(iso2) ? String.fromCodePoint(...[...iso2].map((c) => 127397 + c.charCodeAt(0))) : "";
export function distance(m: number): string {
  return m < 1000 ? `${fmt(m, 1)} m` : `${fmt(m / 1000, m < 1e5 ? 3 : 1)} km`;
}

const money = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
const money2 = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const int = new Intl.NumberFormat("pt-BR");

export const brl = (v: number | null | undefined) => (v == null ? "não informado" : money.format(v));
export const brl2 = (v: number | null | undefined) => (v == null ? "não informado" : money2.format(v));
export const num = (v: number | null | undefined) => (v == null ? "não informado" : int.format(v));
export const pct = (v: number) => `${Math.round(Math.abs(v))}%`;

/** Datas AAAA-MM-DD são locais: não passar por new Date(iso), que as leria em UTC. */
export function day(iso: string, opts: Intl.DateTimeFormatOptions = { day: "2-digit", month: "short" }) {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("pt-BR", opts).replace(".", "");
}
export const longDay = (iso: string) => day(iso, { weekday: "short", day: "2-digit", month: "short", year: "numeric" });
export function isoLocal(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
export function plusDays(n: number) {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return isoLocal(d);
}
export function month(ym: string) {
  const s = day(`${ym}-01`, { month: "long", year: "numeric" });
  return s[0].toUpperCase() + s.slice(1);
}
export function when(ts: string | null | undefined) {
  if (!ts) return "nunca";
  return new Date(ts).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}
export function duration(min: number | null) {
  return min == null ? null : `${Math.floor(min / 60)}h${String(min % 60).padStart(2, "0")}`;
}
export function stops(n: number | null) {
  return n == null ? "conexões não informadas" : n === 0 ? "direto" : n === 1 ? "1 conexão" : `${n} conexões`;
}
export const CABINS: Record<string, string> = { economy: "Econômica", premium: "Premium economy", business: "Executiva", first: "Primeira classe" };

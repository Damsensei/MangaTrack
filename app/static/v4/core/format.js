/* Formats français : nombres, euros, dates, pluriels. Aucune dépendance. */

const NUM = new Intl.NumberFormat("fr-FR");
const EUR = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR" });
const EUR0 = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });

/** Nombre entier ou décimal à la française (« 1 234 »). */
export const num = (value) => NUM.format(Number(value) || 0);

/** Montant en euros (« 12,50 € ») ; « — » si inconnu. `round` = sans centimes. */
export function eur(value, { round = false } = {}) {
  if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) return "—";
  return (round ? EUR0 : EUR).format(Number(value));
}

/** Analyse « 2026-12-03 » ou un ISO complet en date locale (sans décalage de fuseau pour les dates seules). */
export function toDate(iso) {
  if (!iso) return null;
  if (iso instanceof Date) return iso;
  const s = String(iso);
  const d = /^\d{4}-\d{2}-\d{2}$/.test(s) ? new Date(`${s}T00:00:00`) : new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** « 3 déc. 2026 » (style court) ou « 3 décembre 2026 » (long) ; « — » si inconnue. */
export function date(iso, { style = "short", year = true } = {}) {
  const d = toDate(iso);
  if (!d) return "—";
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: style === "long" ? "long" : "short", ...(year ? { year: "numeric" } : {}) });
}

/** « 03/12/2026 ». */
export const dateNum = (iso) => toDate(iso)?.toLocaleDateString("fr-FR") ?? "—";

/** « 3 déc. 2026 à 14:05 ». */
export function dateTime(iso) {
  const d = toDate(iso);
  if (!d) return "—";
  return `${date(d)} à ${d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`;
}

/** « déc. 2026 » à partir de « 2026-12 » ou d'une date. */
export function month(ym) {
  const d = toDate(/^\d{4}-\d{2}$/.test(String(ym)) ? `${ym}-01` : ym);
  return d ? d.toLocaleDateString("fr-FR", { month: "short", year: "numeric" }) : "—";
}

/** Date relative lisible : « aujourd'hui », « demain », « dans 5 jours », « il y a 3 jours », sinon date courte. */
export function relative(iso, today = new Date()) {
  const d = toDate(iso);
  if (!d) return "—";
  const base = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const days = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - base) / 86400000);
  if (days === 0) return "aujourd'hui";
  if (days === 1) return "demain";
  if (days === -1) return "hier";
  if (days > 1 && days <= 14) return `dans ${days} jours`;
  if (days < -1 && days >= -14) return `il y a ${-days} jours`;
  return date(d, { year: d.getFullYear() !== base.getFullYear() });
}

/** « 1 tome », « 3 tomes » ; `pluralForm` si le pluriel n'est pas « +s ». */
export function plural(count, singular, pluralForm) {
  const n = Number(count) || 0;
  return `${num(n)} ${n > 1 ? pluralForm || `${singular}s` : singular}`;
}

/** Pourcentage arrondi borné 0–100. */
export const percent = (part, total) => (total > 0 ? Math.max(0, Math.min(100, Math.round((part / total) * 100))) : 0);

/** Intervalles compacts : [1,2,3,5,7,8] → « 1-3, 5, 7-8 ». */
export function ranges(numbers) {
  const sorted = [...new Set(numbers.filter((n) => n !== null && n !== undefined))].sort((a, b) => a - b);
  const out = [];
  for (let i = 0; i < sorted.length; i += 1) {
    let j = i;
    while (j + 1 < sorted.length && sorted[j + 1] === sorted[j] + 1) j += 1;
    out.push(j > i ? `${sorted[i]}-${sorted[j]}` : `${sorted[i]}`);
    i = j;
  }
  return out.join(", ");
}

/** Taille de fichier lisible. */
export function bytes(n) {
  if (!n) return "0 o";
  const units = ["o", "Ko", "Mo", "Go"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  return `${(n / 1024 ** i).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} ${units[i]}`;
}

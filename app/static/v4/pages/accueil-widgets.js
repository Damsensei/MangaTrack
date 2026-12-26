/* Widgets de l'accueil (lot L4). Chacun répond à UNE question et mène à une action.
   Définition : { id, title, question, icon, render(src) → { body, actions, count? } }.
   `src` donne accès aux sources partagées (promesses mises en cache par la page) :
   budget (/api/budget/overview), plan (/api/plan), reading (/api/reading),
   ledger (/api/ledger sur 30 jours), favorites (/api/lists?kind=favoris). Le reste vient du store.
   Montants : « payé » = registre (jamais un prix estimé) ; « estimé » est toujours étiqueté. */

import * as store from "../core/store.js";
import { send } from "../core/api.js";
import { href } from "../core/router.js";
import { Button, Cover, Notice, Tag, h, toast } from "../core/ui.js";
import { date, eur, num, plural, ranges, relative } from "../core/format.js";
import { Split } from "../charts.js";
import { CalendarToggle, MonthCalendar, calendarDate } from "../core/calendar.js";
import { getPref, setPref } from "./accueil-prefs.js";

// ------------------------------------------------------------------ utilitaires
const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export function today() {
  const t = store.data()?.today;
  return /^\d{4}-\d{2}-\d{2}$/.test(t || "") ? t : iso(new Date());
}
export function addDays(day, n) {
  const d = new Date(`${day}T00:00:00`);
  d.setDate(d.getDate() + n);
  return iso(d);
}
function volumeHref(volumeId) {
  const s = store.seriesOfVolume(store.volume(volumeId));
  return s ? href("/serie", s.id, "tome", volumeId) : "#/collection";
}
const editionLabel = (e) => (e.edition && !/^[ÉE]dition simple$/i.test(e.edition) ? `${e.series} · ${e.edition}` : e.series);

/** Ligne de widget : vignette, titre, détail, élément à droite (montant, tag, bouton). */
function Row({ cover, title, number, label, sub, link, aside }) {
  const main = h("span", { class: "list-row-main" }, h("span", { class: "truncate", text: label }), sub ? h("small", {}, sub) : null);
  const thumb = cover !== undefined ? h("span", { class: "thumb" }, Cover({ src: cover, title, number })) : null;
  const inner = link ? h("a", { class: "widget-link", href: link }, thumb, main) : h("span", { class: "widget-link" }, thumb, main);
  return h("li", { class: "list-row widget-row" }, inner, aside ? h("span", { class: "widget-aside" }, aside) : null);
}
const list = (rows) => h("ul", { class: "list widget-list" }, rows);
const big = (value, label, metric) => h("p", { class: "widget-figure" }, h("span", { class: "stat-value", dataset: metric ? { metric } : {}, text: value }), label ? h("span", { class: "muted", text: ` ${label}` }) : null);
const estTag = () => Tag("estimé", { tone: "unreleased", title: "Prix public estimé : pas un montant dépensé" });

/** Rangée de couvertures 2:3 (« étagère ») : couverture, titre, détail, action sous la couverture. */
function Shelf(items) {
  return h("ul", { class: "home-shelf" }, items.map(({ cover, title, number, label, sub, link, action }) => h("li", { class: "shelf-item" },
    h("a", { class: "shelf-link", href: link },
      Cover({ src: cover, title, number }),
      h("span", { class: "shelf-title", text: label }),
      sub ? h("span", { class: "shelf-sub", text: sub }) : null),
    action ? h("div", { class: "shelf-action" }, action) : null)));
}

const round2 = (v) => Math.round((Number(v) || 0) * 100) / 100;
/**
 * Engagé : MÊME définition que /api/budget/overview (`committed`), la page Budget et Achats › Liste,
 * soit les commandes en cours + les précommandes imputées au mois courant (mois de sortie, jamais avant).
 * Les précommandes des mois suivants ne sont pas engagées ce mois-ci : elles sont « à venir ».
 */
export function commitments(o) {
  const orders = { count: Number(o.orders?.count) || 0, amount: Number(o.orders?.amount) || 0 };
  const pre = o.preorders || {};
  const committed = round2(o.committed);
  const monthPreAmount = round2(Math.max(0, committed - orders.amount));
  const monthPreCount = Number(pre.this_month) || 0;
  return {
    committed, orders, monthPreCount, monthPreAmount,
    laterCount: Math.max(0, (Number(pre.count) || 0) - monthPreCount),
    laterAmount: round2(Math.max(0, (Number(pre.amount) || 0) - monthPreAmount)),
  };
}
/** Ligne distincte « À venir » (précommandes imputées aux mois suivants). */
function upcomingLine(c) {
  if (!c.laterCount) return null;
  return h("p", { class: "widget-upcoming small" }, Tag("À venir", { tone: "ordered", icon: "clock" }),
    h("span", {}, `${plural(c.laterCount, "précommande")} des mois suivants : `, h("b", { class: "num", dataset: { metric: "home-upcoming" }, text: eur(c.laterAmount) }),
      h("span", { class: "muted", text: " (imputées à leur mois de sortie, hors budget de ce mois)" })));
}

// ------------------------------------------------------------------ Budget du mois
async function budget(src) {
  const o = await src.budget();
  const body = [];
  // `budget_configured: false` = aucun budget saisi (le serveur ne renvoie plus de montant fictif) :
  // on invite à le définir au lieu d'afficher un « reste à dépenser ».
  const hasBudget = o.budget_configured !== false && Number(o.budget) > 0;
  const c = commitments(o);
  if (!hasBudget) {
    body.push(big(eur(o.paid), "payés ce mois-ci", "home-paid"),
      h("p", { class: "muted small", text: "Aucun budget mensuel défini : indiquez-en un pour savoir ce qu'il vous reste." }));
    return { body, actions: [Button({ label: "Définir mon budget", icon: "euro", variant: "primary", href: "#/achats/budget" }), Button({ label: "Dépenses du mois", variant: "ghost", href: href("/stats/finances", { from: `${today().slice(0, 8)}01`, to: today() }) })] };
  }
  body.push(h("p", { class: "widget-figure" },
    h("span", { class: "stat-value", dataset: { metric: "home-available" }, text: eur(o.available) }),
    h("span", { class: "muted", text: ` ${o.available < 0 ? "de dépassement (payé + engagé)" : "à dépenser"} sur ${eur(o.budget, { round: true })}` })));
  body.push(Split({
    label: "Budget du mois", total: o.budget, format: (v) => eur(v),
    parts: [
      { key: "paid", label: "Payé", value: o.paid, pattern: "solid", tone: "owned" },
      { key: "committed", label: "Engagé (commandes et précommandes du mois)", value: c.committed, pattern: "hatch", tone: "ordered" },
      { key: "estimated", label: "Prévu (sorties, prix estimés)", value: o.estimated, pattern: "dots", tone: "unreleased" },
    ],
  }));
  // le montant payé est aussi exposé tel quel pour le contrôle croisé (tests)
  body.at(-1).querySelector("[data-part=paid] .split-amount")?.setAttribute("data-metric", "home-paid");
  body.at(-1).querySelector("[data-part=committed] .split-amount")?.setAttribute("data-metric", "home-budget-committed");
  const later = upcomingLine(c);
  if (later) body.push(later);
  if (o.available < 0) body.push(Notice({ tone: "warn", text: `Budget dépassé de ${eur(-o.available)} (payé et engagé).` }));
  else if (o.remaining < 0) body.push(Notice({ tone: "warn", text: `Les sorties prévues ce mois-ci dépasseraient le budget de ${eur(-o.remaining)}.` }));
  return { body, actions: [Button({ label: "Voir le budget", icon: "euro", variant: "primary", href: "#/achats/budget" }), Button({ label: "Dépenses du mois", variant: "ghost", href: href("/stats/finances", { from: `${today().slice(0, 8)}01`, to: today() }) })] };
}

// ------------------------------------------------------------------ Quoi acheter
async function acheter(src) {
  const [res, overview] = await Promise.all([src.plan(), src.budget().catch(() => null)]);
  const plan = res.plan || {};
  const hasBudget = Boolean(overview) && overview.budget_configured !== false && Number(overview.budget) > 0;
  const items = (plan.items || []).slice(0, 5);
  const body = [];
  if (items.length) {
    body.push(list(items.map((it) => Row({
      cover: it.image, title: it.series, number: it.number, label: `${it.series} — t. ${it.number}`,
      sub: it.why || (it.release_date ? `sortie ${date(it.release_date)}` : null), link: volumeHref(it.id),
      aside: h("span", { class: "num" }, eur(it.price), it.price_known === false ? [" ", estTag()] : null),
    }))));
    body.push(h("p", { class: "small muted" }, `${plural(plan.count, "tome")} dans le plan · total ${eur(plan.total)} · reste ${eur(plan.left)}`,
      plan.estimated_prices ? ` · ${plural(plan.estimated_prices, "prix estimé", "prix estimés")}` : ""));
  } else if ((plan.skipped || []).length) {
    // Sans budget défini, rien n'est « épuisé » : on montre les priorités et on invite à le définir.
    body.push(hasBudget
      ? Notice({ tone: "warn", text: "Votre budget du mois est épuisé : voici les priorités pour le mois prochain." })
      : h("p", { class: "muted small", text: "Aucun budget mensuel défini : voici vos priorités. Définissez un budget pour que MangaTrack prépare le plan du mois." }));
    body.push(list(plan.skipped.slice(0, 3).map((s) => Row({ label: s.label, sub: s.why, link: volumeHref(s.id) }))));
  } else {
    body.push(h("p", { class: "muted", text: "Rien à acheter pour l'instant : aucun tome manquant ni sortie à venir dans les séries suivies." }));
  }
  const actions = [Button({ label: "Préparer mes achats", icon: "cart", href: "#/achats/plan" })];
  if (!hasBudget) actions.push(Button({ label: "Définir mon budget", icon: "euro", variant: "ghost", href: "#/achats/budget" }));
  return { body, count: items.length || undefined, actions };
}

// ------------------------------------------------------------------ Prochaines sorties (14 jours)
const UPCOMING_DAYS = 14;
const CAL_PREF = "calendar.home";
/** Mois affiché et jour choisi du mini-calendrier : gardés quand le widget se recharge. */
const homeCal = { month: null, selected: null };
const releaseTone = (st) => (st === "precommande" ? "preorder" : st === "commande" ? "ordered" : "unreleased");

function releaseShelf(rows) {
  return Shelf(rows.slice(0, 5).map((v) => {
    const st = store.volumeState(v).state;
    const tag = st === "precommande" ? Tag("Précommandé", { tone: "ordered", icon: "clock" })
      : st === "commande" ? Tag("Commandé", { tone: "ordered", icon: "package" })
        : Tag("À réserver", { tone: "unreleased", icon: "calendar" });
    return { cover: v.image, title: v.series, number: v.number, label: `${v.series} — t. ${v.number}`, sub: `${date(v.release_date, { year: false })} · ${relative(v.release_date)}`, link: volumeHref(v.id), action: tag };
  }));
}

async function sorties() {
  const from = today();
  const to = addDays(from, UPCOMING_DAYS);
  // Toutes les sorties à venir (le calendrier peut avancer de plusieurs mois), dont les 14 prochains jours.
  const all = store.volumes().filter((v) => {
    if (!v.release_date || v.release_date < from || v.state === "possede") return false;
    const st = store.volumeState(v).state;
    return store.edition(v.edition_id)?.following === "suivie" || st === "precommande" || st === "commande";
  }).sort((a, b) => a.release_date.localeCompare(b.release_date));
  const rows = all.filter((v) => v.release_date <= to);
  let shown = true;
  try { shown = (await getPref(CAL_PREF, true)) !== false; } catch { /* visible par défaut */ }
  if (homeCal.selected && !all.some((v) => v.release_date === homeCal.selected)) homeCal.selected = null;

  const box = h("div", { class: "home-releases" });
  const listSlot = h("div", { class: "home-releases-list" });
  function drawList() {
    const day = homeCal.selected;
    const picked = day ? all.filter((v) => v.release_date === day) : rows;
    const out = [];
    if (day) {
      out.push(h("div", { class: "home-releases-day", role: "status" },
        h("p", {}, h("b", { text: `Sorties du ${calendarDate(day)}` }), h("span", { class: "muted", text: ` · ${plural(picked.length, "tome")}` })),
        Button({ label: `Les ${UPCOMING_DAYS} prochains jours`, icon: "x", variant: "ghost", size: "small", onClick: () => { homeCal.selected = null; draw(); } })));
    }
    if (!picked.length) out.push(h("p", { class: "muted", text: `Aucune sortie dans les ${UPCOMING_DAYS} prochains jours pour vos séries suivies.` }));
    else {
      out.push(releaseShelf(picked));
      if (picked.length > 5) out.push(h("p", { class: "small muted", text: `Et ${plural(picked.length - 5, "autre sortie", "autres sorties")}.` }));
    }
    listSlot.replaceChildren(...out);
  }
  function draw() {
    const cal = shown ? MonthCalendar({
      month: homeCal.month, selected: homeCal.selected, today: from, compact: true, label: "Prochaines sorties",
      events: all.map((v) => ({ date: v.release_date, tone: releaseTone(store.volumeState(v).state) })),
      onMonthChange: (ym) => { homeCal.month = ym; },
      onSelectDay: (d) => { homeCal.selected = d; drawList(); },
    }) : null;
    if (cal) cal.id = "cal-home";
    box.replaceChildren(CalendarToggle({ shown, controls: shown ? "cal-home" : null, onToggle: (next) => {
      shown = next;
      if (!next) homeCal.selected = null;
      draw();
      box.querySelector(".mcal-toggle")?.focus();
      setPref(CAL_PREF, next).then((where) => { if (where !== "serveur") toast("Choix enregistré sur cet appareil seulement (serveur injoignable).", { tone: "info" }); });
    } }), ...[cal, listSlot].filter(Boolean)); // un null serait écrit « null »
    drawList();
  }
  draw();
  return { body: [box], count: rows.length, actions: [Button({ label: "Calendrier des sorties", icon: "calendar", href: "#/achats/calendrier" })] };
}

// ------------------------------------------------------------------ Engagé (commandes + précommandes)
async function engage(src) {
  const o = await src.budget();
  const c = commitments(o);
  const pending = store.todos().filter((t) => t.status === "commande" || t.status === "precommande")
    .sort((a, b) => String(a.expected_at || "9999").localeCompare(String(b.expected_at || "9999")));
  const body = [big(eur(c.committed), "engagés ce mois-ci, pas encore payés", "home-committed")];
  body.push(h("p", { class: "small muted", text: `${plural(c.orders.count, "commande")} en cours (${eur(c.orders.amount)}) · ${plural(c.monthPreCount, "précommande")} du mois (${eur(c.monthPreAmount)}), débitées à la réception.` }));
  const later = upcomingLine(c);
  if (later) body.push(later);
  if (pending.length) {
    body.push(list(pending.slice(0, 4).map((t) => Row({
      label: t.label, link: t.ref_id ? volumeHref(t.ref_id) : "#/achats",
      sub: t.expected_at ? `attendu ${relative(t.expected_at)}` : "date d'arrivée inconnue",
      aside: t.status === "precommande" ? Tag("Précommandé", { tone: "ordered", icon: "clock" }) : Tag("Commandé", { tone: "ordered", icon: "package" }),
    }))));
  }
  return { body, count: pending.length || undefined, actions: [Button({ label: "Suivre mes commandes", icon: "package", href: "#/achats" })] };
}

// ------------------------------------------------------------------ Presque complètes
function presque() {
  const eds = store.editions().filter((e) => e.following === "suivie" && e.missing > 0 && e.missing <= 3 && e.owned > 0)
    .sort((a, b) => a.missing - b.missing || (b.completion || 0) - (a.completion || 0) || (a.missing_cost || 0) - (b.missing_cost || 0));
  const body = [];
  if (!eds.length) body.push(h("p", { class: "muted", text: "Aucune série suivie à 1, 2 ou 3 tomes de la fin." }));
  else {
    body.push(list(eds.slice(0, 5).map((e) => {
      const nums = store.volumesOf(e.id).filter((v) => v.state === "manquant").map((v) => Number(v.number)).filter((n) => !Number.isNaN(n));
      return Row({ cover: e.cover, title: e.series, label: editionLabel(e), sub: `manque ${nums.length ? `t. ${ranges(nums)}` : plural(e.missing, "tome")} · ${e.owned}/${e.released} possédés`,
        link: href("/serie", e.series_id), aside: h("span", { class: "num" }, eur(e.missing_cost), " ", estTag()) });
    })));
  }
  return { body, count: eds.length || undefined, actions: [Button({ label: "Compléter ces séries", icon: "plus", href: href("/collection", { q: "etat:manquant" }) })] };
}

// ------------------------------------------------------------------ Manquants
function manquants() {
  const eds = store.editions().filter((e) => e.following === "suivie" && e.missing > 0);
  const count = eds.reduce((t, e) => t + e.missing, 0);
  const cost = eds.reduce((t, e) => t + (Number(e.missing_cost) || 0), 0);
  const body = [];
  if (!count) body.push(h("p", { class: "muted", text: "Aucun tome paru ne manque dans vos séries suivies." }));
  else {
    body.push(h("p", { class: "widget-figure" }, h("span", { class: "stat-value", text: num(count) }), h("span", { class: "muted", text: ` ${count > 1 ? "tomes parus manquants" : "tome paru manquant"} · ${eur(cost, { round: true })} ` }), estTag()));
    body.push(list(eds.sort((a, b) => b.missing - a.missing).slice(0, 3).map((e) => Row({ label: editionLabel(e), sub: `${plural(e.missing, "tome manquant", "tomes manquants")}`, link: href("/serie", e.series_id), aside: h("span", { class: "num", text: eur(e.missing_cost) }) }))));
  }
  return { body, count: count || undefined, actions: [Button({ label: "Voir les manquants", icon: "plus", href: href("/collection", { q: "etat:manquant" }) })] };
}

// ------------------------------------------------------------------ Continuer ma lecture
async function lecture(src, { refresh }) {
  const r = await src.reading();
  const seen = new Set();
  const rows = [...(r.queue || []), ...(r.in_progress || [])].filter((x) => x.next && !seen.has(x.edition_id) && seen.add(x.edition_id)).slice(0, 4);
  const body = [];
  if (!rows.length) {
    body.push(h("p", { class: "muted", text: (r.not_started || []).length ? "Aucune série en cours : commencez-en une parmi vos tomes à lire." : "Rien à lire pour l'instant." }));
  } else {
    body.push(Shelf(rows.map((x) => {
      const btn = Button({ label: "Lu", icon: "check", size: "small", block: true, attrs: { "aria-label": `Marquer ${x.series} tome ${x.next.number} comme lu` } });
      btn.addEventListener("click", () => markRead(btn, x, refresh));
      return { cover: x.next.image, title: x.series, number: x.next.number, label: `${x.series} — t. ${x.next.number}`,
        sub: `${x.read}/${x.owned} lus · ${x.unread} à lire`, link: volumeHref(x.next.id), action: btn };
    })));
  }
  return { body, actions: [Button({ label: "Tout ce qui est à lire", icon: "book-open", href: href("/collection", { q: "lu:non" }) })] };
}

async function markRead(btn, x, refresh) {
  const id = x.next.id;
  const day = today();
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
  try {
    await store.mutate({ apply: () => store.patchVolume(id, { read: true, read_at: day }), run: () => send(`/api/volumes/${encodeURIComponent(id)}/read`, "POST", { read: true, read_at: day }) });
    toast(`${x.series} t. ${x.next.number} marqué lu.`, { tone: "success", action: { label: "Annuler", onClick: () => {
      store.mutate({ apply: () => store.patchVolume(id, { read: false, read_at: null }), run: () => send(`/api/volumes/${encodeURIComponent(id)}/read`, "POST", { read: false }) })
        .then(() => refresh("reading"), (e) => toast(e.message, { tone: "error" }));
    } } });
    refresh("reading");
  } catch (error) {
    toast(error.message, { tone: "error" });
    btn.disabled = false;
    btn.removeAttribute("aria-busy");
  }
}

// ------------------------------------------------------------------ Reste à lire
async function pile(src) {
  const s = (await src.reading()).stats || {};
  const body = [big(num(s.pile || 0), (s.pile || 0) > 1 ? "tomes possédés à lire" : "tome possédé à lire")];
  if (s.pile) {
    const pace = Number(s.pace_per_month) || 0;
    body.push(h("p", { class: "small" }, pace > 0
      ? `Au rythme actuel (${num(Math.round(pace * 10) / 10)} tomes par mois), environ ${plural(Math.ceil(s.months_to_clear || s.pile / pace), "mois", "mois")} de lecture.`
      : "Aucune lecture datée sur les 12 derniers mois : rythme inconnu."));
    body.push(h("p", { class: "small muted" }, `${plural(s.this_month || 0, "tome lu", "tomes lus")} ce mois-ci · ${s.percent_read ?? 0} % de la collection lue.`));
  }
  return { body, actions: [Button({ label: "Choisir ma prochaine lecture", icon: "book-open", href: href("/collection", { q: "lu:non" }) }), Button({ label: "Rythme de lecture", icon: "chart", variant: "ghost", href: "#/stats/lecture" })] };
}

// ------------------------------------------------------------------ Dernières évolutions
async function evolutions(src) {
  const since = addDays(today(), -30);
  const events = new Map();
  const add = (kind, day, editionId, number, extra = 0) => {
    const key = `${kind}|${day}|${editionId}`;
    const ev = events.get(key) || { kind, day, editionId, numbers: [], amount: 0 };
    if (number !== undefined && number !== null) ev.numbers.push(Number(number));
    ev.amount += extra;
    events.set(key, ev);
  };
  for (const v of store.volumes()) {
    if (v.state === "possede" && v.acquired_at && v.acquired_at.slice(0, 10) >= since) add("ajout", v.acquired_at.slice(0, 10), v.edition_id, v.number);
    if (v.read && v.read_at && v.read_at.slice(0, 10) >= since) add("lecture", v.read_at.slice(0, 10), v.edition_id, v.number);
  }
  let ledger = null;
  try { ledger = await src.ledger(); } catch { ledger = null; }
  for (const l of ledger?.lines || []) {
    if (l.kind !== "achat" || !l.booked_on) continue;
    const v = l.volume_id ? store.volume(l.volume_id) : null;
    add("achat", l.booked_on.slice(0, 10), v?.edition_id || `serie:${l.series_id || l.label}`, l.number ?? v?.number, Number(l.amount) || 0);
  }
  const VERB = { ajout: ["Ajouté", "owned", "plus"], lecture: ["Lu", "read", "check"], achat: ["Acheté", null, "euro"] };
  const rows = [...events.values()].sort((a, b) => b.day.localeCompare(a.day) || a.kind.localeCompare(b.kind)).slice(0, 7);
  const body = [];
  if (!rows.length) body.push(h("p", { class: "muted", text: "Rien de nouveau ces 30 derniers jours." }));
  else {
    body.push(list(rows.map((ev) => {
      const e = store.edition(ev.editionId);
      const nums = ev.numbers.filter((n) => !Number.isNaN(n));
      const title = e ? editionLabel(e) : ev.editionId.replace(/^serie:/, "");
      const [verb, tone, ico] = VERB[ev.kind];
      return Row({ label: `${title}${nums.length ? ` — t. ${ranges(nums)}` : ""}`, sub: `${relative(ev.day)}${ev.amount ? ` · ${eur(ev.amount)} payés` : ""}`,
        link: e ? href("/serie", e.series_id) : "#/collection", aside: Tag(verb, { tone, icon: ico }) });
    })));
  }
  return { body, actions: [Button({ label: "Évolution dans le temps", icon: "chart", href: "#/stats/temps" })] };
}

// ------------------------------------------------------------------ Priorités et favoris
async function priorites(src) {
  const favSeries = new Set();
  for (const e of store.editions()) if (e.favorite || e.priority === 1) favSeries.add(e.series_id); // champs lus s'ils existent
  let lists = [];
  try { lists = await src.favorites(); } catch { lists = []; }
  for (const l of lists) for (const it of l.items || []) {
    if (it.ref_kind === "series") favSeries.add(it.ref_id);
    else if (it.ref_kind === "edition") favSeries.add(store.edition(it.ref_id)?.series_id);
    else if (it.ref_kind === "volume") favSeries.add(store.seriesOfVolume(store.volume(it.ref_id))?.id);
  }
  const favorites = [...favSeries].map((id) => store.series(id)).filter(Boolean).slice(0, 4);
  const wanted = store.todos().filter((t) => t.status === "a_acheter" && Number(t.priority) === 1).slice(0, 4);
  const body = [];
  if (favorites.length) {
    body.push(h("h3", { class: "widget-sub", text: "Favoris" }), list(favorites.map((s) => Row({ cover: s.cover, title: s.title, label: s.title,
      sub: `${s.owned}/${s.total} possédés · ${s.read} lus${s.missing ? ` · manque ${s.missing}` : ""}`, link: href("/serie", s.id), aside: Tag("Favori", { tone: "gold", icon: "star" }) }))));
  }
  if (wanted.length) {
    body.push(h("h3", { class: "widget-sub", text: "Très attendus (liste d'achats)" }), list(wanted.map((t) => Row({ label: t.label, sub: t.price ? `prix noté ${eur(t.price)}` : "prix non renseigné",
      link: t.ref_id ? volumeHref(t.ref_id) : "#/achats", aside: Tag("Priorité haute", { icon: "star" }) }))));
  }
  if (!body.length) body.push(h("p", { class: "muted", text: "Aucun favori ni achat prioritaire. Marquez une série en favori depuis sa fiche, ou donnez une priorité haute à un tome de votre liste." }));
  return { body, actions: [Button({ label: favorites.length || wanted.length ? "Ma liste d'achats" : "Parcourir ma collection", icon: favorites.length || wanted.length ? "cart" : "books", href: favorites.length || wanted.length ? "#/achats" : "#/collection" })] };
}

/** Rubriques de l'accueil : chaque widget appartient à une rubrique titrée (structure fixe,
    l'ordre et le masquage restent personnalisables à l'intérieur de chaque rubrique). */
export const GROUPS = [
  { id: "lire", title: "À lire", text: "Votre prochaine lecture et la pile qui vous attend.", icon: "book-open" },
  { id: "budget", title: "Budget et achats", text: "Ce qu'il reste ce mois-ci, ce qui est engagé et quoi acheter.", icon: "euro" },
  { id: "completer", title: "Compléter ma collection", text: "Les tomes qui manquent et ce qui sort bientôt.", icon: "plus" },
  { id: "suivi", title: "Suivi", text: "Vos séries favorites et les changements récents.", icon: "star" },
];

/** Catalogue des widgets, dans l'ordre par défaut. `wide` : occupe deux colonnes (étagère). */
export const WIDGETS = [
  { id: "lecture", group: "lire", wide: true, title: "Continuer ma lecture", question: "Quel est le prochain tome à lire dans mes séries en cours ?", icon: "book-open", render: lecture },
  { id: "pile", group: "lire", title: "Reste à lire", question: "Combien de tomes m'attendent, et pour combien de temps ?", icon: "books", render: pile },
  { id: "budget", group: "budget", title: "Reste à dépenser ce mois", question: "Combien puis-je encore dépenser ce mois-ci ?", icon: "euro", render: budget },
  { id: "engage", group: "budget", title: "Engagé", question: "Qu'ai-je commandé ou précommandé sans l'avoir encore payé ?", icon: "package", render: engage },
  { id: "acheter", group: "budget", title: "Quoi acheter", question: "Quels tomes acheter en priorité avec mon budget ?", icon: "cart", render: acheter },
  { id: "presque", group: "completer", title: "Presque complètes", question: "Quelles séries puis-je terminer avec 1 à 3 tomes ?", icon: "star", render: presque },
  { id: "manquants", group: "completer", title: "Manquants", question: "Combien de tomes parus me manquent, et pour quel coût ?", icon: "plus", render: manquants },
  { id: "sorties", group: "completer", title: "Prochaines sorties", question: `Qu'est-ce qui sort dans les ${UPCOMING_DAYS} prochains jours ?`, icon: "calendar", render: sorties },
  { id: "priorites", group: "suivi", title: "Priorités et favoris", question: "Où en sont les séries qui comptent le plus pour moi ?", icon: "star", render: priorites },
  { id: "evolutions", group: "suivi", title: "Dernières évolutions", question: "Qu'est-ce qui a changé ces 30 derniers jours ?", icon: "refresh", render: evolutions },
];

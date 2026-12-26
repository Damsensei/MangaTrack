/* Calendrier mensuel réutilisable (Achats › Calendrier, widget d'accueil « Prochaines sorties »).
   Grille lundi → dimanche, mois en français, mois précédent / suivant, aujourd'hui repéré,
   pastilles par jour aux couleurs d'état de tome (docs/DESIGN-SYSTEM.md §6) : la couleur ne fait
   que renforcer, chaque jour porte un aria-label complet (« 12 janvier 2027 : 2 sorties »).
   Clavier : un seul jour dans l'ordre de tabulation (tabindex mobile) ; ← → ↑ ↓ jour / semaine,
   Début / Fin semaine, Page préc. / suiv. mois. Un clic sélectionne le jour, un second le
   désélectionne (onSelectDay(null)). Styles : css/components.css, bloc « Calendrier mensuel ». */

import { Button, h, icon } from "./ui.js";
import { plural } from "./format.js";

const pad = (n) => String(n).padStart(2, "0");
const isoOf = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const parse = (iso) => new Date(`${iso}T00:00:00`);
const monthOf = (iso) => String(iso || "").slice(0, 7);
function shiftMonth(ym, delta) {
  const d = parse(`${ym}-01`);
  d.setMonth(d.getMonth() + delta);
  return isoOf(d).slice(0, 7);
}
function addDays(iso, n) {
  const d = parse(iso);
  d.setDate(d.getDate() + n);
  return isoOf(d);
}
const daysIn = (ym) => { const d = parse(`${ym}-01`); return new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate(); };
const monthTitle = (ym) => parse(`${ym}-01`).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
const longDate = (iso) => parse(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" });
const WEEKDAYS = [["L", "lundi"], ["M", "mardi"], ["M", "mercredi"], ["J", "jeudi"], ["V", "vendredi"], ["S", "samedi"], ["D", "dimanche"]];

/**
 * Tons d'événement (pastilles) : un état de tome du design system, avec son libellé de légende.
 * unreleased = à paraître, à réserver · preorder = précommandé · ordered = commandé.
 */
export const CALENDAR_TONES = {
  unreleased: "À réserver",
  preorder: "Précommandé",
  ordered: "Commandé",
};
const TONE_ORDER = Object.keys(CALENDAR_TONES);

/** Libellé long d'une date ISO : « 12 janvier 2027 ». */
export const calendarDate = longDate;

/**
 * MonthCalendar({ month, events, selected, onSelectDay, onMonthChange, today, compact, label, unit })
 *   month   : "AAAA-MM" affiché au départ (défaut : mois de `selected`, sinon d'aujourd'hui)
 *   events  : [{ date: "AAAA-MM-JJ", tone: "unreleased"|"preorder"|"ordered" }]
 *   selected: jour sélectionné ("AAAA-MM-JJ") ou null
 *   onSelectDay(iso | null) : clic sur un jour qui a des événements (second clic → null)
 *   onMonthChange(ym)       : après mois précédent / suivant
 *   unit    : [singulier, pluriel] du compteur (défaut « sortie »)
 * Renvoie l'élément ; il se redessine seul (mois, sélection, focus).
 */
export function MonthCalendar({ month, events = [], selected = null, onSelectDay, onMonthChange, today, compact = false, label = "Calendrier des sorties", unit = ["sortie", "sorties"] } = {}) {
  const now = /^\d{4}-\d{2}-\d{2}$/.test(today || "") ? today : isoOf(new Date());
  const byDay = new Map();
  for (const ev of events) {
    if (!/^\d{4}-\d{2}-\d{2}/.test(ev?.date || "")) continue;
    const day = ev.date.slice(0, 10);
    if (!byDay.has(day)) byDay.set(day, []);
    byDay.get(day).push(ev);
  }
  let shown = /^\d{4}-\d{2}$/.test(month || "") ? month : monthOf(selected || now);
  let current = selected;
  let focusDay = null; // jour à focaliser après redessin (navigation clavier)

  const titleId = `mcal-${Math.random().toString(36).slice(2, 8)}`;
  const root = h("section", { class: ["mcal", compact && "mcal--compact"], "aria-labelledby": titleId, dataset: { testid: "calendrier-mois" } });
  const count = (day) => byDay.get(day)?.length || 0;
  const labelOf = (day) => {
    const n = count(day);
    const evs = byDay.get(day) || [];
    const detail = TONE_ORDER.filter((t) => t !== "unreleased" && evs.some((e) => e.tone === t))
      .map((t) => `${evs.filter((e) => e.tone === t).length} ${CALENDAR_TONES[t].toLowerCase()}${evs.filter((e) => e.tone === t).length > 1 ? "s" : ""}`);
    return `${longDate(day)} : ${n ? plural(n, unit[0], unit[1]) : `aucune ${unit[0]}`}${detail.length ? ` (${detail.join(", ")})` : ""}${day === now ? ", aujourd'hui" : ""}`;
  };

  function select(day) {
    if (!count(day)) return;
    current = current === day ? null : day;
    focusDay = day;
    draw();
    onSelectDay?.(current);
  }
  function goMonth(delta, focus) {
    shown = shiftMonth(shown, delta);
    focusDay = focus || null;
    draw();
    onMonthChange?.(shown);
  }
  function onKey(e, day) {
    const moves = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };
    let target = null;
    if (e.key in moves) target = addDays(day, moves[e.key]);
    else if (e.key === "Home") target = addDays(day, -((parse(day).getDay() + 6) % 7));
    else if (e.key === "End") target = addDays(day, 6 - ((parse(day).getDay() + 6) % 7));
    else if (e.key === "PageUp" || e.key === "PageDown") {
      const ym = shiftMonth(monthOf(day), e.key === "PageUp" ? -1 : 1);
      target = `${ym}-${pad(Math.min(Number(day.slice(8)), daysIn(ym)))}`;
    } else return;
    e.preventDefault();
    if (monthOf(target) !== shown) { shown = monthOf(target); focusDay = target; draw(); onMonthChange?.(shown); return; }
    focusDay = target;
    draw();
  }

  function draw() {
    const total = [...byDay.keys()].filter((d) => monthOf(d) === shown).reduce((s, d) => s + count(d), 0);
    const first = parse(`${shown}-01`);
    const lead = (first.getDay() + 6) % 7; // lundi = 0
    const days = daysIn(shown);
    // Jour qui reçoit le focus clavier : sélection, sinon aujourd'hui, sinon le 1er du mois affiché.
    const rover = [focusDay, current, now].find((d) => d && monthOf(d) === shown) || `${shown}-01`;
    const cells = [];
    for (let i = 0; i < lead; i += 1) cells.push(h("span", { class: "mcal-pad", "aria-hidden": "true" }));
    for (let n = 1; n <= days; n += 1) {
      const day = `${shown}-${pad(n)}`;
      const evs = byDay.get(day) || [];
      const tones = TONE_ORDER.filter((t) => evs.some((e) => e.tone === t));
      cells.push(h("button", {
        type: "button", class: ["mcal-day", day < now && "is-past", evs.length && "has-events"],
        "aria-label": labelOf(day), "aria-pressed": evs.length ? String(current === day) : null,
        "aria-disabled": evs.length ? null : "true", "aria-current": day === now ? "date" : null,
        tabindex: day === rover ? "0" : "-1", dataset: { date: day },
        on: { click: () => select(day), keydown: (e) => onKey(e, day) },
      },
      h("span", { class: "mcal-num", "aria-hidden": "true", text: String(n) }),
      tones.length ? h("span", { class: "mcal-dots", "aria-hidden": "true" }, tones.map((t) => {
        const k = evs.filter((e) => e.tone === t).length;
        return h("span", { class: ["mcal-dot", k > 1 && "has-count"], dataset: { tone: t }, text: k > 1 ? String(k) : "" });
      })) : null));
    }
    const present = TONE_ORDER.filter((t) => events.some((e) => e.tone === t && monthOf(e.date) === shown));
    const isNow = shown === monthOf(now);
    // replaceChildren natif écrirait « null » en texte : blocs absents filtrés.
    root.replaceChildren(...[
      h("header", { class: "mcal-head" },
        Button({ label: "Mois précédent", icon: "chevron-left", iconOnly: true, variant: "ghost", onClick: () => goMonth(-1) }),
        h("div", { class: "mcal-heading" },
          h("h3", { id: titleId, class: "mcal-title", text: monthTitle(shown) }),
          h("p", { class: "mcal-sum", "aria-live": "polite", text: total ? plural(total, unit[0], unit[1]) : `aucune ${unit[0]}` })),
        isNow ? null : Button({ label: "Ce mois-ci", variant: "ghost", size: "small", attrs: { class: "btn btn--ghost btn--small mcal-today" }, onClick: () => { shown = monthOf(now); focusDay = null; draw(); onMonthChange?.(shown); } }),
        Button({ label: "Mois suivant", icon: "chevron-right", iconOnly: true, variant: "ghost", onClick: () => goMonth(1) })),
      h("div", { class: "mcal-week", "aria-hidden": "true" }, WEEKDAYS.map(([s, l]) => h("abbr", { class: "mcal-wd", title: l, text: s }))),
      h("div", { class: "mcal-grid", role: "group", "aria-label": `${label} : ${monthTitle(shown)}` }, cells),
      present.length ? h("ul", { class: "mcal-legend", "aria-label": "Légende" }, present.map((t) =>
        h("li", {}, h("span", { class: "mcal-dot", dataset: { tone: t }, "aria-hidden": "true" }), CALENDAR_TONES[t]))) : null].filter(Boolean));
    if (focusDay) {
      const btn = root.querySelector(`.mcal-day[data-date="${focusDay}"]`);
      focusDay = null;
      btn?.focus();
    }
  }

  draw();
  return root;
}

/**
 * Bouton discret « Masquer le calendrier » / « Afficher le calendrier » (aria-expanded).
 * CalendarToggle({ shown, onToggle(nouvelEtat), controls: id de la zone masquée })
 */
export function CalendarToggle({ shown, onToggle, controls } = {}) {
  return h("button", {
    type: "button", class: "btn btn--ghost btn--small mcal-toggle", "aria-expanded": String(Boolean(shown)),
    "aria-controls": controls || null, dataset: { testid: "calendrier-bascule" },
    on: { click: () => onToggle?.(!shown) },
  }, icon("calendar"), shown ? "Masquer le calendrier" : "Afficher le calendrier");
}

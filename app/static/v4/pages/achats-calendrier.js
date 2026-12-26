/* Achats › Calendrier (lot L5) : sorties à venir des séries suivies (par semaine ou par mois),
   précommande en un geste, prévisionnel 12 mois (serveur : sorties estimées + précommandes engagées)
   et abonnement .ics (/api/calendar, adresse secrète révocable).
   Calendrier mensuel (core/calendar.js) à côté de la liste (au-dessus sur téléphone) : un jour
   choisi filtre la liste ; masquable, choix mémorisé dans les préférences (`calendar.achats`). */

import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href } from "../core/router.js";
import { Button, Cover, EmptyState, Field, Notice, Segmented, Tag, guard, h, input, toast } from "../core/ui.js";
import { date, eur, month as fmtMonth, num, plural } from "../core/format.js";
import { PriceTag, fetchOverview, preorderVolume, today } from "./achats-common.js";
import { CalendarToggle, MonthCalendar, calendarDate } from "../core/calendar.js";
import { getPref, setPref } from "./accueil-prefs.js";

const CAL_PREF = "calendar.achats";
/** Ton de pastille du calendrier selon l'état du tome (docs/DESIGN-SYSTEM.md §6). */
export function releaseTone(st) {
  return st === "precommande" ? "preorder" : st === "commande" ? "ordered" : "unreleased";
}

function weekStart(iso) {
  const d = new Date(`${iso}T00:00:00`);
  const day = (d.getDay() + 6) % 7; // lundi = 0
  d.setDate(d.getDate() - day);
  return d;
}
const isoOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export function render(body) {
  const view = getView("achats-calendrier", { by: "mois", limit: 60 });
  const host = h("div", { class: "stack calendrier" });
  body.append(host);
  const forecastEl = h("section", { class: "card stack-s" });
  const icsEl = h("section", { class: "card stack-s" });

  function upcoming() {
    const now = today();
    const followed = new Set(store.editions().filter((e) => e.following === "suivie").map((e) => e.id));
    const all = store.volumes().filter((v) => followed.has(v.edition_id) && v.state !== "possede");
    const dated = all.filter((v) => v.release_date && v.release_date >= now).sort((a, b) => a.release_date.localeCompare(b.release_date) || a.series.localeCompare(b.series, "fr"));
    const undated = all.filter((v) => !v.release_date && v.state !== "manquant");
    return { dated, undated };
  }

  let calShown = true;
  let selectedDay = null;
  let calMonth = null;

  function drawList() {
    const { dated: all, undated } = upcoming();
    if (selectedDay && !all.some((v) => v.release_date === selectedDay)) selectedDay = null;
    const dated = selectedDay ? all.filter((v) => v.release_date === selectedDay) : all;
    const shown = dated.slice(0, view.limit);
    const groups = new Map();
    for (const v of shown) {
      const key = view.by === "semaine" ? isoOf(weekStart(v.release_date)) : v.release_date.slice(0, 7);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(v);
    }
    const section = h("section", { class: "stack", dataset: { testid: "calendrier-sorties" } });
    if (selectedDay) {
      section.append(h("div", { class: "cal-day-filter", role: "status" },
        h("p", {}, h("b", { text: `Sorties du ${calendarDate(selectedDay)}` }), h("span", { class: "muted", text: ` · ${plural(dated.length, "tome")}` })),
        Button({ label: "Toutes les sorties", icon: "x", variant: "ghost", size: "small", onClick: () => { selectedDay = null; draw(); } })));
    }
    if (!dated.length) section.append(EmptyState({ icon: "calendar", title: "Aucune sortie annoncée", text: "Les sorties datées des séries que vous suivez apparaîtront ici." }));
    for (const [key, vols] of groups) {
      const title = view.by === "semaine" ? `Semaine du ${date(key, { year: false })}` : new Date(`${key}-01T00:00:00`).toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
      const cost = vols.reduce((s, v) => s + (Number(v.price_new) || 0), 0);
      section.append(h("div", { class: "cal-group" },
        h("div", { class: "section-head" }, h("h2", { text: title }), h("span", { class: "muted small", text: `${plural(vols.length, "sortie")} · ${eur(cost)} (public/estimé)` })),
        h("ul", { class: "todo-list" }, vols.map(row))));
    }
    if (dated.length > shown.length) section.append(Button({ label: `Afficher plus (${plural(dated.length - shown.length, "restante")})`, variant: "ghost", onClick: () => { view.limit += 60; setView("achats-calendrier", { limit: view.limit }); draw(); } }));
    if (undated.length && !selectedDay) section.append(Notice({ text: `${plural(undated.length, "tome annoncé", "tomes annoncés")} sans date de sortie (non comptés dans le prévisionnel).` }));
    return section;
  }

  function row(v) {
    const st = store.volumeState(v);
    const s = store.seriesOfVolume(v);
    const todo = store.todoFor(v.id);
    const ordered = st.state === "precommande" || st.state === "commande";
    const action = ordered
      ? Tag(st.state === "precommande" ? "Précommandé" : "Commandé", { tone: "ordered", icon: st.state === "precommande" ? "clock" : "package" })
      : Button({ label: "Précommander", icon: "clock", size: "small", variant: "primary", onClick: (e) => guard(e.currentTarget, () => preorderVolume(v), { success: `${v.series} t.${v.number} précommandé (engagé, payé à la réception)` }) });
    return h("li", { class: "todo-card", dataset: { volumeId: v.id } },
      h("span", { class: "thumb" }, Cover({ src: v.image, title: v.series, number: v.number })),
      h("div", { class: "todo-main" },
        s ? h("a", { class: "todo-title", href: href("/serie", s.id, "tome", v.id), text: `${v.series} t.${v.number}` }) : h("span", { class: "todo-title", text: `${v.series} t.${v.number}` }),
        h("div", { class: "todo-tags" }, Tag(date(v.release_date), { tone: "unreleased", icon: "calendar" }), PriceTag(v), todo && !ordered ? Tag("Dans la liste", { icon: "cart" }) : null),
        h("p", { class: "todo-line", text: `${v.publisher || ""}${v.edition && v.edition !== "Édition simple" ? ` · ${v.edition}` : ""}` })),
      h("div", { class: "todo-actions" }, action));
  }

  async function drawForecast() {
    let ov;
    try { ov = await fetchOverview(); } catch (error) { forecastEl.replaceChildren(Notice({ tone: "warn", text: error.message })); return; }
    const budget = ov.budget || 0;
    const rows = ov.forecast || [];
    const total = rows.reduce((s, m) => s + m.cost + m.committed, 0);
    forecastEl.replaceChildren(
      h("h2", { text: "Prévisionnel 12 mois" }),
      h("p", { class: "muted small", text: `Sorties suivies non commandées (prix public ou estimé) + précommandes engagées. Total ${eur(total)}${budget ? ` · budget mensuel ${eur(budget)}` : ""}.` }),
      h("div", { class: "table-wrap" }, h("table", { class: "table", dataset: { testid: "previsionnel" } },
        h("thead", {}, h("tr", {}, h("th", { text: "Mois" }), h("th", { class: "num", text: "Sorties" }), h("th", { class: "num", text: "Coût prévu" }), h("th", { class: "num", text: "Précommandes" }), h("th", { class: "num", text: "Total" }))),
        h("tbody", {}, rows.map((m) => {
          const sum = m.cost + m.committed;
          const over = budget && sum > budget;
          return h("tr", {},
            h("td", { class: ["state-cell"], dataset: { tone: over ? "missing" : null } }, fmtMonth(m.month), over ? h("span", { class: "sr-only", text: " (au-dessus du budget)" }) : null),
            h("td", { class: "num", text: num(m.count) }),
            h("td", { class: "num" }, eur(m.cost), m.estimated_prices ? h("small", { class: "muted", text: ` · ${m.estimated_prices} estimé${m.estimated_prices > 1 ? "s" : ""}` }) : null),
            h("td", { class: "num", text: m.preorders ? `${m.preorders} · ${eur(m.committed)}` : "—" }),
            h("td", { class: "num" }, h("b", { text: eur(sum) }), over ? h("span", { class: "forecast-over", text: " dépasse" }) : null));
        })))));
  }

  async function drawIcs() {
    let info = { token: null };
    try { info = await get("/api/calendar"); } catch { /* affiché sans adresse */ }
    const paint = (token) => {
      const url = token ? `${location.origin}/calendar/${token}.ics` : null;
      icsEl.replaceChildren(...[ // filtre : replaceChildren écrirait « null »
        h("h2", { text: "Abonnement agenda (.ics)" }),
        h("p", { class: "muted small", text: "Vos sorties à venir dans Google Agenda, Apple Calendrier ou Thunderbird. L'adresse est secrète : quiconque la connaît voit vos sorties." }),
        url ? Field({ label: "Adresse d'abonnement", control: input({ value: url, readonly: true, on: { focus: (e) => e.target.select() } }) }) : null,
        h("div", { class: "btn-row" },
          url ? Button({ label: "Copier", icon: "copy", onClick: () => navigator.clipboard?.writeText(url).then(() => toast("Adresse copiée", { tone: "success" }), () => toast("Copie impossible : sélectionnez l'adresse", { tone: "error" })) }) : null,
          Button({ label: url ? "Nouvelle adresse" : "Créer l'adresse", icon: "calendar", variant: url ? "secondary" : "primary", onClick: (e) => guard(e.currentTarget, async () => paint((await send("/api/calendar", "POST", {})).token)) }),
          url ? Button({ label: "Désactiver", icon: "x", variant: "danger", onClick: (e) => guard(e.currentTarget, async () => paint((await send("/api/calendar", "POST", { action: "disable" })).token)) }) : null)].filter(Boolean));
    };
    paint(info.token);
  }

  function calendar() {
    const events = upcoming().dated.map((v) => ({ date: v.release_date, tone: releaseTone(store.volumeState(v).state) }));
    return h("aside", { id: "cal-achats", class: "cal-aside card", "aria-label": "Calendrier des sorties" },
      MonthCalendar({
        month: calMonth, events, selected: selectedDay, today: today(),
        onMonthChange: (ym) => { calMonth = ym; },
        onSelectDay: (day) => { selectedDay = day; listSlot.replaceChildren(drawList()); },
      }));
  }

  const listSlot = h("div", { class: "cal-list" });
  function toggleCalendar(next) {
    calShown = next;
    if (!next) selectedDay = null;
    draw();
    host.querySelector(".mcal-toggle")?.focus();
    setPref(CAL_PREF, next).then((where) => { if (where !== "serveur") toast("Choix enregistré sur cet appareil seulement (serveur injoignable).", { tone: "info" }); });
  }

  function draw() {
    listSlot.replaceChildren(drawList());
    host.replaceChildren(
      h("div", { class: "row-between cal-toolbar" },
        Segmented({ label: "Regrouper", value: view.by, options: [{ value: "semaine", label: "Par semaine" }, { value: "mois", label: "Par mois" }], onChange: (v) => { view.by = v; setView("achats-calendrier", { by: v }); draw(); } }),
        // Planning des sorties envoyé sur Discord (webhook de Paramètres › Notifications).
        h("div", { class: "btn-row cal-toolbar-actions" }, Button({ label: "Envoyer sur Discord", icon: "bell", variant: "ghost", size: "small", onClick: (e) => guard(e.currentTarget, async () => {
          const r = await send("/api/notify/digest", "POST", {}, { noQueue: true });
          toast(r.sent ? "Planning des sorties envoyé sur Discord." : "Aucune sortie à annoncer pour l'instant.", { tone: "success" });
        }) }),
        CalendarToggle({ shown: calShown, controls: calShown ? "cal-achats" : null, onToggle: toggleCalendar }))),
      h("div", { class: ["cal-layout", calShown && "has-calendar"] }, calShown ? calendar() : null, listSlot),
      forecastEl,
      icsEl);
  }

  // Préférence lue avant le premier dessin (cache après le premier appel) : pas de calendrier qui clignote.
  getPref(CAL_PREF, true).then((v) => { calShown = v !== false; }, () => {}).finally(draw);
  drawForecast();
  drawIcs();
  const off = store.subscribe(() => { draw(); drawForecast(); }, "todos");
  return () => off();
}

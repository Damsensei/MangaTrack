import { get } from "../core/api.js";
import { ErrorState, Field, PageHead, Skeleton, Tabs, h, input, select } from "../core/ui.js";
import * as store from "../core/store.js";
import { href } from "../core/router.js";
import { loadPrefs, pick, setPref } from "./accueil-prefs.js";
import { useCss } from "./collection-shared.js";
import * as sections from "./stats-sections.js";

const tabs = [["apercu", "Vue d'ensemble"], ["collection", "Collection"], ["lecture", "Lecture"],
  ["finances", "Finances"], ["auteurs", "Auteurs"], ["editeurs", "Éditeurs"], ["genres", "Genres"],
  ["editions", "Éditions"], ["temps", "Temps"], ["progression", "Progression"]];

export function render(root, params, ctx) {
  useCss("stats");
  const section = tabs.find(([id]) => id === params.section)?.[0] || "apercu";
  const filters = {};
  const form = h("form", { class: "stats-filters" });
  const list = store.seriesList();
  const values = (key) => [...new Set(list.flatMap((s) => s[key]))].sort((a, b) => a.localeCompare(b, "fr"));
  const fields = [
    ["from", "Du", input({ type: "date" })], ["to", "Au", input({ type: "date" })],
    ["editeur", "Éditeur", select({}, [["", "Tous"], ...values("publishers").map((v) => [v, v])])],
    ["genre", "Genre", select({}, [["", "Tous"], ...values("kinds").map((v) => [v, v])])],
  ];
  for (const [key, label, control] of fields) {
    control.value = params.query?.[key] || "";
    filters[key] = control.value;
    form.append(Field({ label, control }));
  }
  const body = h("div", { class: "stats-body", "aria-live": "polite" });
  const tabsHost = h("div");
  const baseYear = (store.data()?.today || new Date().toISOString()).slice(0, 4);
  const goalPath = "reading.goals." + baseYear;
  let request = null;

  async function draw() {
    request?.abort();
    const controller = new AbortController();
    request = controller;
    tabsHost.replaceChildren(Tabs({ label: "Sections des statistiques", current: section,
      items: tabs.map(([id, label]) => ({ id, label, href: href("/stats", id, filters) })) }));
    body.replaceChildren(Skeleton({ kind: "lines" }));
    const { from, to, editeur, genre } = filters;
    const query = (obj) => new URLSearchParams(Object.entries(obj).filter(([, value]) => value)).toString();
    const options = { signal: controller.signal, noQueue: true };
    try {
      const stats = await get("/api/stats?" + query({ from, to, publisher: editeur, kind: genre }), options);
      const extras = {};
      if (section === "lecture") {
        const [reading, year, prefs] = await Promise.all([
          get("/api/reading", options), get("/api/stats?" + query({ from: baseYear + "-01-01", to: baseYear + "-12-31" }), options),
          loadPrefs(),
        ]);
        Object.assign(extras, { reading, year, goal: pick(prefs.prefs, goalPath), goalSource: prefs.source });
      }
      if (section === "finances") {
        [extras.budget, extras.ledger] = await Promise.all([
          get("/api/budget/overview", options), get("/api/ledger?" + query({ from, to }), options),
        ]);
      }
      if (controller.signal.aborted) return;
      body.replaceChildren(...sections[section](stats, {
        filters, scopeQuery: filters, extras,
        async saveGoal(value, button) {
          if (!Number.isInteger(value) || value < 0 || value > 5000) return;
          button.disabled = true;
          await setPref(goalPath, value);
          if (!controller.signal.aborted) draw();
        },
      }));
    } catch (error) {
      if (!controller.signal.aborted) body.replaceChildren(ErrorState({ message: error.message, onRetry: draw }));
    }
  }

  form.append(h("button", { type: "submit", class: "btn", text: "Appliquer les filtres" }));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    for (const [key, , control] of fields) filters[key] = control.value;
    ctx.setQuery(filters);
    draw();
  });
  root.append(h("div", { class: "page" }, PageHead({ title: "Statistiques" }), tabsHost, form, body));
  draw();
  return () => request?.abort();
}

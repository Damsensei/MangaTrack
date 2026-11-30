import { get } from "../core/api.js";
import { Button, ErrorState, Field, PageHead, Sheet, Tabs, h, input, select } from "../core/ui.js";
import * as store from "../core/store.js";
import { href } from "../core/router.js";
import { loadPrefs, pick, setPref } from "./accueil-prefs.js";
import { useCss } from "./collection-shared.js";
import * as sections from "./stats-sections.js";
import { DEMOGRAPHICS } from "./stats-common.js";
import { BLOCKS, PREF_KEY, customize, normalize, saveLayout, visibleIds } from "./stats-blocks.js";

/** Squelette aux dimensions finales : rangée de chiffres clés + bloc graphique de 200 px. */
function StatsSkeleton() {
  return h("div", { class: "stats-skeleton", "aria-hidden": "true" },
    h("div", { class: "stat-tiles" }, Array.from({ length: 4 }, () => h("div", { class: "skeleton skeleton--tile" }))),
    h("div", { class: "card stack-s" }, h("div", { class: "skeleton skeleton--line short" }), h("div", { class: "skeleton skeleton--chart" })));
}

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
    ["demographie", "Démographie", select({}, [["", "Toutes"], ...DEMOGRAPHICS.map(([code, label]) => [code, label])])],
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
  let refocus = false;

  async function draw() {
    request?.abort();
    const controller = new AbortController();
    request = controller;
    tabsHost.replaceChildren(Tabs({ label: "Sections des statistiques", current: section,
      items: tabs.map(([id, label]) => ({ id, label, href: href("/stats", id, filters) })) }));
    body.replaceChildren(StatsSkeleton());
    const { from, to, editeur, genre, demographie } = filters;
    const query = (obj) => new URLSearchParams(Object.entries(obj).filter(([, value]) => value)).toString();
    const options = { signal: controller.signal, noQueue: true };
    try {
      const stats = await get("/api/stats?" + query({ from, to, publisher: editeur, kind: genre, demographic: demographie }), options);
      const extras = {};
      let layout = null;
      if (section === "apercu") {
        // Vue d'ensemble : blocs choisis (préférence `stats_blocks`) ; l'objectif annuel n'est
        // chargé (statistiques de l'année + objectif) que si son bloc est affiché.
        const prefs = await loadPrefs();
        layout = normalize(pick(prefs.prefs, PREF_KEY));
        if (visibleIds(layout).includes("objectif")) {
          extras.year = await get("/api/stats?" + query({ from: baseYear + "-01-01", to: baseYear + "-12-31" }), options);
          extras.goal = pick(prefs.prefs, goalPath);
        }
      }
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
      const nodes = sections[section](stats, {
        filters, scopeQuery: filters, extras, layout,
        customize: () => customize(layout, {
          availableFor: (id) => BLOCKS.find((blk) => blk.id === id)?.available?.(stats) !== false,
          async onSave(next) {
            const source = await saveLayout(next);
            refocus = true; // le bouton « Personnaliser » redessiné reprend le focus
            if (!controller.signal.aborted) draw();
            return source;
          },
        }),
        async saveGoal(value, button) {
          if (!Number.isInteger(value) || value < 0 || value > 5000) return;
          button.disabled = true;
          await setPref(goalPath, value);
          if (!controller.signal.aborted) draw();
        },
      });
      body.replaceChildren(...nodes.filter(Boolean)); // un nœud null deviendrait le texte « null »
      if (refocus) { refocus = false; body.querySelector(".stats-customize")?.focus(); }
    } catch (error) {
      if (!controller.signal.aborted) body.replaceChildren(ErrorState({ message: error.message, onRetry: draw }));
    }
  }

  form.append(h("button", { type: "submit", class: "btn", text: "Appliquer les filtres" }));
  // Sous 768 px, les filtres vivent dans une feuille du bas (bouton « Filtrer (n) ») : le formulaire
  // y est déplacé à l'ouverture et remis à sa place à la fermeture (un seul formulaire, un seul état).
  const formSlot = h("div", { class: "stats-filters-slot" }, form);
  const filterLabel = () => { const n = Object.values(filters).filter(Boolean).length; return n ? `Filtrer (${n})` : "Filtrer"; };
  const filterBtn = Button({ label: filterLabel(), icon: "filter", attrs: { class: "btn stats-filter-btn", "aria-haspopup": "dialog" }, onClick: () => {
    sheet = Sheet({ title: "Filtrer les statistiques", content: form, onClose: () => { sheet = null; formSlot.append(form); } });
  } });
  let sheet = null;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    for (const [key, , control] of fields) filters[key] = control.value;
    filterBtn.lastChild.textContent = filterLabel();
    sheet?.close("ok");
    ctx.setQuery(filters);
    draw();
  });
  root.append(h("div", { class: "page stats-page" }, PageHead({ title: "Statistiques", actions: [filterBtn] }), tabsHost, formSlot, body));
  draw();
  return () => { request?.abort(); sheet?.close("quitter"); };
}

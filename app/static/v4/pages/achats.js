/* PROVISOIRE (lot L5) — Achats : liste, budget, plan, calendrier. Page minimale du socle, à réécrire. */
import { EmptyState, PageHead, Tabs, h } from "../core/ui.js";

const TABS = [["liste", "Ma liste"], ["budget", "Budget"], ["calendrier", "Calendrier"], ["a-completer", "À compléter"]];

export function render(root, params) {
  const tab = TABS.some(([id]) => id === params.tab) ? params.tab : "liste";
  root.append(h("div", { class: "page" },
    PageHead({ title: "Achats" }),
    Tabs({ label: "Rubriques des achats", current: tab, items: TABS.map(([id, label]) => ({ id, label, href: `#/achats/${id}` })) }),
    EmptyState({ icon: "cart", title: "Bientôt ici", text: "Votre liste d'achats, le budget du mois et le calendrier des sorties.", action: { label: "Mode magasin", icon: "store", href: "#/magasin" } })));
}

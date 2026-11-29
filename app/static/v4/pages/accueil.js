/* PROVISOIRE (lot L4) — Accueil à widgets. Page minimale du socle, à réécrire. */
import { EmptyState, PageHead, h } from "../core/ui.js";

export function render(root) {
  root.append(h("div", { class: "page" },
    PageHead({ title: "Accueil", subtitle: "Votre assistant : quoi lire, quoi acheter, ce qui sort." }),
    EmptyState({ icon: "home", title: "Les widgets arrivent", text: "Budget du mois, à lire ensuite, sorties à venir, séries presque complètes…", action: { label: "Voir ma collection", href: "#/collection" } })));
}

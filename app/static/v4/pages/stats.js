/* PROVISOIRE (lot L4) — Espace Statistiques. Page minimale du socle, à réécrire. */
import { EmptyState, PageHead, Tabs, h } from "../core/ui.js";

const SECTIONS = [["apercu", "Vue d'ensemble"], ["collection", "Collection"], ["lecture", "Lecture"], ["finances", "Finances"], ["auteurs", "Auteurs"], ["editeurs", "Éditeurs"], ["genres", "Genres"], ["temps", "Temps"]];

export function render(root, params) {
  const section = SECTIONS.some(([id]) => id === params.section) ? params.section : "apercu";
  root.append(h("div", { class: "page" },
    PageHead({ title: "Statistiques" }),
    Tabs({ label: "Sections des statistiques", current: section, items: SECTIONS.map(([id, label]) => ({ id, label, href: `#/stats/${id}` })) }),
    EmptyState({ icon: "chart", title: "Bientôt ici", text: "Toutes vos statistiques au même endroit, avec filtres par période, éditeur et genre." })));
}

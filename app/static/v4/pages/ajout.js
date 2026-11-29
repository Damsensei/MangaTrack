/* PROVISOIRE (lot L5) — Ajout d'une série (recherche unique + création). Page minimale du socle, à réécrire. */
import { EmptyState, PageHead, h } from "../core/ui.js";

export function render(root) {
  root.append(h("div", { class: "page" },
    PageHead({ title: "Ajouter une série" }),
    EmptyState({ icon: "plus", title: "Bientôt ici", text: "Une seule recherche, puis « Créer moi-même » avec trois champs.", action: { label: "Importer un fichier", icon: "upload", href: "#/parametres/donnees" } })));
}

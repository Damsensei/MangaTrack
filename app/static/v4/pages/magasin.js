/* PROVISOIRE (lot L5) — Mode magasin / scanner unique. Page minimale du socle, à réécrire. */
import { EmptyState, PageHead, h } from "../core/ui.js";

export function render(root, params) {
  const isbn = params.query?.isbn;
  root.append(h("div", { class: "page" },
    PageHead({ title: "Mode magasin", subtitle: "« Je l'ai déjà ? » et « ça rentre dans mon budget ? » en un geste." }),
    EmptyState({ icon: "store", title: "Bientôt ici", text: isbn ? `ISBN ${isbn} : l'identification et le panier arrivent avec le mode magasin.` : "Scan en rafale, recherche par titre ou ISBN, panier et budget restant." })));
}

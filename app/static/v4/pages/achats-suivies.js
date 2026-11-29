/* Achats › Suivies — #/achats/suivies : séries suivies sans aucun tome possédé (envies).
   Règle « collection = possession » : elles ne sont pas dans la Collection ni dans ses compteurs,
   mais restent suivies (alertes de sortie, calendrier, manquants « à commencer »).
   Le premier tome possédé (achat reçu, « Je possède déjà des tomes ») les fait entrer dans la Collection. */
import * as store from "../core/store.js";
import { href } from "../core/router.js";
import { Button, Cover, EmptyState, Notice, Tag, h } from "../core/ui.js";
import { date, eur, num, plural } from "../core/format.js";
import { ownedDialog, purchaseDialog } from "./serie-actions.js";

/** Séries suivies sans tome possédé (triées par titre). */
export const followedOnly = () => store.seriesList().filter((s) => s.following && s.owned === 0)
  .sort((a, b) => a.title.localeCompare(b.title, "fr"));

export function render(body, params, ctx) {
  const host = h("div", { class: "stack achats-suivies" });
  body.append(host);
  function draw() {
    const list = followedOnly();
    if (!list.length) {
      host.replaceChildren(EmptyState({
        icon: "star", title: "Aucune série suivie sans tome possédé",
        text: "Cherchez un titre dans la recherche en haut de page, puis choisissez « Suivre cette série » : elle apparaîtra ici, hors de votre collection.",
        action: { label: "Ajouter une série", icon: "plus", href: "#/ajout" },
      }));
      return;
    }
    const missing = list.reduce((t, s) => t + (s.missing || 0), 0);
    const cost = list.reduce((t, s) => t + (s.missingCost || 0), 0);
    host.replaceChildren(
      Notice({ text: `${plural(list.length, "série suivie", "séries suivies")} sans tome possédé : hors de la collection et de ses compteurs. ${plural(missing, "tome paru", "tomes parus")} à commencer${cost ? ` (≈ ${eur(cost, { round: true })} au prix public)` : ""}.` }),
      h("ul", { class: "list card", "aria-label": "Séries suivies non possédées" }, list.map((s) => {
        const main = s.main || s.editions[0];
        const next = s.nextRelease?.release_date || (typeof s.nextRelease === "string" ? s.nextRelease : null);
        return h("li", { class: "list-row suivie-row", dataset: { seriesId: s.id } },
          h("a", { class: "thumb", href: href("/serie", s.id), "aria-label": s.title }, Cover({ src: s.cover, title: s.title })),
          h("div", { class: "list-row-main" },
            h("a", { href: href("/serie", s.id), text: s.title }),
            h("small", { text: [s.publishers.join(", "), s.released ? `${plural(s.released, "tome paru", "tomes parus")}` : null, next ? `prochaine sortie ${date(next)}` : null].filter(Boolean).join(" · ") }),
            h("div", { class: "row" }, Tag("Suivie · non possédée", { icon: "star" }), s.missing ? Tag(`${num(s.missing)} à commencer`, { tone: "missing", icon: "plus" }) : null)),
          h("div", { class: "btn-row" },
            Button({ label: "Ajouter à mes achats", icon: "cart", size: "small", onClick: () => purchaseDialog(s.id, s.title, { editionId: main?.id }) }),
            main ? Button({ label: "J'en possède", size: "small", variant: "ghost", onClick: () => ownedDialog(main.id, s.title) }) : null));
      })));
  }
  draw();
  ctx.setTitle("Suivies · Achats");
  return store.subscribe(draw);
}

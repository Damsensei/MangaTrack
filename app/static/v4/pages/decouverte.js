/* Fiche découverte — #/decouverte/<anilist_id>?q=<titre> : œuvre trouvée en ligne (recherche
   globale, Collection › Idées, Ajouter). Descriptif, infos, puis actions explicites :
   « Suivre cette série », « Ajouter à mes achats », « Je possède déjà des tomes » (secondaire).
   Si la série existe déjà localement, renvoi vers sa page. Contrat : GET /api/discover/{id}. */
import * as store from "../core/store.js";
import { get } from "../core/api.js";
import { href } from "../core/router.js";
import { Button, Cover, ErrorState, Notice, PageHead, Skeleton, Tag, h, icon } from "../core/ui.js";
import { num } from "../core/format.js";
import { activeConnectors, onlineDialog } from "./serie-actions.js";
import { JP_STATUS, Synopsis } from "./serie-infos.js";

export function render(root, params, ctx) {
  const id = Number(params.id);
  const fallback = params.query?.q || "Découverte";
  ctx.setTitle(fallback);
  const host = h("div", { class: "page stack decouverte" }, PageHead({ title: fallback, back: { href: "#/collection/idees", label: "Idées" } }), Skeleton({ kind: "lines", count: 6 }));
  root.append(host);
  const controller = new AbortController();
  (async () => {
    if (!Number.isInteger(id) || id < 1) throw new Error("Identifiant de fiche invalide.");
    const connectors = await activeConnectors();
    if (!connectors.anilist) {
      host.replaceChildren(PageHead({ title: fallback, back: { href: "#/collection/idees", label: "Idées" } }),
        Notice({ tone: "warn", text: "La fiche découverte vient d'AniList, désactivé sur cette installation." },
          h("p", {}, h("a", { href: href("/parametres", "connecteurs"), text: "Activer AniList (Paramètres › Connecteurs)" }))),
        Button({ label: `Créer « ${fallback} » à la main`, icon: "plus", href: href("/ajout", { q: fallback, creer: 1 }) }));
      return;
    }
    const d = await get(`/api/discover/${id}`, { signal: controller.signal, noQueue: true });
    if (controller.signal.aborted) return;
    const title = d.title || fallback;
    ctx.setTitle(title);
    const local = d.series_id ? store.series(d.series_id) : null;
    const item = { title, volumes: d.volumes_jp, cover: d.cover, anilist_id: id };
    const actions = d.series_id
      ? [Notice({ tone: local?.owned ? "ok" : "info", text: local?.owned ? "Cette série est dans votre collection." : local ? "Vous suivez déjà cette série (aucun tome possédé)." : "Cette série est déjà connue de votre catalogue." }),
        Button({ label: "Ouvrir la fiche de la série", icon: "books", variant: "primary", href: href("/serie", d.series_id) })]
      : [h("div", { class: "btn-row" },
        Button({ label: "Suivre cette série", icon: "star", variant: "primary", onClick: () => onlineDialog(item, "suivre") }),
        Button({ label: "Ajouter à mes achats", icon: "cart", onClick: () => onlineDialog(item, "achats") }),
        Button({ label: "Je possède déjà des tomes", variant: "ghost", onClick: () => onlineDialog(item, "possede") })),
      h("p", { class: "muted xs", text: "Suivre ou acheter n'ajoute rien à votre collection : elle ne contient que ce que vous possédez." })];
    const links = [...(d.links || []), ...(d.shops || []).slice(0, 4).map((s) => ({ name: s.name, url: s.url }))].filter((l) => /^https:\/\//.test(l.url || ""));
    host.replaceChildren(...[
      PageHead({ title, subtitle: d.native || null, back: { href: "#/collection/idees", label: "Idées" } }),
      h("div", { class: "row decouverte-head" }, h("div", { class: "thumb thumb--l" }, Cover({ src: d.cover, title })),
        h("div", { class: "stack-s grow" },
          h("div", { class: "chip-row lib-wrap" }, Tag("Trouvée en ligne · AniList", { tone: "brand" }),
            d.score ? Tag(`${d.score} / 100`, { tone: "gold", icon: "star" }) : null,
            d.status ? Tag(JP_STATUS[d.status] || d.status, { icon: "info" }) : null,
            d.volumes_jp ? Tag(`${num(d.volumes_jp)} tomes (JP)`, {}) : null,
            d.years?.length ? Tag(d.years.join(" – "), { icon: "calendar" }) : null),
          ...actions)),
      h("section", { class: "card stack-s" }, h("h2", { class: "h3", text: "Résumé" }),
        Synopsis({ text: d.summary, source: d.summary_source || "AniList", lang: d.summary_source === "Wikipédia" ? null : "en" })),
      [...(d.genres || []), ...(d.tags || []).slice(0, 8)].length
        ? h("div", { class: "chip-row lib-wrap" }, [...(d.genres || []), ...(d.tags || []).slice(0, 8)].map((g) => Tag(g, { tone: "brand" }))) : null,
      links.length ? h("section", { class: "stack-s" }, h("h2", { class: "h3", text: "Liens" }), h("ul", { class: "list card" }, links.map((l) => h("li", { class: "list-row" },
        h("a", { href: l.url, target: "_blank", rel: "noopener noreferrer" }, l.name, " ", icon("external", "ico-s")))))) : null,
      (d.errors || []).length ? h("p", { class: "muted xs", text: `Certaines sources n'ont pas répondu (${d.errors.join(", ")}).` }) : null].filter(Boolean));
  })().catch((error) => {
    if (!controller.signal.aborted) host.replaceChildren(PageHead({ title: fallback, back: { href: "#/collection/idees", label: "Idées" } }), ErrorState({ message: error.message }));
  });
  return () => controller.abort();
}

/* Onglets « Casting » et « Univers » de la fiche série (besoin D4, façon « casting / saisons » de BetaSeries).
   Casting : auteurs (données locales) + staff et personnages AniList si le connecteur est actif
   (GET /api/series/{id}/casting ; images https://s4.anilist.co, autorisées par img-src https:).
   Univers : séries du même univers et séries liées (mêmes auteurs) de GET /api/series/{id}/sheet
   (`universe[]`, `related[]`), fournies par la page (fiche déjà chargée). */
import { get } from "../core/api.js";
import { href } from "../core/router.js";
import { Button, EmptyState, Notice, Skeleton, Tag, h, icon } from "../core/ui.js";
import { plural } from "../core/format.js";
import { activeConnectors } from "./serie-actions.js";

const enc = encodeURIComponent;
const isHttps = (url) => /^https:\/\/[^\s]+$/.test(url || "");
const ROLES = { MAIN: "Principal", SUPPORTING: "Secondaire", BACKGROUND: "Figurant" };

/** Portrait : image https, sinon (absente ou en erreur) initiales sur pastille neutre. */
function Portrait(src, name) {
  const initials = String(name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase() || "?";
  const fallback = () => h("span", { class: "person-initials", "aria-hidden": "true", text: initials });
  if (!isHttps(src)) return h("span", { class: "person-photo" }, fallback());
  const box = h("span", { class: "person-photo" });
  const img = h("img", { src, alt: "", loading: "lazy", decoding: "async", referrerpolicy: "no-referrer" });
  img.addEventListener("error", () => box.replaceChildren(fallback()), { once: true });
  box.append(img);
  return box;
}

function PersonCard(p, { role } = {}) {
  const name = h("span", { class: "person-name", text: p.name || "?" });
  return h("li", { class: "person" },
    Portrait(p.image, p.name),
    h("span", { class: "person-text" },
      isHttps(p.url) ? h("a", { class: "person-link", href: p.url, target: "_blank", rel: "noopener noreferrer" }, name) : name,
      p.native && p.native !== p.name ? h("small", { class: "person-native", lang: "ja", text: p.native }) : null,
      role ? h("small", { class: "person-role", text: role }) : null));
}

/** Onglet Casting : élément chargé après affichage (squelette). */
export function Casting(seriesId) {
  const host = h("div", { class: "stack serie-casting", "aria-live": "polite" }, Skeleton({ kind: "lines", count: 4 }));
  async function load(refresh = false) {
    try {
      const [cast, on] = await Promise.all([get(`/api/series/${enc(seriesId)}/casting${refresh ? "?refresh=1" : ""}`, { noQueue: true }), activeConnectors()]);
      if (host.isConnected) draw(cast, on);
    } catch (error) {
      if (!host.isConnected) return;
      host.replaceChildren(Notice({ tone: "warn", text: `Casting indisponible : ${error.message}` }), Button({ label: "Réessayer", icon: "refresh", onClick: () => load() }));
    }
  }
  function draw(cast, on) {
    const parts = [];
    const authors = cast.authors || [];
    parts.push(h("section", { class: "card stack-s" }, h("h2", { class: "h3", text: "Auteurs" }),
      authors.length
        ? h("ul", { class: "person-grid person-grid--authors" }, authors.map((a) => PersonCard(a, { role: a.role || "Auteur" })))
        : h("p", { class: "muted", text: "Aucun auteur renseigné pour cette série." })));
    if (!on.anilist) {
      parts.push(Notice({ text: "Activez AniList dans Paramètres › Connecteurs pour voir les personnages." },
        h("p", {}, h("a", { href: href("/parametres", "connecteurs"), text: "Ouvrir Paramètres › Connecteurs" }))));
    } else {
      if ((cast.errors || []).length) parts.push(Notice({ tone: "warn", text: `AniList n'a pas répondu : ${cast.errors.join(" · ")}` }));
      const staff = cast.staff || [];
      const characters = cast.characters || [];
      if (staff.length) {
        parts.push(h("section", { class: "stack-s" }, h("h2", { class: "h3", text: "Équipe" }),
          h("ul", { class: "person-grid" }, staff.map((p) => PersonCard(p, { role: p.role })))));
      }
      if (characters.length) {
        parts.push(h("section", { class: "stack-s" }, h("h2", { class: "h3" }, "Personnages ", h("span", { class: "muted small", text: `(${characters.length})` })),
          h("ul", { class: "person-grid" }, characters.map((p) => PersonCard(p, { role: ROLES[p.role] || p.role })))));
      }
      if (!staff.length && !characters.length) parts.push(Notice({ text: "AniList ne fournit pas de personnages pour cette série (correspondance absente ?). Vérifiez-la dans l'onglet Infos." }));
      parts.push(h("p", { class: "muted xs cast-credit" }, cast.credit || "Données : AniList",
        isHttps(cast.url) ? " · " : null,
        isHttps(cast.url) ? h("a", { href: cast.url, target: "_blank", rel: "noopener noreferrer" }, "fiche AniList", icon("external", "ico-s")) : null,
        " · ", h("button", { type: "button", class: "link-btn", text: "Actualiser", on: { click: () => { host.replaceChildren(Skeleton({ kind: "lines", count: 4 })); load(true); } } })));
    }
    host.replaceChildren(...parts);
  }
  requestAnimationFrame(() => setTimeout(() => load(), 0));
  return host;
}

/** Onglet Univers : `sheet()` renvoie la fiche (ou null tant qu'elle charge) ; `refresh(failed)` redessine. */
export function Universe(sheet) {
  const host = h("div", { class: "stack serie-universe", "aria-live": "polite" }, Skeleton({ kind: "lines", count: 4 }));
  const row = (r, meta) => h("li", { class: "list-row universe-row" },
    h("a", { class: "list-row-main", href: href("/serie", r.series_id) }, h("span", { text: r.title }), h("small", { text: meta })),
    r.complete ? Tag("Complète", { tone: "gold", icon: "star" }) : r.owned ? Tag(plural(r.owned, "tome possédé", "tomes possédés"), { tone: "owned", icon: "books" }) : Tag("Non possédée", { tone: "unreleased" }));
  host.refresh = (failed = false) => {
    const info = sheet();
    if (!info) {
      if (failed) host.replaceChildren(Notice({ tone: "warn", text: "Univers indisponible : la fiche de la série n'a pas pu être chargée (hors ligne ?)." }));
      return;
    }
    const universe = info.universe || [];
    const known = new Set(universe.map((r) => r.series_id));
    const related = (info.related || []).filter((r) => !known.has(r.series_id));
    if (!universe.length && !related.length) {
      host.replaceChildren(EmptyState({ icon: "shelf", title: "Aucune série liée", text: "Pas d'autre série du même univers ni des mêmes auteurs dans le catalogue." }));
      return;
    }
    host.replaceChildren(...[
      universe.length ? h("section", { class: "stack-s" }, h("h2", { class: "h3", text: "Même univers" }),
        h("p", { class: "muted small", text: "Séries principales, hors-séries et dérivés à réunir pour une collection complète." }),
        h("ul", { class: "list card" }, universe.map((r) => row(r, r.kind || "Même univers")))) : null,
      related.length ? h("section", { class: "stack-s" }, h("h2", { class: "h3", text: "Des mêmes auteurs" }),
        h("ul", { class: "list card" }, related.map((r) => row(r, (r.via || []).join(", ") || "Série liée")))) : null,
    ].filter(Boolean));
  };
  return host; // dessiné par refresh() quand la fiche arrive (squelette d'ici là)
}

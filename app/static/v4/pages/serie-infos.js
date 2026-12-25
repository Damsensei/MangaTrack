/* Onglet « Infos » de la fiche série : descriptif dans la langue choisie (Paramètres › Apparence :
   Wikipédia FR en français, AniList en anglais, jamais l'autre langue), note et statut
   au Japon, genres et tags, source ; correction de la correspondance AniList ; ma note et mon avis.
   Contrats : GET /api/series/{id}/info[?refresh=true] (cache serveur 30 j ; connecteurs coupés →
   `errors`, le cache reste affiché), PUT /api/series/{id}/anilist {url|anilist_id},
   PUT /api/series/{id}/personal {rating, note}. */
import { get, send } from "../core/api.js";
import { href } from "../core/router.js";
import { Button, Field, Notice, Skeleton, Tag, guard, h, icon, input, select, textarea } from "../core/ui.js";
import { num } from "../core/format.js";
import { ensureCss } from "./achats-common.js";

export const JP_STATUS = {
  FINISHED: "Terminée au Japon", RELEASING: "En cours au Japon", HIATUS: "En pause au Japon",
  CANCELLED: "Arrêtée au Japon", NOT_YET_RELEASED: "Pas encore parue au Japon",
};

const external = (url, label) => (/^https:\/\//.test(url || "")
  ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, label, " ", icon("external", "ico-s")) : null);

const LANG_NAMES = { fr: "français", en: "anglais" };

/** Libellé de la source d'un résumé : « Wikipédia FR », « AniList (anglais) ». */
export function synopsisSource(source, lang) {
  if (!source) return null;
  if (source === "Wikipédia") return "Wikipédia FR";
  return lang && lang !== "fr" ? `${source} (${LANG_NAMES[lang] || lang})` : source;
}

/** Message sans résumé dans la langue choisie ; signale qu'il en existe un dans l'autre langue. */
export function missingSynopsis(lang, other) {
  return other
    ? `Pas de résumé en ${LANG_NAMES[lang] || lang}. Un résumé existe en ${LANG_NAMES[other] || other} : la langue se règle dans Paramètres › Apparence.`
    : "Pas de résumé disponible pour l'instant.";
}

/** Bloc descriptif (résumé + source), réutilisé par la fiche découverte.
    Reçoit le résumé déjà choisi par le serveur ({text, source, url, lang, other}). */
export function Synopsis({ text, source, url, lang, other } = {}) {
  if (!text) {
    const message = h("p", { class: "muted", text: missingSynopsis(lang, other) });
    return other ? h("div", { class: "stack-s" }, message, h("p", {}, h("a", { href: href("/parametres", "apparence"), text: "Changer la langue des résumés" }))) : message;
  }
  source = synopsisSource(source, lang);
  ensureCss("decouverte");
  return h("div", { class: "stack-s serie-synopsis", dataset: { synopsis: "" } },
    h("p", { class: "synopsis-text", lang: lang || null, text }),
    h("p", { class: "muted xs" }, `Source : ${source}`, url ? " · " : null, url ? external(url, "lire la source") : null));
}

/** Panneau Infos : renvoie un élément ; charge les données (seriesId) à l'affichage. */
export function SeriesInfo(seriesId, { title = "" } = {}) {
  const host = h("div", { class: "stack serie-infos", "aria-live": "polite" }, Skeleton({ kind: "lines", count: 5 }));
  const base = `/api/series/${encodeURIComponent(seriesId)}`;
  let controller = null;

  async function load(refresh = false) {
    controller?.abort();
    controller = new AbortController();
    const signal = controller.signal;
    try {
      const info = await get(`${base}/info${refresh ? "?refresh=true" : ""}`, { signal, noQueue: true });
      if (!signal.aborted && host.isConnected) draw(info);
    } catch (error) {
      if (error?.name === "AbortError" || !host.isConnected) return;
      host.replaceChildren(Notice({ tone: "warn", text: `Infos indisponibles : ${error.message}` }),
        Button({ label: "Réessayer", icon: "refresh", onClick: () => load() }));
    }
  }

  function draw(info) {
    const a = info.anilist;
    const p = info.personal || {};
    const errors = info.errors || [];
    const disabled = errors.some((e) => /désactivé/i.test(e));
    const parts = [];

    if (disabled) {
      parts.push(Notice({ tone: "warn", text: a || info.synopsis?.text
        ? "Connecteurs AniList / Wikipédia désactivés : le descriptif déjà en cache reste affiché, mais il n'est pas actualisé."
        : "Aucun descriptif en cache et les connecteurs AniList / Wikipédia sont désactivés." },
      h("p", {}, h("a", { href: href("/parametres", "connecteurs"), text: "Activer un connecteur (Paramètres › Connecteurs)" }))));
    } else if (errors.length) {
      parts.push(Notice({ tone: "warn", text: `Certaines sources n'ont pas répondu : ${errors.join(" · ")}` }));
    }

    // Résumé dans la langue choisie, sélectionné par le serveur (enrich.synopsis).
    const summary = Synopsis(info.synopsis || {});
    parts.push(h("section", { class: "card stack-s" }, h("h2", { class: "h3", text: "Résumé" }), summary));

    if (a) {
      const years = a.years?.[0] ? `${a.years[0]}${a.years[1] && a.years[1] !== a.years[0] ? ` – ${a.years[1]}` : ""}` : null;
      parts.push(h("section", { class: "card stack-s" }, h("h2", { class: "h3", text: "Au Japon" }),
        h("div", { class: "chip-row lib-wrap" },
          a.score ? Tag(`${a.score} / 100`, { tone: "gold", icon: "star" }) : null,
          a.status ? Tag(JP_STATUS[a.status] || a.status, { icon: "info" }) : null,
          a.volumes ? Tag(`${num(a.volumes)} tomes (JP)`, {}) : null,
          years ? Tag(years, { icon: "calendar" }) : null,
          a.popularity ? Tag(`${num(a.popularity)} lecteurs AniList`, {}) : null),
        [...(a.genres || []), ...(a.tags || []).slice(0, 8)].length
          ? h("div", { class: "chip-row lib-wrap", "aria-label": "Genres et thèmes" }, [...(a.genres || []), ...(a.tags || []).slice(0, 8)].map((g) => Tag(g))) : null,
        a.match < 0.75 && !info.manual ? Notice({ tone: "warn", text: `Correspondance AniList incertaine (« ${a.title} ») : vérifiez-la ou corrigez-la ci-dessous.` }) : null,
        h("p", { class: "muted xs" }, info.manual ? "Correspondance choisie à la main · " : "Correspondance automatique · ", external(a.url, "fiche AniList"))));
    } else {
      parts.push(Notice({ text: "Aucune correspondance AniList pour cette série. Collez le lien de sa fiche ci-dessous si vous la connaissez." }));
    }

    // Ma note et mon avis.
    const rating = select({ name: "rating", value: p.rating ?? "" }, [["", "—"], ...Array.from({ length: 11 }, (_, i) => [String(i), `${i}/10`])]);
    const note = textarea({ name: "note", maxlength: "4000", rows: "3", placeholder: "Pourquoi j'aime (ou pas)…" });
    note.value = p.note || "";
    const saveBtn = Button({ label: "Enregistrer mon avis", icon: "check", variant: "primary", type: "submit" });
    const personal = h("form", { class: "card stack-s", "aria-label": "Ma note et mon avis" },
      h("h2", { class: "h3", text: "Ma note et mon avis" }),
      h("div", { class: "form-grid" }, Field({ label: "Ma note", control: rating }), Field({ label: "Mon avis", full: true, control: note })),
      h("div", { class: "btn-row" }, saveBtn));
    personal.addEventListener("submit", (e) => {
      e.preventDefault();
      guard(saveBtn, () => send(`${base}/personal`, "PUT", { rating: rating.value === "" ? null : Number(rating.value), note: note.value.trim() || null }, { noQueue: true }),
        { success: "Note et avis enregistrés." });
    });
    parts.push(personal);

    // Sources et correction.
    const link = input({ name: "url", type: "url", maxlength: "300", placeholder: "https://anilist.co/manga/…", value: a && info.manual ? a.url || "" : "" });
    const fixBtn = Button({ label: "Corriger la correspondance", type: "submit" });
    const fix = h("form", { class: "stack-s" },
      Field({ label: "Lien AniList correct", control: link, help: "Laisser vide puis valider : retour à la recherche automatique." }),
      h("div", { class: "btn-row" }, fixBtn,
        Button({ label: "Actualiser", icon: "refresh", variant: "ghost", onClick: () => { host.replaceChildren(Skeleton({ kind: "lines", count: 4 })); load(true); } })));
    fix.addEventListener("submit", (e) => {
      e.preventDefault();
      const url = link.value.trim();
      guard(fixBtn, async () => {
        const info2 = await send(`${base}/anilist`, "PUT", url ? { url } : { anilist_id: null }, { noQueue: true });
        if (host.isConnected) draw({ ...info2, personal: p });
      }, { success: url ? "Correspondance corrigée." : "Recherche automatique rétablie." });
    });
    parts.push(h("details", { class: "card disclosure" }, h("summary", { text: "Sources et correction" }), fix,
      h("p", { class: "muted xs", text: "Données : AniList (communauté internationale) et Wikipédia FR, mises en cache 30 jours sur le serveur." })));

    if (a?.recommendations?.length) {
      parts.push(h("section", { class: "stack-s" }, h("h2", { class: "h3", text: "Les fans de cette série aiment aussi" }),
        h("ul", { class: "list card" }, a.recommendations.slice(0, 8).map((r) => h("li", { class: "list-row" },
          h("a", { class: "list-row-main", href: href("/decouverte", r.anilist_id, { q: r.title }) }, h("span", { text: r.title }),
            h("small", { text: [r.score ? `${r.score} / 100` : null, `${num(r.rating)} votes`].filter(Boolean).join(" · ") })))))));
    }
    host.replaceChildren(...parts);
  }

  load();
  host.dataset.series = title;
  return host;
}

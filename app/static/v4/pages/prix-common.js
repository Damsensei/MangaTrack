/* Prix et valeur — briques partagées par le mode magasin, le panneau tome, la fiche série,
   Achats › Budget et Paramètres (feuille css/pages/prix.css).
   Deux montants à ne jamais additionner (docs/DECISIONS.md, 29/11) : « Payé réel » (registre) et
   « Valeur actuelle estimée » (fictive : boutique configurée → Google Books → barème).
   Statuts des relevés (docs/API-V4.md) : ok · introuvable · refuse · erreur · desactive · non_releve.
   Un refus (robots.txt, 403, 429, défi anti-robot) n'est jamais contourné : lien direct vers le site. */

import * as store from "../core/store.js";
import { Tag, h, icon } from "../core/ui.js";
import { date, dateTime } from "../core/format.js";
import { ensureCss } from "./achats-common.js";

export const usePrixCss = () => ensureCss("prix");

/** Statut d'un relevé → libellé, ton de Tag et icône (un état = icône + texte, jamais la couleur seule). */
export const STATUS = {
  ok: { label: "Trouvé", tone: "owned", icon: "check" },
  introuvable: { label: "Introuvable", tone: "unreleased", icon: "search" },
  refuse: { label: "Refusé par le site", tone: "loan", icon: "shield" },
  erreur: { label: "Erreur", tone: "missing", icon: "alert" },
  desactive: { label: "Désactivé", tone: "unreleased", icon: "plug" },
  non_releve: { label: "Pas encore relevé", tone: "unreleased", icon: "clock" },
};
export const statusOf = (status) => STATUS[status] || STATUS.erreur;
export const StatusTag = (status) => { const s = statusOf(status); return Tag(s.label, { tone: s.tone, icon: s.icon }); };

/** Phrase d'explication d'un statut sans résultat (affichée sous le nom de la boutique). */
export function statusHelp(status, detail) {
  if (status === "refuse") return "Le site refuse la lecture automatique (robots.txt, protection anti-robot ou quota). Rien n'est contourné : ouvrez le site.";
  if (status === "desactive") return "Recherche directe coupée (connecteur « Boutiques » désactivé) : lien seulement.";
  if (status === "introuvable") return "Aucun résultat sur ce site.";
  if (status === "non_releve") return "Aucun relevé pour l'instant.";
  if (status === "erreur") return detail || "Le site n'a pas répondu.";
  return detail || "";
}

/** Lien externe (nouvel onglet, sans accès à la page d'origine). */
export function ExternalLink(url, label, { cls = "", srLabel } = {}) {
  if (!url) return null;
  return h("a", { class: ["ext-link", cls], href: url, target: "_blank", rel: "noopener noreferrer" },
    label ? h("span", { text: label }) : null, icon("external", "ico-s"), srLabel ? h("span", { class: "sr-only", text: srLabel }) : null);
}

const shopName = (id) => (store.settings().shops || []).find((s) => s.id === id)?.name || id;

/** Source d'une valeur retenue : « Boutique BDfugue », « Google Books », « Barème · Manga poche ». */
export function valueSource(valuation) {
  if (!valuation) return "";
  if (valuation.source_kind === "boutique") return `Boutique ${shopName(String(valuation.source || "").split(":")[1] || "")}`;
  if (valuation.source_kind === "editeur") return valuation.label ? `Tarif éditeur BnF · ${String(valuation.label).replace(/^tarif BnF /, "")}` : "Prix éditeur (BnF)";
  if (valuation.source_kind === "googlebooks") return "Google Books";
  if (valuation.source_kind === "manuel") return "Prix saisi pour l’édition";
  if (valuation.source_kind === "estimation") return `Estimation · ${valuation.label || "moyenne des prix éditeur"}`;
  return `Barème · ${valuation.category_label || valuation.category || "catégorie"}`;
}

/** Date d'une valeur : relevé daté, ou date du barème fixe. */
export function valueDate(valuation) {
  if (!valuation) return "";
  if (valuation.source_kind === "bareme") return valuation.date ? `barème du ${date(valuation.date)}` : "barème fixe";
  if (valuation.source_kind === "editeur") return "tarif de la catégorie, catalogue de la BnF";
  if (valuation.source_kind === "estimation") return "moyenne calculée";
  if (valuation.source_kind === "manuel") return "saisi par vous (fiche série)";
  return valuation.date ? `relevé le ${dateTime(valuation.date)}` : "date inconnue";
}

export const SOURCES = [
  ["boutique", "Boutiques configurées", "observé"],
  ["editeur", "Tarif éditeur par catégorie (BnF)", "observé"],
  ["googlebooks", "Google Books", "observé"],
  ["estimation", "Moyenne des prix éditeur", "estimation"],
  ["bareme", "Barème par catégorie", "estimation"],
];

/** Taux de couverture lisible : « 42 % des tomes avec un prix observé ». */
export const coverageText = (coverage) => `${Math.round(Number(coverage) || 0)} % des tomes avec un prix observé`;

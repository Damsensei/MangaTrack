/* Navigation « ordinateur » : barre latérale complète, rubriques et sous-écrans visibles en
   permanence, groupes repliables ; Mode magasin, Écarts entre sources et Paramètres en bas.

   Mode ordinateur = grand écran ET souris (isDesktop) : une tablette de 1280 px ou plus, au doigt,
   garde le rail ou la barre latérale simple. Classe « is-desktop » sur <html>, posée ici.

   Les listes de sous-écrans reprennent les onglets des pages (collection.js, achats.js, stats.js,
   parametres.js › SECTIONS) : les tenir à jour ensemble. Sur ordinateur, ces onglets de page sont
   masqués (css/base.css) : la barre latérale les remplace. */

import { get } from "./api.js";
import { h, icon } from "./ui.js";
import { num } from "./format.js";

const DESKTOP = "(min-width: 1280px) and (hover: hover) and (pointer: fine)";
const desktopQuery = window.matchMedia(DESKTOP);
export const isDesktop = () => desktopQuery.matches;

/** Prévient quand on passe du mode ordinateur au mode tablette/mobile (et inversement). */
export function onDesktopChange(fn) { desktopQuery.addEventListener("change", () => fn(isDesktop())); }

function applyMode() { document.documentElement.classList.toggle("is-desktop", isDesktop()); }
applyMode();
desktopQuery.addEventListener("change", applyMode);

export const TREE = [
  { id: "accueil", label: "Accueil", icon: "home", path: "/" },
  { id: "collection", label: "Collection", icon: "books", path: "/collection", children: [
    { label: "Mes séries", path: "/collection", also: ["/collection/series"] },
    { label: "Lecture", path: "/collection/lecture" },
    { label: "Prêts", path: "/collection/prets" },
    { label: "Doublons", path: "/collection/doublons" },
    { label: "Idées", path: "/collection/idees" },
  ] },
  { id: "achats", label: "Achats", icon: "cart", path: "/achats", children: [
    { label: "Ma liste", path: "/achats", also: ["/achats/liste"] },
    { label: "Envies", path: "/achats/envies" },
    { label: "Budget", path: "/achats/budget" },
    { label: "Plan d'achat", path: "/achats/plan" },
    { label: "Calendrier", path: "/achats/calendrier" },
    { label: "Séries suivies", path: "/achats/suivies" },
  ] },
  { id: "stats", label: "Statistiques", icon: "chart", path: "/stats", children: [
    { label: "Vue d'ensemble", path: "/stats", also: ["/stats/apercu"] },
    { label: "Collection", path: "/stats/collection" },
    { label: "Lecture", path: "/stats/lecture" },
    { label: "Finances", path: "/stats/finances" },
    { label: "Auteurs", path: "/stats/auteurs" },
    { label: "Éditeurs", path: "/stats/editeurs" },
    { label: "Genres", path: "/stats/genres" },
    { label: "Éditions", path: "/stats/editions" },
    { label: "Temps", path: "/stats/temps" },
    { label: "Progression", path: "/stats/progression" },
  ] },
  "sep",
  { id: "magasin", label: "Mode magasin", icon: "store", path: "/magasin" },
  { id: "ecarts", label: "Écarts entre sources", icon: "sync", path: "/parametres/ecarts", badge: "ecarts" },
  { id: "parametres", label: "Paramètres", icon: "settings", path: "/parametres", children: [
    { label: "Ma collection et données", path: "/parametres/donnees", also: ["/parametres"] },
    { label: "Budget, prix et boutiques", path: "/parametres/prix" },
    { label: "Notifications", path: "/parametres/notifications" },
    { label: "Connecteurs", path: "/parametres/connecteurs" },
    { label: "Application et mises à jour", path: "/parametres/application" },
    { label: "Signaler un problème", path: "/parametres/rapport" },
    { label: "Apparence", path: "/parametres/apparence" },
    { label: "Compte", path: "/parametres/compte" },
    { label: "Avancé", path: "/parametres/avance" },
  ] },
];

const OPEN_KEY = "mt4:nav-ouverts";
function readOpen() { try { return new Set(JSON.parse(localStorage.getItem(OPEN_KEY) || "[]")); } catch { return new Set(); } }
function saveOpen(set) { try { localStorage.setItem(OPEN_KEY, JSON.stringify([...set])); } catch { /* indisponible */ } }

const matchesPath = (item, path) => item.path === path || (item.also || []).includes(path);
const groupOf = (item, route) => item.id === route?.route?.nav
  || (item.children || []).some((c) => matchesPath(c, route?.path)) || matchesPath(item, route?.path);

/** Construit la barre latérale complète dans <nav class="app-nav"> ; renvoie update(route). */
export function buildSidebar(nav) {
  const open = readOpen();
  const badges = {};
  const groups = [];
  const tree = h("div", { class: "nav-tree" });
  for (const item of TREE) {
    if (item === "sep") { tree.append(h("hr", { class: "nav-sep" })); continue; }
    const badge = item.badge ? h("span", { class: "nav-badge", hidden: true }) : null;
    if (badge) badges[item.badge] = badge;
    const link = h("a", { class: "nav-tree-link", href: `#${item.path}` }, icon(item.icon), h("span", { class: "grow", text: item.label }), badge);
    if (!item.children) { tree.append(link); groups.push({ item, link }); continue; }
    const list = h("ul", { class: "nav-tree-sub", id: `nav-sub-${item.id}` },
      item.children.map((child) => h("li", {}, h("a", { class: "nav-tree-sublink", href: `#${child.path}`, dataset: { path: child.path } }, child.label))));
    const toggle = h("button", { class: "nav-tree-toggle", type: "button", "aria-controls": list.id, "aria-label": `Afficher ou masquer ${item.label}`,
      on: { click: () => {
        const expanded = toggle.getAttribute("aria-expanded") !== "true";
        if (expanded) open.add(item.id); else open.delete(item.id);
        saveOpen(open);
        setExpanded(expanded);
      } } }, icon("chevron-down"));
    const setExpanded = (expanded) => { toggle.setAttribute("aria-expanded", String(expanded)); list.hidden = !expanded; };
    tree.append(h("div", { class: "nav-tree-group" }, h("div", { class: "nav-tree-head" }, link, toggle), list));
    groups.push({ item, link, list, setExpanded });
  }
  nav.append(tree);

  function update(route) {
    const path = route?.path;
    for (const { item, link, list, setExpanded } of groups) {
      // « Écarts » vit dans Paramètres mais a sa propre entrée : seule elle est active sur son adresse.
      const active = path === "/parametres/ecarts" ? item.id === "ecarts" : groupOf(item, route);
      const childHit = Boolean(list) && item.children.some((c) => matchesPath(c, path));
      // Le titre du groupe n'est surligné que si aucun sous-écran ne l'est (ex. fiche d'une série).
      if (active && !childHit) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
      if (!list) continue;
      setExpanded(active || open.has(item.id));
      for (const a of list.querySelectorAll("a")) {
        if (matchesPath(item.children.find((c) => c.path === a.dataset.path), path)) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current");
      }
    }
  }

  /** Nombre d'écarts à arbitrer (GET /api/sources/diff), seulement en mode ordinateur. */
  async function refreshBadges() {
    if (!isDesktop() || !badges.ecarts) return;
    try {
      const data = await get("/api/sources/diff", { noQueue: true });
      const count = data.to_decide || 0;
      badges.ecarts.hidden = !count;
      badges.ecarts.textContent = count ? num(count) : "";
      badges.ecarts.title = count ? `${count} écart(s) à arbitrer` : "";
    } catch { badges.ecarts.hidden = true; }
  }
  refreshBadges();
  window.addEventListener("mt4:sync", () => setTimeout(refreshBadges, 4000));
  window.addEventListener("mt4:diffs", refreshBadges);
  onDesktopChange(refreshBadges);
  return update;
}

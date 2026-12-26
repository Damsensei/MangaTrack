/* Paramètres — chaque réglage existe à un seul endroit (R-12).
   Rubriques : Ma collection et données · Budget, prix et boutiques · Notifications · Connecteurs · Écarts entre sources ·
   Apparence · Compte · Avancé (interrupteur : système, journal, connecteurs détaillés, report ⇄).
   Routes : #/parametres (liste sur mobile, 1re rubrique sur grand écran), #/parametres/<rubrique>.
   N'utilise que des routes API existantes. */

import * as store from "../core/store.js";
import * as offline from "../core/offline.js";
import { download, get, request, send } from "../core/api.js";
import { href } from "../core/router.js";
import {
  Button, Check, EmptyState, ErrorState, Field, Menu, Meter, Modal, Notice, PageHead, Segmented, Skeleton, Switch, Tag,
  confirmDialog, guard, h, icon, input, select, textarea, toast,
} from "../core/ui.js";
import { date, dateTime, num, plural } from "../core/format.js";
import { BookmarkletCard } from "./capture.js";
import { clientContext } from "../core/diagnostics.js";

const SECTIONS = [
  { id: "donnees", label: "Ma collection et données", hint: "Importer, exporter, sauvegarder, partager", icon: "database", render: renderData },
  { id: "prix", label: "Budget, prix et boutiques", hint: "Budget du mois, prix par défaut, boutiques", icon: "euro", render: renderPrices },
  { id: "notifications", label: "Notifications", hint: "Discord, e-mail", icon: "bell", render: renderNotifications },
  { id: "connecteurs", label: "Connecteurs", hint: "Sites et services externes, tous facultatifs", icon: "plug", render: renderConnectors },
  { id: "ecarts", label: "Écarts entre sources", hint: "Comparer MangaTrack et les sites synchronisés", icon: "sync", render: renderDiffs },
  { id: "apparence", label: "Apparence", hint: "Thème clair, sombre ou automatique", icon: "palette", render: renderAppearance },
  { id: "application", label: "Application et mises à jour", hint: "Version, mises à jour, téléphone, mobile (à venir)", icon: "download", render: renderApplication },
  { id: "rapport", label: "Signaler un problème", hint: "Rapport de bug ou idée, à télécharger ou envoyer", icon: "alert", render: renderReports },
  { id: "compte", label: "Compte", hint: "Mot de passe, déconnexion", icon: "user", render: renderAccount },
  { id: "avance", label: "Avancé", hint: "Système, journal, intégrations", icon: "terminal", render: renderAdvanced },
];
const EXPERT_KEY = "mt4:expert";
export function isExpert() { try { return localStorage.getItem(EXPERT_KEY) === "1"; } catch { return false; } }
function setExpert(on) { try { if (on) localStorage.setItem(EXPERT_KEY, "1"); else localStorage.removeItem(EXPERT_KEY); } catch { /* indisponible */ } }

const wide = () => window.matchMedia("(min-width: 1024px)").matches;
let token = 0;

export function render(root, params, ctx) {
  const section = SECTIONS.find((s) => s.id === params.section) || null;
  const current = section || (wide() ? SECTIONS[0] : null);
  if (current) ctx.setTitle(`${current.label} · Paramètres`);

  const nav = h("nav", { class: "settings-nav", "aria-label": "Rubriques des paramètres" },
    h("ul", { class: "list" }, SECTIONS.map((s) => h("li", {},
      h("a", { class: "list-row settings-link", href: href("/parametres", s.id), "aria-current": current?.id === s.id ? "page" : null },
        h("span", { class: "settings-ico" }, icon(s.icon)),
        h("span", { class: "list-row-main" }, h("span", { text: s.label }), h("small", { text: s.hint })),
        icon("chevron-right", "ico-s settings-chevron"))))));

  const content = h("div", { class: "settings-content" });
  const layout = h("div", { class: ["settings-layout", current ? "has-section" : "is-index"] }, nav, content);
  root.append(h("div", { class: "page" },
    PageHead(current && !wide() ? { title: current.label, back: { href: "#/parametres", label: "Paramètres" } } : { title: "Paramètres" }),
    layout));
  if (current) drawSection(current, content);
  // Passage mobile ⇄ grand écran : la liste ou la rubrique doit rester cohérente.
  const mq = window.matchMedia("(min-width: 1024px)");
  const onChange = () => { if (!section) { root.replaceChildren(); render(root, params, ctx); } };
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

async function drawSection(section, content) {
  const mine = ++token;
  content.replaceChildren(Skeleton({ kind: "lines", count: 6 }));
  try {
    const nodes = await section.render(() => drawSection(section, content));
    if (mine !== token) return;
    content.replaceChildren(h("h2", { class: "sr-only", text: section.label }), ...[nodes].flat().filter(Boolean));
  } catch (error) {
    if (mine !== token) return;
    content.replaceChildren(ErrorState({ message: error.message, onRetry: () => drawSection(section, content) }));
  }
}

// ------------------------------------------------------------------ briques
function card(title, intro, ...children) {
  return h("section", { class: "card stack" },
    h("div", { class: "stack-s" }, h("h3", { text: title }), intro ? h("p", { class: "muted small", text: intro }) : null),
    ...children);
}
function form(onSubmit, ...children) {
  return h("form", { class: "stack", novalidate: false, on: { submit: (e) => { e.preventDefault(); onSubmit(new FormData(e.target), e.submitter, e.target); } } }, ...children);
}
const submit = (label = "Enregistrer") => Button({ label, variant: "primary", type: "submit" });
const numberInput = (name, value, attrs = {}) => input({ name, type: "number", inputmode: "decimal", step: "0.01", min: "0", value: value ?? "", ...attrs });
const toNumber = (v) => (v === null || v === "" ? null : Number(String(v).replace(",", ".")));

async function saveSettings(values, button, message = "Enregistré.") {
  return guard(button, async () => {
    const all = await send("/api/settings", "PUT", values);
    store.patchSettings(all);
    toast(message, { tone: "success" });
    return all;
  });
}

function copyField(value, label) {
  const field = input({ value, readonly: true, "aria-label": label });
  return h("div", { class: "row" }, h("div", { class: "grow" }, field),
    Button({ label: "Copier", icon: "copy", onClick: async () => {
      try { await navigator.clipboard.writeText(value); toast("Adresse copiée.", { tone: "success" }); } catch { field.select(); }
    } }));
}

// ------------------------------------------------------------------ Ma collection et données
/** Aperçu d'import : données personnelles qui seront reprises (lu, prix payé, emplacement, note). */
function personalLine(personal) {
  if (!personal) return null;
  const parts = [[personal.read, "marqué lu", "marqués lus"], [personal.paid, "prix payé", "prix payés"],
    [personal.location, "emplacement", "emplacements"], [personal.note, "note", "notes"]]
    .filter(([n]) => n).map(([n, one, many]) => plural(n, one, many));
  return parts.length ? h("li", {}, `Données personnelles reprises : ${parts.join(" · ")}`) : null;
}

async function renderData(redraw) {
  const [sources, status, gift, calendar] = await Promise.all([
    get("/api/sources"), store.loadStatus().catch(() => ({})), get("/api/gift").catch(() => ({})), get("/api/calendar").catch(() => ({})),
  ]);
  const c = sources.counts || {};
  const report = h("div", { class: "stack-s", "aria-live": "polite" });

  // Import : aperçu d'abord (aucune écriture), puis confirmation explicite.
  async function preview(run, label) {
    const r = await run({ preview: true });
    let unown = false;
    const lines = [
      h("li", {}, `${plural(r.added, "tome deviendra possédé", "tomes deviendront possédés")} · ${plural(r.already, "déjà possédé", "déjà possédés")}`),
      r.to_create?.length ? h("li", {}, `${plural(r.to_create.length, "série créée", "séries créées")} : ${r.to_create.slice(0, 6).map((x) => x.title).join(", ")}${r.to_create.length > 6 ? "…" : ""}`) : null,
      r.unmatched_count ? h("li", {}, `${plural(r.unmatched_count, "ligne non reconnue", "lignes non reconnues")} : ${r.unmatched.slice(0, 8).join(" · ")}`) : null,
      r.conflicts_count ? h("li", {}, `${plural(r.conflicts_count, "conflit")} : ${r.conflicts.slice(0, 8).join(" · ")}`) : null,
      personalLine(r.personal),
      r.personal_conflicts?.length ? h("li", {}, `${plural(r.personal_conflicts.length, "prix payé non importé", "prix payés non importés")} (déjà un autre montant) : ${r.personal_conflicts.slice(0, 4).join(" · ")}`) : null,
      r.ignored_columns?.length ? h("li", {}, `${plural(r.ignored_columns.length, "colonne non importée", "colonnes non importées")} : ${r.ignored_columns.join(", ")}`) : null,
    ];
    const modal = Modal({
      title: `Aperçu de l'import — ${label}`,
      content: h("div", { class: "stack" },
        Notice({ text: "Rien n'est encore enregistré. Vérifiez puis confirmez." }),
        h("ul", { class: "stack-s import-summary" }, lines),
        r.conflicts_count ? Check({ label: `Appliquer aussi les ${r.conflicts_count} « non possédé » (retire ces tomes de la collection)`, onChange: (v) => { unown = v; } }) : null),
      actions: [
        { label: "Annuler", variant: "ghost", value: false },
        { label: "Importer", variant: "primary", onClick: async (e, m) => {
          const done = await guard(e.currentTarget, () => run({ preview: false, unown }));
          if (!done) return;
          m.close(true);
          report.replaceChildren(Notice({ tone: done.unmatched_count || done.conflicts_count ? "warn" : "ok", text: done.summary || "Import terminé." }));
          toast("Import terminé.", { tone: "success" });
          store.revalidate({ delay: 0 });
        } },
      ],
    });
    return modal.closed;
  }

  const createBox = h("input", { type: "checkbox", name: "create", checked: true });
  const fileInput = h("input", { type: "file", accept: ".csv,.txt,.xlsx", class: "sr-only", id: "import-file" });
  fileInput.addEventListener("change", () => guard(null, async () => {
    const file = fileInput.files[0];
    fileInput.value = "";
    if (!file) return;
    const xlsx = file.name.toLowerCase().endsWith(".xlsx");
    const body = xlsx ? await file.arrayBuffer() : await file.text();
    const run = ({ preview: p, unown }) => request(`/api/import/${xlsx ? "xlsx" : "csv"}?create=${createBox.checked}&name=${encodeURIComponent(file.name.slice(0, 80))}${p ? "&preview=true" : ""}${unown ? "&allow_unown=true" : ""}`,
      { method: "POST", body, headers: { "Content-Type": xlsx ? "application/octet-stream" : "text/csv" } }).then((r) => r.json());
    await preview(run, file.name);
  }));
  const isbnArea = textarea({ name: "text", rows: "3", placeholder: "Un ISBN par ligne : ces tomes seront marqués possédés", minlength: "10" });

  const importCard = card("Importer", "Fichier CSV ou Excel (colonnes Série, Tome, ISBN, Possédé, Éditeur — par exemple l'export d'un autre site), ou simple liste d'ISBN.",
    h("div", { class: "btn-row" },
      h("label", { class: "btn btn--primary", for: "import-file" }, icon("upload"), "Choisir un fichier…"), fileInput,
      h("label", { class: "check" }, createBox, h("span", { text: "Créer les séries inconnues" }))),
    form((data, button) => {
      const text = String(data.get("text") || "").trim();
      if (text.length < 10) { toast("Collez au moins un ISBN.", { tone: "error" }); return; }
      guard(button, () => preview(({ preview: p }) => send(`/api/import/isbn${p ? "?preview=true" : ""}`, "POST", { text }), "liste d'ISBN"));
    }, Field({ label: "Liste d'ISBN", control: isbnArea }), h("div", {}, Button({ label: "Vérifier la liste", type: "submit" }))),
    report,
    sources.imports?.length ? h("details", { class: "disclosure" }, h("summary", { text: `Historique des imports (${sources.imports.length})` }),
      h("ul", { class: "list" }, sources.imports.map((i) => h("li", { class: "list-row" }, h("span", { class: "list-row-main" }, h("span", { text: i.label }), h("small", { text: `${dateTime(i.at)} · ${i.summary}` })))))) : null);

  const exportCard = card("Exporter", "Toute votre collection, réimportable ici ou ailleurs.",
    h("div", { class: "btn-row" },
      Button({ label: "Collection (CSV)", icon: "download", onClick: (e) => guard(e.currentTarget, () => download("/api/export/collection.csv", "collection.csv")) }),
      Button({ label: "Classeur Excel complet", icon: "download", onClick: (e) => guard(e.currentTarget, () => download("/api/export/workbook.xlsx", "collection.xlsx")) }),
      status.mail ? Button({ label: "Envoyer par e-mail", icon: "mail", onClick: () => mailDialog(status) }) : null),
    status.mail ? null : h("p", { class: "muted small", text: "Envoi par e-mail indisponible : aucun serveur d'envoi (SMTP) n'est configuré pour cette installation." }));

  const restoreInput = h("input", { type: "file", accept: "application/json,.json", class: "sr-only", id: "restore-file" });
  restoreInput.addEventListener("change", () => guard(null, async () => {
    const file = restoreInput.files[0];
    restoreInput.value = "";
    if (!file) return;
    const ok = await confirmDialog({ title: "Restaurer cette sauvegarde ?", text: `Vos données personnelles (liste d'achats, notes, exemplaires, prêts, saisies locales, réglages) seront remplacées par celles de « ${file.name} ».`, confirmLabel: "Restaurer", danger: true });
    if (!ok) return;
    const r = await request("/api/backup/restore", { method: "POST", body: await file.text(), headers: { "Content-Type": "application/json" } }).then((x) => x.json());
    const parts = Object.entries(r.restored || {}).filter(([, n]) => n).map(([k, n]) => `${k} ${n}`);
    toast(`Restauré : ${parts.join(", ") || "rien"}.`, { tone: "success" });
    await store.load({ force: true });
    redraw();
  }));
  const backupCard = card("Sauvegardes", "Tout ce qui est à vous tient dans la sauvegarde personnelle. Rangez-la où vous voulez (cloud, NAS…). Sauvegarde automatique chaque nuit si un dossier de sauvegarde est configuré sur le serveur.",
    h("div", { class: "btn-row" },
      Button({ label: "Sauvegarde personnelle (.json)", icon: "download", variant: "primary", onClick: (e) => guard(e.currentTarget, () => download("/api/backup/personal.json", "mangatrack-perso.json")) }),
      h("label", { class: "btn", for: "restore-file" }, icon("upload"), "Restaurer…"), restoreInput),
    h("details", { class: "disclosure" }, h("summary", { text: "Base complète (.db)" }),
      h("div", { class: "stack-s" },
        // Téléchargement par défaut expurgé (backup.sqlite_bytes(include_secrets=False), validation 4.0 P2).
        Notice({ tone: "info", text: "Copie de toute la base (catalogue, collection, dépenses, réglages), sans les secrets : compte et mot de passe, clé de session, webhook Discord, clés et jetons en sont retirés. Restaurée, elle ramène à l'assistant de première installation (compte à recréer)." }),
        h("div", {}, Button({ label: "Télécharger la base complète", icon: "download", onClick: (e) => guard(e.currentTarget, () => download("/api/backup/full.sqlite", "mangatrack.db")) })))));

  const shareCard = card("Partager", null,
    h("div", { class: "stack-s" }, h("h4", { text: "Liste cadeaux" }),
      h("p", { class: "muted small", text: "Une page en lecture seule, sans connexion, pour la famille et les amis : les éléments « À acheter » marqués cadeau, avec prix indicatif et liens boutiques." }),
      gift.token ? giftBlock(gift, redraw) : h("div", {}, Button({ label: "Créer la liste cadeaux", icon: "share", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/gift", "POST", { action: "create" }); redraw(); }) }))),
    h("hr"),
    h("div", { class: "stack-s" }, h("h4", { text: "Agenda des sorties" }),
      h("p", { class: "muted small", text: "Abonnez votre agenda (téléphone, Google Agenda, Outlook) aux sorties des séries suivies : mis à jour automatiquement." }),
      calendar.token ? calendarBlock(calendar.token, redraw) : h("div", {}, Button({ label: "Créer l'adresse d'abonnement", icon: "calendar", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/calendar", "POST", {}); redraw(); }) }))));

  const summary = Notice({ text: `Dans MangaTrack : ${plural(c.local_series || 0, "série créée", "séries créées")}, ${plural(c.local_follows || 0, "édition suivie", "éditions suivies")}, ${plural(c.local_possessions || 0, "tome possédé", "tomes possédés")}. Votre collection est la référence ; les sites externes ne sont que des sources facultatives.` });
  return [summary, importCard, exportCard, backupCard, shareCard];
}

function giftBlock(gift, redraw) {
  const url = `${location.origin}/gift/${gift.token}`;
  return h("div", { class: "stack-s" },
    form(async (data, button) => { await guard(button, () => send("/api/gift", "POST", { action: "title", title: String(data.get("title") || "") }), { success: "Titre enregistré." }); },
      h("div", { class: "row" }, h("div", { class: "grow" }, Field({ label: "Titre de la page", control: input({ name: "title", maxlength: "120", value: gift.title || "", placeholder: "Idées cadeaux mangas" }) })), h("div", { class: "self-end" }, Button({ label: "Renommer", type: "submit" })))),
    copyField(url, "Adresse de la liste cadeaux"),
    h("div", { class: "btn-row" },
      navigator.share ? Button({ label: "Partager", icon: "share", onClick: () => navigator.share({ title: gift.title || "Idées cadeaux mangas", url }).catch(() => {}) }) : null,
      Button({ label: "Aperçu", icon: "external", href: url, attrs: { target: "_blank", rel: "noopener" } }),
      Button({ label: "Nouvelle adresse", variant: "ghost", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/gift", "POST", { action: "create" }); redraw(); }) }),
      Button({ label: "Désactiver", variant: "danger", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/gift", "POST", { action: "disable" }); redraw(); }) })));
}

function calendarBlock(tokenValue, redraw) {
  const url = `${location.origin}/calendar/${tokenValue}.ics`;
  return h("div", { class: "stack-s" },
    copyField(url, "Adresse du calendrier"),
    h("div", { class: "btn-row" },
      Button({ label: "S'abonner", icon: "calendar", href: url.replace(/^https?:/, "webcal:") }),
      Button({ label: "Nouvelle adresse", variant: "ghost", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/calendar", "POST", {}); redraw(); }) }),
      Button({ label: "Désactiver", variant: "danger", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/calendar", "POST", { action: "disable" }); redraw(); }) })),
    h("p", { class: "muted small", text: "Adresse secrète : la partager donne accès au planning des sorties, rien d'autre. « Nouvelle adresse » invalide l'ancienne." }));
}

function mailDialog(status) {
  const to = input({ name: "to", type: "email", required: true, multiple: true, value: status.mail_default_to || "", autocomplete: "email" });
  const subject = input({ name: "subject", value: "Ma collection manga", maxlength: "200" });
  Modal({
    title: "Envoyer le classeur",
    content: h("div", { class: "stack" }, Field({ label: "Destinataire(s)", control: to, help: "Séparez plusieurs adresses par une virgule." }), Field({ label: "Objet", control: subject })),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Envoyer", variant: "primary", icon: "mail", onClick: async (e, m) => {
      const list = to.value.split(/[,;\s]+/).filter(Boolean);
      if (!list.length) { toast("Indiquez au moins une adresse.", { tone: "error" }); return; }
      const ok = await guard(e.currentTarget, () => send("/api/mail", "POST", { to: list, subject: subject.value || "Ma collection manga" }));
      if (ok) { m.close(true); toast("Classeur envoyé.", { tone: "success" }); }
    } }],
  });
}

// ------------------------------------------------------------------ Budget, prix et boutiques
async function renderPrices(redraw) {
  const st = store.settings();
  const expert = isExpert();

  const budget = card("Budget du mois", "Le montant que vous vous autorisez chaque mois. Les budgets annuels, exceptionnels et par série se règlent dans Achats › Budget.",
    form((data, button) => saveSettings({
      monthly_budget: toNumber(data.get("monthly_budget")) ?? 0, shipping_per_order: toNumber(data.get("shipping")) ?? 0,
      budget_strict: data.get("strict") === "on", budget_carry_over: data.get("carry") === "on",
    }, button, "Budget enregistré."),
    h("div", { class: "form-grid" },
      Field({ label: "Budget mensuel (€)", control: numberInput("monthly_budget", st.monthly_budget, { max: "100000" }) }),
      Field({ label: "Frais de port par commande (€)", control: numberInput("shipping", st.shipping_per_order, { max: "1000" }), help: "Ajoutés à chaque commande en ligne." })),
    h("div", { class: "stack-s" },
      Switch({ name: "strict", label: "Budget strict : signaler tout achat qui dépasse", checked: Boolean(st.budget_strict) }),
      Switch({ name: "carry", label: "Reporter le reste non dépensé sur le mois suivant", checked: Boolean(st.budget_carry_over) })),
    h("div", { class: "form-actions" }, submit())));

  const types = Object.entries(st.price_by_type || {});
  const defaults = card("Prix par défaut", "Un tome vaut le dernier prix neuf relevé en boutique, sinon le prix de son édition, sinon ces prix moyens. Sert à estimer la valeur et le coût pour compléter — jamais confondu avec ce que vous avez payé.",
    form(async (data, button) => {
      const byType = Object.fromEntries(types.map(([k]) => [k, toNumber(data.get(`type:${k}`)) ?? 0]));
      const ok = await saveSettings({
        price_by_type: byType, price_default: toNumber(data.get("default")) ?? 0, price_special: toNumber(data.get("special")) ?? 0,
        used_ratio: toNumber(data.get("ratio")) ?? 0,
        special_keywords: String(data.get("keywords") || "").split(",").map((s) => s.trim()).filter(Boolean),
      }, button, "Prix enregistrés : valeurs recalculées.");
      if (ok) store.load({ force: true }).catch(() => {});
    },
    h("div", { class: "form-grid form-grid--compact" },
      types.map(([k, v]) => Field({ label: `${k} (€)`, control: numberInput(`type:${k}`, v) })),
      Field({ label: "Autres types (€)", control: numberInput("default", st.price_default) }),
      Field({ label: "Éditions spéciales (€)", control: numberInput("special", st.price_special) }),
      Field({ label: "Coefficient occasion", control: numberInput("ratio", st.used_ratio, { max: "2" }), help: "0,55 = un tome d'occasion vaut 55 % du neuf." }),
      Field({ label: "Mots-clés « édition spéciale »", control: input({ name: "keywords", value: (st.special_keywords || []).join(", ") }), help: "Séparés par des virgules.", full: true })),
    h("div", { class: "form-actions" }, submit())));

  // Prix par éditeur : lignes modifiables.
  const publishers = [...new Set(store.editions().map((e) => e.publisher).filter(Boolean))].sort((a, b) => a.localeCompare(b, "fr"));
  const rows = Object.entries(st.price_by_publisher || {});
  const pubList = h("div", { class: "stack-s" });
  const pubRow = (name = "", price = "") => {
    const row = h("div", { class: "row pub-row" },
      h("div", { class: "grow" }, select({ name: "publisher", value: name, "aria-label": "Éditeur" }, [["", "Choisir un éditeur…"], ...[...new Set([name, ...publishers].filter(Boolean))].map((p) => [p, p])])),
      h("div", { class: "pub-price" }, numberInput("price", price, { "aria-label": "Prix unitaire (€)" })),
      Button({ label: "Retirer", icon: "trash", variant: "ghost", iconOnly: true, onClick: () => row.remove() }));
    return row;
  };
  rows.forEach(([n, p]) => pubList.append(pubRow(n, p)));
  const byPublisher = card("Prix par éditeur", "Prix unitaire appliqué aux éditions d'un éditeur quand aucun prix plus précis n'est connu.",
    form(async (_data, button, el) => {
      const values = {};
      el.querySelectorAll(".pub-row").forEach((row) => {
        const name = row.querySelector("[name=publisher]").value;
        const price = toNumber(row.querySelector("[name=price]").value);
        if (name && price !== null) values[name] = price;
      });
      const ok = await saveSettings({ price_by_publisher: values }, button, "Prix par éditeur enregistrés.");
      if (ok) store.load({ force: true }).catch(() => {});
    }, pubList,
    h("div", { class: "form-actions" }, Button({ label: "Ajouter un éditeur", icon: "plus", onClick: () => pubList.append(pubRow()) }),
      Button({ label: "Proposer depuis mes prix payés", icon: "euro", variant: "ghost", onClick: (e) => learnPrices(e.currentTarget, redraw) }), submit())));

  const shops = (st.shops || []).map((s) => ({ ...s }));
  const shopList = h("ul", { class: "list" });
  const drawShops = () => shopList.replaceChildren(...shops.map((s, i) => h("li", { class: "list-row" },
    h("span", { class: "list-row-main" }, h("span", { text: s.name }),
      h("span", { class: "row" }, Tag(s.condition === "occasion" ? "Occasion" : "Neuf", { tone: s.condition === "occasion" ? "loan" : "owned", icon: s.condition === "occasion" ? "refresh" : "package" }),
        s.auto ? Tag("Relevé de prix", { tone: "brand", icon: "euro" }) : null, s.preview ? Tag("Aperçu", { icon: "search" }) : null,
        s.search_url ? Tag("Recherche directe", { icon: "store" }) : null)),
    Button({ label: `Modifier ${s.name}`, icon: "edit", variant: "ghost", iconOnly: true, onClick: () => editShop(shops, i, drawShops, expert) }))));
  drawShops();
  const shopsCard = card("Boutiques", "Liens « Où l'acheter » des fiches, relevés de prix et recherche directe du mode magasin. {isbn}, {isbn10} et {query} (série + tome, ou saisie en magasin) sont remplacés dans l'adresse.",
    shopList,
    h("div", { class: "form-actions" },
      Button({ label: "Ajouter une boutique", icon: "plus", onClick: () => { shops.push({ id: `boutique${shops.length + 1}`, name: "Nouvelle boutique", condition: "neuf", url: "https://", auto: false, preview: "", browser_ua: false }); editShop(shops, shops.length - 1, drawShops, expert, true); } }),
      Button({ label: "Enregistrer les boutiques", variant: "primary", onClick: (e) => saveShops(shops, e.currentTarget, redraw) })));
  // Favori « Envoyer à MangaTrack » (capture de prix par la page consultée, confirmée dans #/capture).
  return [budget, await referenceCard(st), defaults, byPublisher, shopsCard, BookmarkletCard()];
}

/** Barème de la valeur estimée (price_reference) : prix public neuf moyen d'un tome par catégorie.
 *  Libellés et date : GET /api/valuation (reference_labels, reference_date) ; « Rétablir » = PUT {price_reference: {}}
 *  (le serveur complète un barème partiel par les valeurs par défaut). */
async function referenceCard(st) {
  const info = await get("/api/valuation", { noQueue: true }).catch(() => null);
  const current = { ...(info?.reference || {}), ...(st.price_reference || {}) };
  const labels = info?.reference_labels || Object.fromEntries(Object.keys(current).map((k) => [k, k]));
  const keys = Object.keys(labels);
  const fields = keys.map((k) => Field({ label: `${labels[k]} (€)`, control: numberInput(`ref:${k}`, current[k], { min: "0.01", max: "1000", required: true }) }));
  const status = h("p", { class: "muted xs", dataset: { testid: "bareme-date" }, text: info?.reference_date
    ? `Valeurs par défaut du ${date(info.reference_date)}.` : info ? "Barème modifié par vous." : "" });
  const reset = Button({ label: "Rétablir les valeurs par défaut", icon: "refresh", variant: "ghost", onClick: async (event) => {
    const button = event.currentTarget;
    if (!await confirmDialog({ title: "Rétablir le barème par défaut ?", text: "Vos prix de référence sont remplacés par les valeurs par défaut. Les prix observés (boutiques, Google Books) ne changent pas.", confirmLabel: "Rétablir" })) return;
    const all = await saveSettings({ price_reference: {} }, button, "Barème par défaut rétabli.");
    if (all) { const now = await get("/api/valuation", { noQueue: true }).catch(() => null); fill(all.price_reference || {}, now?.reference_date); }
  } });
  const el = form(async (data, button, formEl) => {
    const values = {};
    const bad = [];
    for (const k of keys) {
      const control = formEl.elements[`ref:${k}`];
      const n = toNumber(data.get(`ref:${k}`));
      const ok = n !== null && Number.isFinite(n) && n > 0 && n <= 1000;
      control.setAttribute("aria-invalid", String(!ok));
      if (ok) values[k] = Math.round(n * 100) / 100; else bad.push(labels[k]);
    }
    if (bad.length) { toast(`Prix de référence entre 0,01 et 1 000 € : ${bad.join(", ")}.`, { tone: "error" }); return; }
    const all = await saveSettings({ price_reference: values }, button, "Barème enregistré : valeur estimée recalculée.");
    if (all) { const now = await get("/api/valuation", { noQueue: true }).catch(() => null); fill(all.price_reference || values, now?.reference_date); }
  },
  h("div", { class: "form-grid form-grid--compact" }, fields), status,
  h("div", { class: "form-actions" }, reset, submit()));
  el.setAttribute("novalidate", "");
  function fill(values, refDate) {
    for (const k of keys) {
      const control = el.elements[`ref:${k}`];
      if (control && values[k] != null) { control.value = values[k]; control.removeAttribute("aria-invalid"); }
    }
    status.textContent = refDate ? `Valeurs par défaut du ${date(refDate)}.` : "Barème modifié par vous.";
  }
  return h("section", { class: "card stack", dataset: { testid: "bareme" } },
    h("div", { class: "stack-s" }, h("h3", { text: "Barème de la valeur estimée" }),
      h("p", { class: "muted small", text: "Une estimation, modifiable : le prix public neuf moyen d'un tome par catégorie. Il ne sert qu'à la « valeur actuelle estimée » des tomes sans prix observé (boutique configurée, puis Google Books) ; il n'entre jamais dans ce que vous avez payé." }),
      h("p", { class: "muted xs", text: "Valeurs par défaut : ordre de grandeur des prix publics constatés en France, sans source officielle." })),
    el);
}

function editShop(shops, index, redrawList, expert, isNew = false) {
  const s = shops[index];
  const f = {
    name: input({ name: "name", value: s.name, required: true, maxlength: "60" }),
    id: input({ name: "id", value: s.id, required: true, pattern: "[a-z0-9_\\-]{1,40}", maxlength: "40" }),
    condition: select({ name: "condition", value: s.condition }, [["neuf", "Neuf"], ["occasion", "Occasion"]]),
    url: input({ name: "url", type: "url", value: s.url, required: true, maxlength: "500" }),
    buy: input({ name: "buy_url", type: "url", value: s.buy_url || "", maxlength: "500", placeholder: "facultatif" }),
    preview: select({ name: "preview", value: s.preview || "" }, [["", "Lien seul"], ["jsonld", "Aperçu : données produit"], ["vinted", "Aperçu : Vinted"]]),
    search: input({ name: "search_url", type: "url", value: s.search_url || "", maxlength: "500", placeholder: "https://exemple.fr/recherche?q={query}" }),
  };
  const auto = h("input", { type: "checkbox", checked: Boolean(s.auto) });
  const ua = h("input", { type: "checkbox", checked: Boolean(s.browser_ua) });
  Modal({
    title: isNew ? "Nouvelle boutique" : `Modifier ${s.name}`,
    content: h("div", { class: "stack" },
      Field({ label: "Nom", control: f.name }),
      Field({ label: "Adresse de recherche", control: f.url, help: "Ex. https://exemple.fr/recherche?q={isbn}" }),
      Field({ label: "Fiche produit directe", control: f.buy, help: "Facultatif, avec {isbn}, {isbn10} ou {asin} (Amazon : …/dp/{asin})." }),
      Field({ label: "Recherche directe (mode magasin)", control: f.search, help: "{query} = titre ou ISBN saisi en magasin. Laisser vide = pas de recherche directe (lien seulement). Un site qui refuse la lecture automatique reste un simple lien." }),
      h("div", { class: "form-grid" }, Field({ label: "État", control: f.condition }), Field({ label: "Aperçu des résultats", control: f.preview })),
      h("label", { class: "check" }, auto, h("span", { text: "Relevé de prix automatique" })),
      expert ? h("label", { class: "check" }, ua, h("span", { text: "Se présenter comme un navigateur (certains sites refusent sinon)" })) : null,
      expert ? Field({ label: "Identifiant technique", control: f.id }) : null),
    actions: [
      isNew ? null : { label: "Supprimer", variant: "danger", icon: "trash", onClick: (_e, m) => { shops.splice(index, 1); m.close(); redrawList(); toast("Boutique retirée : pensez à enregistrer."); } },
      { label: "Annuler", variant: "ghost", onClick: (_e, m) => { if (isNew) { shops.splice(index, 1); } m.close(); redrawList(); } },
      { label: "Valider", variant: "primary", onClick: (_e, m) => {
        if (!f.url.value.startsWith("https://") || f.url.value.length < 10) { toast("L'adresse doit commencer par https://", { tone: "error" }); return; }
        const search = f.search.value.trim();
        if (search && (!search.startsWith("https://") || !/\{(query|isbn)\}/.test(search))) { f.search.setAttribute("aria-invalid", "true"); toast("Recherche directe : adresse en https:// contenant {query}.", { tone: "error" }); return; }
        const id = (expert ? f.id.value : s.id).trim().toLowerCase().replace(/[^a-z0-9_-]/g, "-").slice(0, 40) || `boutique${index + 1}`;
        shops[index] = { ...s, id, name: f.name.value.trim() || s.name, condition: f.condition.value, url: f.url.value.trim(),
          buy_url: f.buy.value.trim() || undefined, search_url: search, preview: f.preview.value, auto: auto.checked, browser_ua: expert ? ua.checked : Boolean(s.browser_ua) };
        m.close(); redrawList(); toast("Modifié : pensez à enregistrer les boutiques.");
      } },
    ].filter(Boolean),
  });
}

async function saveShops(shops, button, redraw) {
  // search_url toujours envoyée ("" = pas de recherche directe) : sinon le serveur reprendrait la valeur par défaut.
  const clean = shops.filter((s) => s.id && s.url?.length > 8).map(({ id, name, condition, url, auto, preview, browser_ua, buy_url, search_url }) =>
    ({ id, name, condition, url, auto: Boolean(auto), preview: preview || "", browser_ua: Boolean(browser_ua), ...(buy_url ? { buy_url } : {}), search_url: search_url || "" }));
  const ok = await saveSettings({ shops: clean }, button, "Boutiques enregistrées.");
  if (ok) redraw();
}

// ------------------------------------------------------------------ Notifications
async function renderNotifications(redraw) {
  const status = await store.loadStatus({ force: true });
  const st = store.settings();
  const acc = status.account || {};
  const discord = card("Discord", "Rappels de sortie, nouveaux tomes annoncés et récapitulatif du budget, dans un salon Discord.",
    h("div", { class: "row" }, status.discord ? Tag("Webhook configuré", { tone: "read", icon: "check" }) : Tag("Webhook absent", { tone: "unreleased", icon: "info" }),
      acc.discord_locked ? Tag("Défini par le déploiement", { icon: "shield" }) : null),
    acc.discord_locked ? null : form(async (data, button) => {
      const value = String(data.get("discord") || "").trim();
      if (!value) { toast("Collez l'adresse du webhook.", { tone: "error" }); return; }
      const ok = await guard(button, () => send("/api/account/integrations", "PUT", { discord_webhook: value }), { success: "Webhook enregistré." });
      if (ok) { await store.loadStatus({ force: true }); redraw(); }
    }, Field({ label: "Adresse du webhook", control: input({ name: "discord", type: "url", autocomplete: "off", placeholder: status.discord ? "Configuré — collez une nouvelle adresse pour le remplacer" : "https://discord.com/api/webhooks/…" }), help: "Discord › Paramètres du salon › Intégrations › Webhooks." }),
    h("div", { class: "form-actions" }, submit(status.discord ? "Remplacer" : "Enregistrer"),
      status.discord ? Button({ label: "Retirer le webhook", variant: "danger", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/account/integrations", "PUT", { discord_webhook: "" }); await store.loadStatus({ force: true }); redraw(); }, { success: "Webhook retiré." }) }) : null)),
    h("hr"),
    form((data, button) => saveSettings({
      notify_enabled: data.get("enabled") === "on", notify_new_volumes: data.get("newvol") === "on",
      notify_days_before: String(data.get("days") || "").split(/[,;\s]+/).filter(Boolean).map(Number).filter((n) => Number.isInteger(n) && n >= 0 && n <= 60),
      upcoming_days: Number(data.get("upcoming")) || 90,
    }, button, "Notifications enregistrées."),
    h("div", { class: "stack-s" },
      Switch({ name: "enabled", label: "Alertes de sortie", checked: Boolean(st.notify_enabled) }),
      Switch({ name: "newvol", label: "Nouveaux tomes annoncés", checked: Boolean(st.notify_new_volumes) })),
    h("div", { class: "form-grid" },
      Field({ label: "Rappels (jours avant la sortie)", control: input({ name: "days", value: (st.notify_days_before || []).join(", "), placeholder: "7, 0" }), help: "0 = le jour même. Séparés par des virgules." }),
      Field({ label: "Horizon des sorties à venir (jours)", control: input({ name: "upcoming", type: "number", min: "1", max: "730", value: st.upcoming_days ?? 90 }) })),
    h("div", { class: "form-actions" }, submit())),
    h("div", { class: "btn-row" }, [["test", "Envoyer un message de test", "bell"], ["releases", "Envoyer les alertes dues", "calendar"], ["budget", "Récapitulatif du budget", "euro"]].map(([action, label, ico]) =>
      Button({ label, icon: ico, size: "small", attrs: { disabled: !status.discord, title: status.discord ? null : "Configurez d'abord le webhook" },
        onClick: (e) => guard(e.currentTarget, async () => { const r = await send(`/api/notify/${action}`, "POST", {}); toast(`${plural(r.sent ?? 0, "message envoyé", "messages envoyés")}.`, { tone: "success" }); }) }))));

  const mail = card("E-mail", "Envoi du classeur de votre collection par e-mail.",
    status.mail
      ? h("div", { class: "stack-s" }, Tag("Serveur d'envoi configuré", { tone: "read", icon: "check" }),
        status.mail_default_to ? h("p", { class: "small" }, "Destinataire par défaut : ", h("strong", { text: status.mail_default_to })) : null,
        h("div", {}, Button({ label: "Envoyer le classeur maintenant", icon: "mail", onClick: () => mailDialog(status) })))
      : Notice({ text: "Aucun serveur d'envoi (SMTP) n'est configuré. Il se règle par les variables de déploiement de l'installation (voir docs/configuration.md)." }));
  return [discord, mail];
}

// ------------------------------------------------------------------ Connecteurs
async function renderConnectors(redraw) {
  const [list, sources, status] = await Promise.all([get("/api/connectors"), get("/api/sources"), store.loadStatus().catch(() => ({}))]);
  const expert = isExpert();
  const intro = Notice({ text: "Tous facultatifs : votre collection, vos achats et votre budget fonctionnent sans eux, même sans Internet. Un connecteur désactivé ne fait aucune requête." });
  const rows = h("ul", { class: "list" }, list.map((c) => {
    const health = c.last_error && (!c.last_ok || c.last_error_at > c.last_ok)
      ? Tag("Erreur récente", { tone: "missing", icon: "alert", title: c.last_error })
      : c.last_ok ? Tag("Fonctionne", { tone: "read", icon: "check", title: `Dernier succès : ${dateTime(c.last_ok)}` }) : null;
    return h("li", { class: "list-row connector-row" },
      h("span", { class: "list-row-main" },
        h("span", { class: "row" }, h("strong", { text: c.name }), c.enabled ? health : null),
        h("small", { text: c.capabilities.map((x) => x.label).join(" · ") }),
        expert ? h("small", { text: c.terms }) : null),
      Switch({ label: c.enabled ? "Actif" : "Inactif", checked: c.enabled, onChange: (checked, e) => guard(null, async () => {
        e.target.disabled = true;
        try { await send(`/api/connectors/${encodeURIComponent(c.id)}`, "PUT", { enabled: checked }); } finally { e.target.disabled = false; }
        toast(`${c.name} ${checked ? "activé" : "désactivé"}.`, { tone: "success" });
        redraw();
      }) }));
  }));
  const parts = [intro, card("Sources de données", null, rows)];

  const mc = sources.mangacollec || {};
  const counts = sources.counts || {};
  if (mc.enabled || counts.mangacollec_possessions) {
    parts.push(card("MangaCollec", "Importer et synchroniser un profil public MangaCollec.",
      h("div", { class: "row" }, mc.enabled ? Tag("Source active", { tone: "read", icon: "check" }) : Tag("Source désactivée", { tone: "unreleased", icon: "info" }),
        h("span", { class: "muted small", text: `${mc.user ? `Profil ${mc.user}` : "Aucun profil"} · ${plural(counts.mangacollec_possessions || 0, "tome")} · synchronisé ${date(mc.last_sync)}` })),
      status.account?.user_locked ? null : form(async (data, button) => {
        const ok = await guard(button, () => send("/api/account/integrations", "PUT", { mangacollec_user: String(data.get("mc") || "").trim() }), { success: "Profil enregistré." });
        if (ok) redraw();
      }, h("div", { class: "row" }, h("div", { class: "grow" }, Field({ label: "Pseudo MangaCollec", control: input({ name: "mc", value: status.user || "", required: true, pattern: "[\\w.\\-]+", maxlength: "60" }) })), h("div", { class: "self-end" }, submit()))),
      h("div", { class: "btn-row" },
        Button({ label: "Adopter en local", icon: "download", variant: "primary", title: "Copie suivis et possessions dans votre collection : vous pourrez ensuite désactiver MangaCollec sans rien perdre.",
          onClick: (e) => guard(e.currentTarget, async () => { const r = await send("/api/sources/mangacollec/adopt", "POST", {}); toast(`Adopté : ${r.summary}.`, { tone: "success" }); await store.load({ force: true }); redraw(); }) }),
        mc.enabled ? Button({ label: "Synchroniser…", icon: "sync", attrs: { "aria-haspopup": "menu" }, onClick: (e) => syncMenu(e.currentTarget) }) : null,
        mc.enabled ? Button({ label: "Voir les écarts", icon: "list", href: "#/parametres/ecarts" }) : null,
        Button({ label: mc.enabled ? "Désactiver la source" : "Réactiver la source", variant: mc.enabled ? "danger" : "secondary", onClick: async (e) => {
          if (mc.enabled && !await confirmDialog({ title: "Désactiver MangaCollec ?", text: "Sans « Adopter en local » au préalable, ses tomes disparaissent de la collection (réversible en réactivant).", confirmLabel: "Désactiver", danger: true })) return;
          await guard(e.currentTarget, async () => { await send("/api/sources/mangacollec", "PUT", { enabled: !mc.enabled }); await store.load({ force: true }); redraw(); });
        } }))));
  }
  return parts;
}

// ------------------------------------------------------------------ Écarts entre sources
// GET /api/sources/diff, POST /api/sources/diff/decisions (app/sources_diff.py). Rien n'est écrit
// sur les sites : « Garder MangaTrack » met l'écart dans la liste à reporter, que la synchronisation
// suivante vérifie et ferme d'elle-même.
function diffLabel(item) {
  const where = [item.series_title, item.edition_title].filter(Boolean).join(" — ");
  if (item.kind === "volume") return `${where} — t. ${item.number ?? "?"}`;
  if (item.kind === "box") return `${where} — ${item.box_title}`;
  return `${where} — suivi de l'édition`;
}

const refOf = (item) => ({ kind: item.kind, ref_id: item.ref_id });

async function decideDiffs(button, source, choice, items, redraw) {
  const r = await guard(button, () => send("/api/sources/diff/decisions", "POST", { source: source.id, choice, items: items.map(refOf) }));
  if (!r) return;
  const notes = [];
  if (r.not_pushable) notes.push(`${plural(r.not_pushable, "élément créé", "éléments créés")} dans MangaTrack, absent${r.not_pushable > 1 ? "s" : ""} de ${source.name}`);
  if (r.skipped) notes.push(`${plural(r.skipped, "écart déjà résolu", "écarts déjà résolus")}`);
  toast(`${plural(r.applied, "écart traité", "écarts traités")}${notes.length ? ` (${notes.join(", ")})` : ""}.`, { tone: "success" });
  if (choice === "source") await store.load({ force: true });
  window.dispatchEvent(new CustomEvent("mt4:diffs")); // pastille du menu latéral
  redraw();
}

/** Report guidé : une série à la fois (ouvrir la page du site, valider, suivante), puis synchronisation
    de vérification. Rien n'est écrit sur le site par MangaTrack : c'est vous, connecté, qui validez. */
function ReportGuide(source, verify, redraw) {
  const groups = source.outgoing;
  let i = 0;
  const box = h("div", { class: "stack-s" });
  const open = (group) => { if (group?.url) window.open(group.url, "_blank", "noopener,noreferrer"); };
  function draw() {
    if (i >= groups.length) {
      box.replaceChildren(
        h("p", { class: "small" }, h("strong", { text: "Tout est reporté. " }), `Lancez la vérification : MangaTrack relit ${source.name} et confirme chaque changement.`),
        h("div", { class: "btn-row" },
          Button({ label: "Synchroniser pour vérifier", icon: "sync", variant: "primary", onClick: () => verify.click() }),
          Button({ label: "Recommencer", variant: "ghost", onClick: () => { i = 0; draw(); } })));
      return;
    }
    const group = groups[i];
    box.replaceChildren(
      h("p", { class: "small muted", text: `Série ${i + 1} sur ${groups.length}` }),
      Meter({ value: i, max: groups.length, label: `${i} séries reportées sur ${groups.length}` }),
      h("p", {}, h("strong", { text: group.series_title })),
      h("ul", { class: "small report-guide-lines" }, group.lines.map((line) => h("li", { text: line }))),
      h("div", { class: "btn-row" },
        group.url ? Button({ label: `Ouvrir sur ${source.name}`, icon: "external", onClick: () => open(group) }) : h("span", { class: "small muted", text: "Pas de lien direct : cherchez la série sur le site." }),
        Button({ label: "C'est fait, suivante", icon: "check", variant: "primary", onClick: () => { i += 1; draw(); open(groups[i]); } }),
        Button({ label: "Passer", variant: "ghost", onClick: () => { i += 1; draw(); } })));
  }
  draw();
  open(groups[0]);
  return h("section", { class: "card report-guide-card", "aria-live": "polite" }, h("h3", { text: `Mise à jour de ${source.name}` }), box);
}

async function renderDiffs(redraw) {
  const data = await get("/api/sources/diff");
  const parts = [Notice({ text: "MangaTrack compare votre collection à la dernière lecture de chaque site synchronisé. Rien n'est écrit sur les sites : les changements à reporter sont listés avec un lien, puis la synchronisation suivante vérifie qu'ils sont faits." })];
  for (const source of data.sources) {
    if (!source.available) {
      parts.push(card(source.name, source.reason, h("div", {}, Button({ label: "Gérer les connecteurs", icon: "plug", href: "#/parametres/connecteurs" }))));
      continue;
    }
    const synced = source.last_sync ? `Dernière lecture ${dateTime(source.last_sync)}.` : "Jamais lu.";
    const verify = Button({ label: "Synchroniser pour vérifier", icon: "sync", onClick: (e) => guard(e.currentTarget, async () => {
      await send("/api/sync", "POST", { mode: "rapide" });
      window.dispatchEvent(new CustomEvent("mt4:sync"));
      toast("Synchronisation lancée : rouvrez cette page à la fin pour voir les reports vérifiés.");
    }) });

    if (!source.counts.total) {
      parts.push(card(source.name, synced, h("div", { class: "row" }, Tag("Identique à MangaTrack", { tone: "read", icon: "check" })), h("div", {}, verify)));
      continue;
    }

    // À reporter sur le site : une ligne par série, lien direct vers sa page.
    if (source.outgoing.length) {
      const pushed = source.items.filter((i) => i.decision === "push");
      const update = Button({ label: `Mettre à jour ${source.name}`, icon: "upload", variant: "primary", onClick: async () => {
        const n = source.outgoing.length;
        if (!await confirmDialog({ title: `Voulez-vous mettre à jour ${source.name} ?`,
          text: `${plural(n, "série à modifier", "séries à modifier")}. MangaTrack ouvre chaque page ${source.name} dans un nouvel onglet, connecté avec votre compte : vous validez le changement, puis « C'est fait, suivante ». À la fin, la synchronisation vérifie que tout est bien reporté.`,
          confirmLabel: "Oui, mettre à jour" })) return;
        reportGuide.replaceChildren(ReportGuide(source, verify, redraw));
        reportGuide.hidden = false;
        reportGuide.scrollIntoView({ block: "nearest" });
      } });
      const reportGuide = h("div", { class: "report-guide", hidden: true });
      parts.push(card(`À reporter sur ${source.name} (${source.counts.push})`,
        `Cliquez sur « Mettre à jour ${source.name} » : chaque page à modifier s'ouvre à tour de rôle, puis la synchronisation retire de la liste ce qui est fait.`,
        h("div", { class: "btn-row" }, update), reportGuide,
        h("ul", { class: "list" }, source.outgoing.map((group) => h("li", { class: "list-row outbox-row" },
          h("span", { class: "list-row-main" }, h("strong", { text: group.series_title }), ...group.lines.map((line) => h("small", { text: line }))),
          h("div", { class: "btn-row" },
            group.url ? Button({ label: `Ouvrir sur ${source.name}`, icon: "external", size: "small", href: group.url, attrs: { target: "_blank", rel: "noopener noreferrer" } }) : null,
            Button({ label: "Annuler", variant: "ghost", size: "small", onClick: (e) => decideDiffs(e.currentTarget, source, "reset", pushed.filter((i) => (i.series_id || "") === (group.series_id || "")), redraw) }))))),
        h("div", {}, verify)));
    }

    // Écarts à arbitrer : sélection puis choix commun.
    const open = source.items.filter((i) => !i.decision);
    if (open.length) {
      const checks = open.map((item) => ({ item, box: h("input", { type: "checkbox" }) }));
      const selected = () => checks.filter((c) => c.box.checked).map((c) => c.item);
      const act = (choice) => async (e) => {
        const items = selected();
        if (!items.length) { toast("Cochez au moins un écart."); return; }
        if (choice === "source") {
          const lost = items.filter((i) => i.mangatrack && !i.source).length;
          if (lost && !await confirmDialog({ title: `Reprendre ${source.name} ?`, text: `${plural(lost, "élément sera retiré", "éléments seront retirés")} de MangaTrack pour correspondre à ${source.name}.`, confirmLabel: "Reprendre", danger: true })) return;
        }
        decideDiffs(e.currentTarget, source, choice, items, redraw);
      };
      const all = Check({ label: "Tout sélectionner", onChange: (checked) => { for (const c of checks) c.box.checked = checked; } });
      parts.push(card(`Écarts à arbitrer avec ${source.name} (${open.length})`, synced,
        h("div", { class: "btn-row" }, all),
        h("ul", { class: "list" }, checks.map(({ item, box }) => h("li", { class: "list-row" },
          h("label", { class: "check" }, box, h("span", { class: "list-row-main" },
            h("strong", { text: diffLabel(item) }),
            h("small", { text: `MangaTrack : ${item.mangatrack_label} · ${source.name} : ${item.source_label}` }))),
          item.series_removed ? Tag("Série retirée", { tone: "unreleased", title: "Série retirée de votre collection MangaTrack" }) : null,
          item.pushable ? null : Tag(`Absent de ${source.name}`, { tone: "missing", title: "Créé dans MangaTrack : ne peut pas être reporté" })))),
        h("div", { class: "btn-row" },
          Button({ label: "Garder MangaTrack", icon: "check", variant: "primary", title: `Ajoute à la liste « À reporter sur ${source.name} »`, onClick: act("push") }),
          Button({ label: `Reprendre ${source.name}`, icon: "download", title: `MangaTrack prend la valeur de ${source.name}`, onClick: act("source") }),
          Button({ label: "Ignorer", variant: "ghost", title: "Écart assumé : il n'est plus proposé", onClick: act("ignore") }))));
    }

    const ignored = source.items.filter((i) => i.decision === "ignore");
    if (ignored.length) {
      parts.push(card(`Écarts ignorés (${ignored.length})`, null,
        h("ul", { class: "list" }, ignored.map((item) => h("li", { class: "list-row" },
          h("span", { class: "list-row-main" }, h("span", { text: diffLabel(item) }),
            h("small", { text: `MangaTrack : ${item.mangatrack_label} · ${source.name} : ${item.source_label}` })),
          Button({ label: "Ne plus ignorer", variant: "ghost", size: "small", onClick: (e) => decideDiffs(e.currentTarget, source, "reset", [item], redraw) }))))));
    }
  }
  return parts;
}

/** Choix du mode de synchronisation ; la fin est signalée par main.js (événement mt4:sync). */
export function syncMenu(anchor) {
  const run = (mode, label) => guard(anchor, async () => {
    await send("/api/sync", "POST", { mode });
    window.dispatchEvent(new CustomEvent("mt4:sync"));
    toast(`Synchronisation ${label} lancée : un message s'affichera à la fin.`);
  });
  Menu(anchor, [
    { label: "Rapide", hint: "Possessions et nouveautés seulement", icon: "sync", onClick: () => run("rapide", "rapide") },
    { label: "Complète", hint: "Possessions, éditions et tomes", icon: "refresh", onClick: () => run("complet", "complète") },
    { label: "Tout relire", hint: "Ignore le cache : plus long", icon: "download", onClick: () => run("force", "intégrale") },
  ]);
}

/** Prix moyens proposés depuis les prix payés et relevés (GET /api/prices/learn) ; rien n'est écrit sans validation. */
async function learnPrices(button, redraw) {
  const r = await guard(button, () => get("/api/prices/learn"));
  if (!r) return;
  const rows = [...r.publishers.map((x) => ({ ...x, kind: "publisher" })), ...r.types.map((x) => ({ ...x, kind: "type" }))];
  if (!rows.length) {
    toast(`Pas assez de prix connus : il faut au moins ${r.min_samples} prix payés ou relevés par éditeur ou par type (${plural(r.samples, "prix connu", "prix connus")}).`);
    return;
  }
  const checks = rows.map((x) => ({ x, box: h("input", { type: "checkbox", checked: x.current == null || Math.abs(x.current - x.median) >= 0.01 }) }));
  Modal({
    title: "Prix proposés depuis vos achats",
    content: h("div", { class: "stack" },
      h("p", { class: "muted small", text: `Médiane de ${plural(r.samples, "prix payé ou relevé", "prix payés ou relevés")} (neuf, hors éditions spéciales). Cochez les prix à appliquer.` }),
      h("ul", { class: "list" }, checks.map(({ x, box }) => h("li", { class: "list-row" },
        h("label", { class: "check" }, box, h("span", { text: `${x.kind === "type" ? "Type" : "Éditeur"} ${x.name} : ${x.median.toFixed(2).replace(".", ",")} €` })),
        h("small", { class: "muted", text: `${plural(x.samples, "prix")}${x.current != null ? ` · actuel ${Number(x.current).toFixed(2).replace(".", ",")} €` : ""}` }))))),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Appliquer", variant: "primary", onClick: async (e, modal) => {
      const st = store.settings();
      const byPub = { ...(st.price_by_publisher || {}) };
      const byType = { ...(st.price_by_type || {}) };
      for (const { x, box } of checks) if (box.checked) (x.kind === "type" ? byType : byPub)[x.name] = x.median;
      const ok = await saveSettings({ price_by_publisher: byPub, price_by_type: byType }, e.currentTarget, "Prix appliqués : valeurs recalculées.");
      if (ok) { modal.close(true); store.load({ force: true }).catch(() => {}); redraw(); }
    } }],
  });
}

// ------------------------------------------------------------------ Apparence
async function renderAppearance() {
  const current = window.Theme?.get?.() || "auto";
  const language = store.settings().content_language || "fr";
  const languageCard = card("Langue des résumés", "Résumés des séries et des œuvres découvertes. Seule la langue choisie est affichée : sans résumé dans cette langue, la fiche l'indique.",
    Segmented({ label: "Langue des résumés", value: language, options: [
      { value: "fr", label: "Français" }, { value: "en", label: "Anglais" },
    ], onChange: (lang) => saveSettings({ content_language: lang }, null, `Résumés en ${lang === "fr" ? "français" : "anglais"}.`) }),
    h("p", { class: "muted small", text: "Français : Wikipédia FR (connecteur Wikipédia). Anglais : AniList (connecteur AniList)." }));
  return [languageCard, card("Thème", "Mémorisé sur cet appareil.",
    Segmented({ label: "Thème", value: current, options: [
      { value: "auto", label: "Automatique", icon: "refresh" }, { value: "light", label: "Clair", icon: "palette" }, { value: "dark", label: "Sombre", icon: "palette" },
    ], onChange: (mode) => { window.Theme?.set?.(mode); toast(`Thème : ${{ auto: "automatique (système)", light: "clair", dark: "sombre" }[mode]}.`); } }),
    h("p", { class: "muted small", text: "« Automatique » suit le réglage clair/sombre de votre téléphone ou ordinateur." }))];
}

// ------------------------------------------------------------------ Compte
async function renderAccount() {
  const status = await store.loadStatus().catch(() => ({}));
  const acc = status.account || {};
  const account = card("Mon compte", null,
    h("dl", { class: "kv" }, h("dt", { text: "Connecté en tant que" }), h("dd", {}, h("strong", { text: acc.username || "—" }))),
    acc.source === "assistant"
      ? form(async (data, button, el) => {
        const ok = await guard(button, () => send("/api/account/password", "POST", { current: data.get("current"), new: data.get("new") }), { success: "Mot de passe changé." });
        if (ok) el.reset();
      }, h("h4", { text: "Changer le mot de passe" }),
      h("div", { class: "form-grid" },
        Field({ label: "Mot de passe actuel", control: input({ name: "current", type: "password", autocomplete: "current-password", required: true }) }),
        Field({ label: "Nouveau mot de passe", control: input({ name: "new", type: "password", autocomplete: "new-password", minlength: "10", required: true }), help: "10 caractères minimum." })),
      h("div", { class: "form-actions" }, submit("Changer le mot de passe")))
      : Notice({ text: "Le mot de passe est défini par le déploiement (variable d'environnement) : il se change côté serveur." }));

  const logout = card("Session", "La déconnexion efface aussi la copie hors ligne enregistrée sur cet appareil.",
    h("div", {}, Button({ label: "Se déconnecter", icon: "logout", variant: "danger", onClick: (e) => guard(e.currentTarget, () => offline.logout()) })));
  return [account, logout];
}

// ------------------------------------------------------------------ Signaler un problème
const REPORT_KINDS = { bug: "Bug", idee: "Idée" };
const MAILTO_MAX = 1800;   // au-delà, certains logiciels de messagerie tronquent le lien mailto
const ISSUE_MAX = 6000;    // longueur raisonnable d'une adresse de ticket GitHub prérempli

function reportText(r) {
  const parts = [`[${REPORT_KINDS[r.kind] || r.kind}] ${r.title}`, ""];
  if (r.description) parts.push(r.description, "");
  if (r.steps) parts.push("Étapes pour reproduire :", r.steps, "");
  if (r.expected) parts.push("Résultat attendu :", r.expected, "");
  if (r.context) parts.push("Informations techniques :", JSON.stringify(r.context, null, 2));
  return parts.join("\n");
}
const shorten = (text, max) => (text.length > max ? `${text.slice(0, max)}\n\n(texte tronqué : rapport complet dans le fichier téléchargé)` : text);

function issueUrl(repo, r) {
  const body = shorten(reportText(r).split("\n").slice(2).join("\n"), ISSUE_MAX);
  const label = r.kind === "bug" ? "bug" : "enhancement";
  return `https://github.com/${repo}/issues/new?${new URLSearchParams({ title: r.title, body, labels: label })}`;
}
const mailtoUrl = (to, r) => `mailto:${encodeURIComponent(to || "")}?${new URLSearchParams({ subject: `MangaTrack : ${r.title}`, body: shorten(reportText(r), MAILTO_MAX) }).toString().replace(/\+/g, "%20")}`;

async function mailReports(button, data, ids, redraw) {
  const field = input({ name: "to", type: "email", value: data.mail_default_to || "", required: true, autocomplete: "email" });
  const choice = await Modal({ title: "Envoyer par e-mail", content: h("div", { class: "stack-s" },
    Field({ label: "Destinataire", control: field, help: "Le rapport est joint en fichier Markdown." })),
  actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Envoyer", variant: "primary", icon: "mail", value: true }] }).closed;
  const to = choice === true ? field.value.trim() : "";
  if (!to) return;
  await guard(button, () => send("/api/reports/mail", "POST", { to: [to], ids }), { success: `Envoyé à ${to}.` });
  redraw?.();
}

function ReportForm(redraw) {
  let kind = "bug";
  let preview = null;
  const title = input({ name: "title", required: true, minlength: "3", maxlength: "160", placeholder: "Ex. La recherche « Boruto tome 4 » ne trouve rien" });
  const description = textarea({ name: "description", rows: "4", maxlength: "8000", placeholder: "Ce qui se passe, ce que vous faisiez juste avant." });
  const steps = textarea({ name: "steps", rows: "3", maxlength: "4000", placeholder: "1. Ouvrir…\n2. Cliquer sur…" });
  const expected = textarea({ name: "expected", rows: "2", maxlength: "4000" });
  const bugOnly = h("div", { class: "form-grid" },
    Field({ label: "Étapes pour reproduire (facultatif)", control: steps }),
    Field({ label: "Ce que vous attendiez (facultatif)", control: expected }));
  let withContext = true;
  const previewBox = h("pre", { class: "release-notes report-context" });
  const details = h("details", { class: "disclosure" }, h("summary", { text: "Voir les informations jointes" }), previewBox);
  details.addEventListener("toggle", async () => {
    if (!details.open) return;
    preview = preview || await get("/api/reports/context").catch(() => null);
    previewBox.textContent = JSON.stringify({ server: preview, client: clientContext() }, null, 2);
  });
  const kindSwitch = Segmented({ label: "Type", value: kind, options: [{ value: "bug", label: "Un problème" }, { value: "idee", label: "Une idée" }],
    onChange: (v) => { kind = v; bugOnly.hidden = v !== "bug"; } });
  return card("Nouveau rapport", "Décrivez le problème ou l'idée : le rapport est gardé ici, puis vous le téléchargez, l'envoyez par e-mail ou l'ouvrez en ticket GitHub pour la prochaine version.",
    form(async (_data, button, el) => {
      const ok = await guard(button, () => send("/api/reports", "POST", {
        kind, title: title.value.trim(), description: description.value.trim(),
        steps: kind === "bug" ? steps.value.trim() : "", expected: kind === "bug" ? expected.value.trim() : "",
        include_context: withContext, client: withContext ? clientContext() : null,
      }), { success: "Rapport enregistré : choisissez maintenant comment l'envoyer." });
      if (ok) { el.reset(); redraw(); }
    }, kindSwitch,
    Field({ label: "Titre", control: title }),
    Field({ label: "Description", control: description }),
    bugOnly,
    Check({ label: "Joindre les informations techniques (version, appareil, erreurs récentes ; ni mot de passe ni contenu de la collection)", checked: true, onChange: (v) => { withContext = v; details.hidden = !v; } }),
    details,
    h("div", { class: "form-actions" }, submit("Enregistrer le rapport"))));
}

function ReportList(data, redraw) {
  const items = data.items || [];
  if (!items.length) return card("Mes rapports", null, h("p", { class: "small muted", text: "Aucun rapport pour l'instant." }));
  const open = items.filter((r) => r.status === "ouvert");
  const all = items.map((r) => r.id).join(",");
  const tools = h("div", { class: "btn-row" },
    Button({ label: "Tout télécharger", icon: "download", onClick: (e) => guard(e.currentTarget, () => download(`/api/reports/export.md?ids=${all}`, "mangatrack-rapports.md")) }),
    data.mail ? Button({ label: "Tout envoyer par e-mail", icon: "mail", onClick: (e) => mailReports(e.currentTarget, data, items.map((r) => r.id)) }) : null);
  const row = (r) => h("li", { class: "list-row report-row" },
    h("div", { class: "list-row-main" },
      h("div", { class: "row" }, h("strong", { text: r.title }), Tag(REPORT_KINDS[r.kind] || r.kind, { tone: r.kind === "bug" ? "missing" : "unreleased" }),
        r.status === "traite" ? Tag("Traité", { tone: "read", icon: "check" }) : null),
      h("small", { text: `N° ${r.id} · ${dateTime(r.created_at)}${r.context ? " · infos techniques jointes" : ""}` })),
    h("div", { class: "btn-row" },
      Button({ label: "Télécharger", icon: "download", size: "small", onClick: (e) => guard(e.currentTarget, () => download(`/api/reports/export.md?ids=${r.id}`, `mangatrack-rapport-${r.id}.md`)) }),
      data.mail
        ? Button({ label: "E-mail", icon: "mail", size: "small", onClick: (e) => mailReports(e.currentTarget, data, [r.id]) })
        : Button({ label: "E-mail", icon: "mail", size: "small", href: mailtoUrl(data.mail_default_to, r) }),
      Button({ label: "Ticket GitHub", icon: "external", size: "small", href: issueUrl(data.repo, r), attrs: { target: "_blank", rel: "noopener noreferrer" } }),
      Button({ label: r.status === "traite" ? "Rouvrir" : "Marquer traité", variant: "ghost", size: "small",
        onClick: (e) => guard(e.currentTarget, async () => { await send(`/api/reports/${r.id}`, "PATCH", { status: r.status === "traite" ? "ouvert" : "traite" }); redraw(); }) }),
      Button({ label: `Supprimer le rapport ${r.id}`, icon: "trash", variant: "ghost", size: "small", iconOnly: true,
        onClick: async (e) => {
          if (!await confirmDialog({ title: "Supprimer ce rapport ?", text: `« ${r.title} » sera effacé.`, confirmLabel: "Supprimer", danger: true })) return;
          await guard(e.currentTarget, () => send(`/api/reports/${r.id}`, "DELETE"));
          redraw();
        } })));
  return card(`Mes rapports (${open.length} ouvert${open.length > 1 ? "s" : ""} sur ${items.length})`,
    data.mail ? "L'e-mail part par le serveur (SMTP configuré), rapport joint en fichier." : "E-mail : ouvre votre messagerie avec le rapport (texte raccourci si trop long ; joignez le fichier téléchargé). Ticket GitHub : nécessite un compte GitHub.",
    tools, h("ul", { class: "list" }, items.map(row)));
}

async function renderReports(redraw) {
  const data = await get("/api/reports");
  return [ReportForm(redraw), ReportList(data, redraw)];
}

// ------------------------------------------------------------------ Application et mises à jour
const MOBILE_DOC = "https://github.com/Damsensei/MangaTrack/blob/main/docs/MOBILE.md";

function updateCard(state, redraw) {
  const latest = state.latest;
  const intro = `Version installée : ${state.current}. MangaTrack consulte les versions publiées sur GitHub (${state.repo}) ; rien n'est téléchargé ni installé automatiquement.`;
  const check = Button({ label: "Vérifier maintenant", icon: "refresh", onClick: (e) => guard(e.currentTarget, async () => {
    const r = await send("/api/system/update/check", "POST", {});
    toast(r.update_available ? `Nouvelle version disponible : ${r.latest.version}.` : r.error ? `Vérification impossible : ${r.error}.` : "MangaTrack est à jour.", { tone: r.update_available ? "success" : "info" });
    redraw();
  }) });
  const toggle = Switch({ label: "Vérifier automatiquement (une fois par jour)", checked: state.enabled, onChange: async (on) => {
    await send("/api/connectors/github", "PUT", { enabled: on }).catch((e) => toast(e.message, { tone: "error" }));
    redraw();
  } });
  let status;
  if (!state.enabled) status = h("p", { class: "small muted", text: "Vérification désactivée : activez-la pour être prévenu des nouvelles versions." });
  else if (state.update_available) {
    status = h("div", { class: "stack-s" },
      Notice({ tone: "ok", text: `Nouvelle version disponible : ${latest.name || latest.version}${latest.published_at ? `, publiée ${relativeDate(latest.published_at)}` : ""}.` }),
      latest.notes ? h("details", { class: "disclosure" }, h("summary", { text: "Notes de version" }), h("pre", { class: "release-notes", text: latest.notes })) : null,
      h("p", { class: "small", text: "Pour l'installer : mettez à jour le déploiement (docker compose pull puis up -d, ou la tâche Semaphore), puis rechargez cette page." }),
      h("div", { class: "btn-row" }, latest.url ? Button({ label: "Voir sur GitHub", icon: "external", href: latest.url, attrs: { target: "_blank", rel: "noopener noreferrer" } }) : null));
  } else {
    status = h("div", { class: "row" },
      Tag(latest ? "À jour" : "Aucune version publiée", { tone: latest ? "read" : "unreleased", icon: latest ? "check" : "info" }),
      h("span", { class: "small muted", text: [state.checked_at ? `Vérifié ${relativeDate(state.checked_at)}` : null, state.error ? `dernière erreur : ${state.error}` : null].filter(Boolean).join(" · ") }));
  }
  return card("Mises à jour", intro, toggle, status, h("div", { class: "btn-row" }, state.enabled ? check : null,
    Button({ label: "Toutes les versions", icon: "external", variant: "ghost", href: state.releases_url, attrs: { target: "_blank", rel: "noopener noreferrer" } })));
}

function relativeDate(value) {
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "" : `le ${d.toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}`;
}

function installCard() {
  const prompt = offline.getInstallPrompt();
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  return card("Sur votre téléphone, dès maintenant", "Ouvrez MangaTrack dans le navigateur du téléphone puis installez-le : icône sur l'écran d'accueil, plein écran, et la dernière copie de votre collection reste consultable sans réseau (les coches de lecture et de possession faites hors ligne sont envoyées au retour du réseau).",
    offline.isInstalled() ? Tag("Installée sur cet appareil", { tone: "read", icon: "check" })
      : prompt ? h("div", {}, Button({ label: "Installer l'application", icon: "download", variant: "primary", onClick: async () => { prompt.prompt(); await prompt.userChoice.catch(() => {}); } }))
        : h("ul", { class: "small install-steps" },
          h("li", { class: ios ? "is-current" : "" }, h("strong", { text: "iPhone / iPad (Safari) : " }), "bouton Partager, puis « Sur l'écran d'accueil »."),
          h("li", { class: ios ? "" : "is-current" }, h("strong", { text: "Android (Chrome) : " }), "menu ⋮, puis « Installer l'application » ou « Ajouter à l'écran d'accueil »."),
          h("li", {}, h("strong", { text: "Adresse à ouvrir : " }), h("code", { text: location.origin }))));
}

function roadmapCard() {
  const steps = [
    { title: "Application web installable (PWA)", status: "Disponible", tone: "read", text: "Le site actuel, installé sur l'écran d'accueil. Nécessite votre serveur MangaTrack ; consultation hors ligne de la dernière copie." },
    { title: "Mode autonome sur le téléphone", status: "En préparation", tone: "loan", text: "MangaTrack fonctionnera sur le téléphone seul, sans serveur : collection, lecture, achats et budget enregistrés sur l'appareil." },
    { title: "Synchronisation téléphone ⇄ serveur", status: "En préparation", tone: "loan", text: "Si vous avez les deux, chacun envoie ses changements à l'autre automatiquement. Un même tome modifié des deux côtés est présenté comme un écart à arbitrer, comme avec MangaCollec." },
    { title: "Applications Android et iPhone", status: "À venir", tone: "unreleased", text: "Applications natives (Play Store, App Store) reposant sur la même interface et la même synchronisation, avec scan des codes-barres et notifications de sorties." },
  ];
  return card("Application mobile", "Ce qui existe déjà et ce qui arrive. Rien à faire de votre côté : ces étapes seront proposées ici quand elles seront prêtes.",
    h("ol", { class: "roadmap" }, steps.map((s) => h("li", { class: "roadmap-step" },
      h("div", { class: "row roadmap-head" }, h("strong", { text: s.title }), Tag(s.status, { tone: s.tone })),
      h("p", { class: "small muted", text: s.text })))),
    h("div", {}, Button({ label: "Le projet en détail", icon: "external", variant: "ghost", href: MOBILE_DOC, attrs: { target: "_blank", rel: "noopener noreferrer" } })));
}

async function renderApplication(redraw) {
  const state = await get("/api/system/update").catch(() => null);
  return [state ? updateCard(state, redraw) : Notice({ tone: "warn", text: "État des mises à jour indisponible (serveur injoignable)." }), installCard(), roadmapCard()];
}

// ------------------------------------------------------------------ Avancé
async function renderAdvanced(redraw) {
  const expert = isExpert();
  const toggle = card("Options avancées", "Pour l'auto-hébergement et les intégrations. Rien de tout cela n'est nécessaire au quotidien.",
    Switch({ label: "Afficher les options avancées", checked: expert, onChange: (on) => { setExpert(on); redraw(); } }));
  if (!expert) return [toggle];

  const [status, schema, connectors, outbox, enrich] = await Promise.all([
    store.loadStatus({ force: true }), get("/api/system/schema").catch(() => null), get("/api/connectors").catch(() => []),
    get("/api/outbox").catch(() => []), get("/api/enrich").catch(() => ({})),
  ]);
  const version = document.querySelector('meta[name="app-version"]')?.content || "?";
  const sync = status.sync || {};
  const totals = store.data()?.stats?.totals || {};
  const system = card("Système", null,
    h("dl", { class: "kv" },
      h("dt", { text: "Version" }), h("dd", { class: "num", text: version }),
      h("dt", { text: "Schéma de base" }), h("dd", { text: schema ? `v${schema.version}${schema.version === schema.latest ? " (à jour)" : ` — dernière v${schema.latest}`}` : "—" }),
      h("dt", { text: "Données" }), h("dd", { text: `${plural(totals.series || 0, "série")} · ${plural(totals.volumes || 0, "tome")} possédés · ${plural(totals.local_changes || 0, "saisie locale", "saisies locales")}` }),
      h("dt", { text: "Synchronisation" }), h("dd", { text: sync.running ? `En cours : ${sync.step || ""} ${sync.done}/${sync.total}` : sync.finished_at ? `Terminée le ${dateTime(sync.finished_at)}${sync.error ? ` — erreur : ${sync.error}` : ""}` : "Aucune" }),
      h("dt", { text: "Copie hors ligne" }), h("dd", { text: store.isOffline() ? `Utilisée (du ${dateTime(store.snapshotAt())})` : "Disponible sur cet appareil" })),
    schema?.inventory ? h("details", { class: "disclosure" }, h("summary", { text: "Inventaire des tables" }),
      h("div", { class: "table-wrap" }, h("table", { class: "table" }, h("thead", {}, h("tr", {}, h("th", { text: "Table" }), h("th", { class: "num", text: "Lignes" }))),
        h("tbody", {}, Object.entries(schema.inventory).map(([k, n]) => h("tr", {}, h("td", {}, h("code", { text: k })), h("td", { class: "num", text: num(n) }))))))) : null);

  const log = status.log || [];
  const journal = card("Journal", "Dix dernières synchronisations et tâches.",
    log.length ? h("div", { class: "table-wrap" }, h("table", { class: "table" },
      h("thead", {}, h("tr", {}, ["Date", "Type", "Résultat", "Détail"].map((t) => h("th", { text: t })))),
      h("tbody", {}, log.map((l) => h("tr", {},
        h("td", { class: "nowrap", text: dateTime(l.started_at) }), h("td", { text: l.mode || "" }),
        h("td", {}, Tag(l.status || "?", { tone: l.status === "ok" ? "read" : l.status === "erreur" ? "missing" : "loan", icon: l.status === "ok" ? "check" : "alert" })),
        h("td", { text: l.detail || "" }))))))
      : EmptyState({ icon: "terminal", title: "Journal vide", text: "Aucune tâche n'a encore été exécutée." }));

  const details = card("Connecteurs : détail", "Conditions d'utilisation et santé de chaque connecteur.",
    h("div", { class: "table-wrap" }, h("table", { class: "table" },
      h("thead", {}, h("tr", {}, ["Connecteur", "État", "Dernier succès", "Dernière erreur"].map((t) => h("th", { text: t })))),
      h("tbody", {}, connectors.map((c) => h("tr", {},
        h("td", {}, h("strong", { text: c.name }), h("br"), h("small", { class: "muted", text: c.terms })),
        h("td", {}, c.enabled ? Tag("Actif", { tone: "read", icon: "check" }) : Tag("Inactif", { tone: "unreleased", icon: "x" })),
        h("td", { class: "nowrap", text: c.last_ok ? dateTime(c.last_ok) : "jamais" }),
        h("td", { text: c.last_error ? `${dateTime(c.last_error_at)} — ${c.last_error}` : "—" })))))),
    h("div", {}, Button({ label: "Gérer les connecteurs", icon: "plug", href: "#/parametres/connecteurs" })));

  // Report ⇄ : autres outils où reporter ses changements.
  const tools = (store.settings().tools || []).map((t) => ({ ...t }));
  const toolList = h("div", { class: "stack-s" });
  const toolRow = (t) => h("div", { class: "row tool-row" },
    h("input", { type: "checkbox", name: "active", checked: Boolean(t.active), "aria-label": `Activer ${t.name}`, class: "tool-check" }),
    h("div", { class: "grow tool-name" }, input({ name: "name", value: t.name, maxlength: "60", "aria-label": "Nom" })),
    h("div", { class: "grow tool-url" }, input({ name: "url", value: t.url, maxlength: "500", "aria-label": "Adresse ({query} = titre)" })),
    h("input", { type: "hidden", name: "id", value: t.id }));
  tools.forEach((t) => toolList.append(toolRow(t)));
  const report = card("Report vers d'autres outils (⇄)", "Après une modification, MangaTrack propose de la reporter dans ces outils. {query} = titre de la série, {mangacollec} = page MangaCollec.",
    form(async (_data, button, el) => {
      const list = [...el.querySelectorAll(".tool-row")].map((row) => ({
        id: row.querySelector("[name=id]").value, name: row.querySelector("[name=name]").value.trim(),
        url: row.querySelector("[name=url]").value.trim(), active: row.querySelector("[name=active]").checked,
      })).filter((t) => t.name && t.url.length > 8);
      await saveSettings({ tools: list }, button, "Outils enregistrés.");
    }, toolList, h("div", { class: "form-actions" },
      Button({ label: "Ajouter un outil", icon: "plus", onClick: () => toolList.append(toolRow({ id: `outil${toolList.children.length + 1}`, name: "Nouvel outil", url: "https://", active: true })) }),
      submit())));

  const pending = outboxCard(outbox, redraw);

  const acc = status.account || {};
  const integrations = card("Clés d'intégration", "Clé Brave Search : repli quand une boutique bloque la recherche automatique.",
    acc.brave_locked ? Tag("Définie par le déploiement", { icon: "shield" }) : form(async (data, button) => {
      const value = String(data.get("brave") || "").trim();
      if (!value) return;
      const ok = await guard(button, () => send("/api/account/integrations", "PUT", { brave_api_key: value }), { success: "Clé enregistrée." });
      if (ok) redraw();
    }, Field({ label: "Clé Brave Search", control: input({ name: "brave", type: "password", autocomplete: "off", placeholder: acc.brave ? "Configurée — saisir pour remplacer" : "facultatif" }) }),
    h("div", { class: "form-actions" }, submit(),
      acc.brave ? Button({ label: "Retirer la clé", variant: "danger", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/account/integrations", "PUT", { brave_api_key: "" }); redraw(); }, { success: "Clé retirée." }) }) : null)));

  const maintenance = card("Maintenance", null,
    h("div", { class: "btn-row" },
      Button({ label: enrich.running ? `Enrichissement en cours ${enrich.done}/${enrich.total}` : "Enrichir les fiches maintenant", icon: "refresh", attrs: { disabled: Boolean(enrich.running) },
        onClick: (e) => guard(e.currentTarget, async () => { await send("/api/enrich", "POST", {}); toast("Enrichissement lancé (connecteurs actifs uniquement)."); redraw(); }) }),
      Button({ label: "Réafficher les idées écartées", icon: "star", onClick: (e) => guard(e.currentTarget, async () => { const r = await send("/api/suggestions/restore", "POST", {}); toast(`${plural(r.restored ?? 0, "idée réaffichée", "idées réaffichées")}.`, { tone: "success" }); store.revalidate({ delay: 0 }); }) }),
      Button({ label: "Recharger les données", icon: "sync", onClick: (e) => guard(e.currentTarget, () => store.load({ force: true }), { success: "Données rechargées." }) })));

  return [toggle, system, journal, details, pending, report, integrations, maintenance];
}

/** Changements à reporter (GET /api/outbox) : liens vers chaque outil, « Fait » par outil ou pour tout l'élément. */
function outboxCard(items, redraw) {
  const done = (id, tool, button) => guard(button, async () => {
    await send(`/api/outbox/${encodeURIComponent(id)}/done`, "POST", { tool: tool || null });
    window.dispatchEvent(new CustomEvent("mt4:outbox"));
    redraw();
  });
  const allDone = items.length ? Button({ label: "Tout marquer fait", icon: "check", size: "small", onClick: async (e) => {
    if (!await confirmDialog({ title: "Tout marquer fait ?", text: `${plural(items.length, "changement")} disparaîtront de la liste, pour tous les outils.`, confirmLabel: "Tout marquer fait" })) return;
    await guard(e.currentTarget, async () => {
      for (const it of items) await send(`/api/outbox/${encodeURIComponent(it.id)}/done`, "POST", { tool: null });
      window.dispatchEvent(new CustomEvent("mt4:outbox"));
      redraw();
    }, { success: "Liste de report vidée." });
  } }) : null;
  return h("section", { class: "card stack", id: "report" },
    h("div", { class: "row-between" }, h("div", { class: "stack-s" }, h("h3", { text: `À reporter (${num(items.length)})` }),
      h("p", { class: "muted small", text: "Changements faits ici à recopier dans vos autres outils (activés ci-dessous)." })), allDone),
    items.length ? h("ul", { class: "list" }, items.map((it) => h("li", { class: "list-row outbox-row" },
      h("div", { class: "list-row-main" },
        h("span", {}, h("strong", { text: it.label }), ` · ${it.action_label}`),
        h("small", { text: [it.detail, dateTime(it.created_at), it.done.length ? `déjà fait : ${it.done.join(", ")}` : null].filter(Boolean).join(" · ") }),
        h("div", { class: "btn-row" }, it.links.map((l) => h("span", { class: "row" },
          h("a", { class: "btn btn--ghost btn--small", href: l.url, target: "_blank", rel: "noopener noreferrer" }, icon("external"), ` ${l.name}`),
          Button({ label: `Fait sur ${l.name}`, icon: "check", size: "small", variant: "ghost", onClick: (e) => done(it.id, l.tool, e.currentTarget) }))))),
      Button({ label: "Fait", icon: "check", size: "small", title: "Marquer fait pour tous les outils", onClick: (e) => done(it.id, null, e.currentTarget) }))))
      : EmptyState({ icon: "sync", title: "Rien à reporter", text: "Les ajouts, possessions et retraits apparaîtront ici tant qu'un outil de report est activé." }));
}


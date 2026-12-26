/* Achats (lot L5) — #/achats/<onglet> : Liste (en premier) · Envies (want list par priorité, achats-envies.js) ·
   Budget · Plan d'achat · Calendrier · Suivies (séries suivies sans tome possédé, hors collection).
   Liste : cartes groupées par statut (À acheter · Commandé · Précommandé · Reçu), statut changé
   uniquement par des actions explicites (machine à états du serveur : order/receive/cancel/refund),
   jamais par une liste déroulante. Le comparateur de prix est replié dans le panneau d'un article. */

import * as store from "../core/store.js";
import { download, get, send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href } from "../core/router.js";
import {
  Button, Cover, EmptyState, Field, Menu, Modal, Notice, PageHead, Segmented, Sheet, Tabs, Tag,
  confirmDialog, guard, h, icon, input, textarea, toast,
} from "../core/ui.js";
import { date, eur, num, plural } from "../core/format.js";
import {
  PriceCompare, PriceTag, catalogPrice, dateOr, ensureCss, fetchOverview, moneyInput, orderDialog, readMoney,
  isReleased, receiveDialog, refreshAll, refundDialog, targetDialog, todoVolume,
} from "./achats-common.js";

const TABS = [
  { id: "liste", label: "Ma liste", icon: "list" },
  { id: "envies", label: "Envies", icon: "star" },
  { id: "budget", label: "Budget", icon: "euro" },
  { id: "plan", label: "Plan d'achat", icon: "star" },
  { id: "calendrier", label: "Calendrier", icon: "calendar" },
  { id: "suivies", label: "Suivies", icon: "star" },
];
const LOADERS = {
  envies: () => import("./achats-envies.js"),
  budget: () => import("./achats-budget.js"),
  plan: () => import("./achats-plan.js"),
  calendrier: () => import("./achats-calendrier.js"),
  suivies: () => import("./achats-suivies.js"),
};

export async function render(root, params, ctx) {
  ensureCss("achats");
  // Ancienne rubrique « À compléter » : c'est un filtre de la bibliothèque (manquants).
  if (params.tab === "a-completer") { ctx.navigate(href("/collection", { q: "etat:manquant" }), { replace: true }); return undefined; }
  const tab = TABS.some((t) => t.id === params.tab) ? params.tab : "liste";
  const current = TABS.find((t) => t.id === tab);
  ctx.setTitle(`${current.label} · Achats`);
  const body = h("div", { class: "achats-body" });
  root.append(h("div", { class: "page achats" },
    PageHead({ title: "Achats", actions: [Button({ label: "Mode magasin", icon: "store", variant: "primary", href: "#/magasin" })] }),
    Tabs({ label: "Rubriques des achats", current: tab, items: TABS.map((t) => ({ ...t, href: href("/achats", t.id) })) }),
    body));
  if (tab === "liste") return renderList(body, params, ctx);
  const module = await LOADERS[tab]();
  return module.render(body, params, ctx);
}

// ====================================================================== Liste
const GROUPS = [
  { status: "a_acheter", title: "À acheter", tone: "missing", icon: "cart" },
  { status: "commande", title: "Commandé", tone: "ordered", icon: "package" },
  { status: "precommande", title: "Précommandé", tone: "ordered", icon: "clock" },
  { status: "achete", title: "Reçu", tone: "owned", icon: "check" },
];
const PRIORITY = { 1: "Haute", 2: "Normale", 3: "Basse" };

function renderList(body, params, ctx) {
  const view = getView("achats-liste", { sort: "priorite", receivedLimit: 10 });
  const selected = new Set();
  let selecting = false;
  let paidByTodo = new Map();
  let overview = null;

  const summary = h("div", { class: "achats-summary" });
  const toolbar = h("div", { class: "row-between achats-toolbar" });
  const groupsEl = h("div", { class: "stack" });
  const bulkBar = h("div", { class: "bulk-bar", hidden: true, role: "region", "aria-label": "Actions sur la sélection" });
  body.append(summary, toolbar, groupsEl, bulkBar);

  async function loadNumbers() {
    // Payé par article = lignes du registre issues de la liste (une seule vérité).
    const [ov, ledger] = await Promise.all([fetchOverview().catch(() => null), get("/api/ledger").catch(() => null)]);
    overview = ov;
    paidByTodo = new Map();
    for (const line of ledger?.lines || []) {
      if (line.source !== "todo") continue;
      paidByTodo.set(String(line.source_id), (paidByTodo.get(String(line.source_id)) || 0) + (line.kind === "remboursement" ? -Math.abs(line.amount) : line.amount));
    }
    drawSummary();
    drawGroups();
  }

  function drawSummary() {
    if (!overview) { summary.replaceChildren(); return; }
    // Sans budget défini, « Disponible 0,00 € » serait faux : on l'indique et on invite à le définir.
    const hasBudget = overview.budget_configured !== false && Number(overview.budget) > 0;
    const over = hasBudget && overview.available < 0;
    summary.replaceChildren(h("a", { class: ["achats-summary-card", over && "is-over"], href: href("/achats", "budget") },
      h("span", { class: "stat" }, h("span", { class: "stat-label", text: hasBudget ? `Disponible en ${new Date().toLocaleDateString("fr-FR", { month: "long" })}` : "Budget du mois" }),
        h("span", { class: "stat-value", dataset: { testid: "liste-disponible" }, text: hasBudget ? eur(overview.available) : "Non défini" })),
      h("span", { class: "achats-summary-kv" },
        h("span", {}, "Payé ", h("b", { class: "num", dataset: { testid: "liste-paye" }, text: eur(overview.paid) })),
        h("span", {}, "Engagé ", h("b", { class: "num", dataset: { testid: "liste-engage" }, text: eur(overview.committed) })),
        h("span", {}, "Budget ", h("b", { class: "num", text: overview.budget ? eur(overview.budget) : "non défini" }))),
      over ? Tag("Dépassé", { tone: "missing", icon: "alert" }) : icon("chevron-right")));
  }

  function drawToolbar() {
    toolbar.replaceChildren(
      Segmented({ label: "Trier", value: view.sort, options: [{ value: "priorite", label: "Priorité" }, { value: "sortie", label: "Date de sortie" }],
        onChange: (v) => { view.sort = v; setView("achats-liste", { sort: v }); drawGroups(); } }),
      h("div", { class: "btn-row" },
        Button({ label: selecting ? "Terminer la sélection" : "Sélectionner", icon: selecting ? "x" : "check", variant: "ghost", attrs: { "aria-pressed": String(selecting) }, onClick: () => { selecting = !selecting; selected.clear(); drawToolbar(); drawGroups(); } }),
        Button({ label: "Liste cadeaux", icon: "share", variant: "ghost", onClick: giftDialog }),
        Button({ label: "Exporter ou envoyer la liste", icon: "download", variant: "ghost", iconOnly: true, attrs: { "aria-haspopup": "menu" }, onClick: (e) => Menu(e.currentTarget, [
          { label: "Exporter (Excel)", hint: "Toute la liste, tous statuts", icon: "download", onClick: exportList },
          { label: "Envoyer par e-mail", hint: "Classeur Excel en pièce jointe", icon: "mail", onClick: mailList },
        ]) }),
        Button({ label: "Article libre", icon: "plus", onClick: () => freeItemDialog() })));
  }

  /** Feuille Excel de la liste (POST /api/export, /api/mail) : mêmes colonnes que l'onglet « À faire » du classeur. */
  const STATUS = { a_acheter: "À acheter", commande: "Commandé", precommande: "Précommandé", achete: "Reçu", annule: "Annulé", rembourse: "Remboursé" };
  const listSheet = () => ({
    title: "Liste d'achats",
    columns: [{ key: "label", label: "Libellé" }, { key: "status", label: "Statut" }, { key: "priority", label: "Priorité" },
      { key: "price", label: "Prix", type: "money" }, { key: "shop", label: "Boutique" }, { key: "date", label: "Date" }, { key: "note", label: "Note" }],
    rows: [...store.todos()].sort(cmp).map((t) => [t.label, STATUS[t.status] || t.status, PRIORITY[t.priority ?? 2] || "", t.price ?? null, t.shop || "",
      t.purchased_at || t.ordered_at || t.expected_at || "", t.note || ""]),
  });
  async function exportList() {
    try { await download("/api/export", "liste-achats.xlsx", { method: "POST", body: listSheet(), noQueue: true }); toast("Liste exportée.", { tone: "success" }); }
    catch (error) { toast(error.message, { tone: "error" }); }
  }
  function mailList() {
    const to = input({ type: "email", name: "to", required: true, autocomplete: "email" });
    Modal({
      title: "Envoyer la liste par e-mail",
      content: Field({ label: "Destinataire", control: to, help: "Nécessite un serveur d'envoi configuré (SMTP) et le connecteur e-mail actif." }),
      actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Envoyer", variant: "primary", icon: "mail", onClick: (e, modal) => guard(e.currentTarget, async () => {
        await send("/api/mail", "POST", { to: [to.value.trim()], subject: "MangaTrack — liste d'achats", sheet: listSheet() }, { noQueue: true });
        modal.close(true);
      }, { success: "Liste envoyée." }) }],
    });
  }

  const sortKey = (t) => {
    const v = todoVolume(t);
    const release = v?.release_date || t.expected_at || "9999-12-31";
    return view.sort === "sortie" ? [release, t.priority ?? 2, t.label] : [t.priority ?? 2, release, t.label];
  };
  const cmp = (a, b) => { const ka = sortKey(a); const kb = sortKey(b); for (let i = 0; i < ka.length; i += 1) { if (ka[i] < kb[i]) return -1; if (ka[i] > kb[i]) return 1; } return 0; };

  function drawGroups() {
    const todos = store.todos();
    groupsEl.replaceChildren();
    if (!todos.length) {
      groupsEl.append(EmptyState({ icon: "cart", title: "Votre liste d'achats est vide", text: "Ajoutez des tomes depuis une série, le plan d'achat ou le calendrier des sorties.", action: { label: "Voir le plan d'achat", icon: "star", href: href("/achats", "plan") } }));
      drawBulk();
      return;
    }
    for (const g of GROUPS) {
      let items = todos.filter((t) => t.status === g.status).sort(cmp);
      if (g.status === "achete") items = [...items].sort((a, b) => String(b.received_at || b.purchased_at || "").localeCompare(String(a.received_at || a.purchased_at || "")));
      const total = items.length;
      if (!total && g.status !== "a_acheter") continue;
      const sum = items.reduce((s, t) => s + (Number(t.price) || 0) + (g.status === "a_acheter" ? 0 : Number(t.shipping) || 0), 0);
      const shown = g.status === "achete" ? items.slice(0, view.receivedLimit) : items;
      const section = h("section", { class: "achats-group", dataset: { status: g.status }, "aria-label": g.title },
        h("div", { class: "section-head" }, h("h2", {}, icon(g.icon), ` ${g.title} `, h("span", { class: "tab-count", text: num(total) })),
          h("span", { class: "muted small" }, g.status === "achete" ? "" : `${g.status === "a_acheter" ? "prévu" : "engagé"} ${eur(sum)}`),
          selecting && total ? Button({ label: "Tout", size: "small", variant: "ghost", onClick: () => { const all = shown.every((t) => selected.has(t.id)); shown.forEach((t) => (all ? selected.delete(t.id) : selected.add(t.id))); drawGroups(); } }) : null),
        total ? h("ul", { class: "todo-list" }, shown.map((t) => TodoCard(t))) : h("p", { class: "muted small", text: "Rien à acheter pour l'instant." }),
        total > shown.length ? Button({ label: `Afficher ${Math.min(20, total - shown.length)} de plus (${plural(total - shown.length, "restant")})`, variant: "ghost", onClick: () => { view.receivedLimit += 20; setView("achats-liste", { receivedLimit: view.receivedLimit }); drawGroups(); } }) : null);
      groupsEl.append(section);
    }
    drawBulk();
  }

  function TodoCard(t) {
    const v = todoVolume(t);
    const s = v ? store.seriesOfVolume(v) : null;
    const lines = [];
    const cat = catalogPrice(v);
    if (t.status === "a_acheter") {
      lines.push(t.price != null ? `Prix prévu ${eur(t.price)}` : "Prix non saisi");
      if (cat) lines.push(cat.text);
      if (t.target_price != null) lines.push(`Prix cible ${eur(t.target_price)}`);
    } else if (t.status === "commande" || t.status === "precommande") {
      lines.push(`${t.status === "precommande" ? "Précommandé" : "Commandé"} le ${dateOr(t.ordered_at)} · ${eur(t.price)}${t.shipping ? ` + port ${eur(t.shipping)}` : ""} (engagé, non payé)`);
      if (t.status === "precommande") lines.push(`Sortie ${dateOr(t.expected_at || v?.release_date)}`);
      const where = [t.shop, t.order_ref && `réf. ${t.order_ref}`, t.condition === "occasion" && "occasion"].filter(Boolean).join(" · ");
      if (where) lines.push(where);
    } else if (t.status === "achete") {
      const paid = paidByTodo.get(String(t.id));
      lines.push(`Reçu le ${dateOr(t.received_at)} · payé ${eur(paid ?? 0)} (registre)${t.purchased_at ? ` · débité le ${date(t.purchased_at)}` : ""}`);
      if (t.refund) lines.push(`Remboursé ${eur(t.refund)} le ${dateOr(t.refunded_at)}`);
      if (t.shop) lines.push(t.shop);
    }
    const isSel = selected.has(t.id);
    const actions = [];
    if (t.status === "a_acheter") actions.push(Button({ label: isReleased(v) ? "Commander" : "Précommander", icon: "package", size: "small", onClick: () => orderDialog(t) }));
    if (t.status === "commande" || t.status === "precommande") {
      actions.push(Button({ label: "Reçu", icon: "check", size: "small", onClick: () => receiveDialog(t) }));
      actions.push(Button({ label: "Annuler", icon: "x", size: "small", onClick: (e) => cancelOrder(t, e.currentTarget) }));
    }
    if (t.status === "achete") actions.push(Button({ label: "Rembourser", icon: "refresh", size: "small", onClick: () => refundDialog(t) }));
    actions.push(Button({ label: "Plus d'actions", icon: "more", iconOnly: true, variant: "ghost", size: "small", attrs: { "aria-haspopup": "menu", "aria-expanded": "false" }, onClick: (e) => moreMenu(e.currentTarget, t) }));

    return h("li", { class: ["todo-card", isSel && "is-selected"], dataset: { todoId: t.id, status: t.status } },
      selecting ? h("label", { class: "todo-select" }, h("input", { type: "checkbox", checked: isSel, "aria-label": `Sélectionner ${t.label}`, on: { change: (e) => { if (e.target.checked) selected.add(t.id); else selected.delete(t.id); drawGroups(); } } })) : null,
      h("span", { class: "thumb" }, Cover({ src: v?.image, title: v?.series || t.label, number: v?.number })),
      h("div", { class: "todo-main" },
        h("button", { class: "todo-title", type: "button", on: { click: () => openPanel(t) } }, t.label),
        h("div", { class: "todo-tags" },
          v ? PriceTag(v) : null,
          t.priority === 1 ? Tag("Priorité haute", { tone: "loan", icon: "star" }) : t.priority === 3 ? Tag("Priorité basse", { tone: "unreleased" }) : null,
          t.gift ? Tag("Cadeau", { tone: "gold", icon: "share" }) : null,
          v && v.release_date && t.status === "a_acheter" ? Tag(v.release_date > new Date().toISOString().slice(0, 10) ? `Sort le ${date(v.release_date, { year: false })}` : `Paru le ${date(v.release_date)}`, { tone: v.release_date > new Date().toISOString().slice(0, 10) ? "unreleased" : "owned", icon: "calendar" }) : null),
        lines.map((l) => h("p", { class: "todo-line", text: l })),
        s ? h("a", { class: "todo-link small", href: href("/serie", s.id, "tome", v.id) }, "Voir le tome") : null),
      h("div", { class: "todo-actions" }, actions));
  }

  async function cancelOrder(t, btn) {
    if (!await confirmDialog({ title: "Annuler la commande ?", text: `${t.label} revient dans « À acheter ». Rien n'a été payé.`, confirmLabel: "Annuler la commande" })) return;
    await guard(btn, async () => { await send(`/api/todos/${t.id}/cancel`, "POST", {}); await refreshAll(); }, { success: "Commande annulée" });
  }

  async function removeTodo(t) {
    const text = t.status === "achete" ? "L'article quitte la liste ; la dépense reste dans le registre (rien n'est effacé du budget)." : "L'article quitte la liste d'achats.";
    if (!await confirmDialog({ title: `Supprimer « ${t.label} » ?`, text, confirmLabel: "Supprimer", danger: true })) return;
    await guard(null, async () => { await send(`/api/todos/${t.id}`, "DELETE"); await refreshAll(); }, { success: "Article supprimé" });
  }

  const patch = (t, values, success) => guard(null, async () => { await send(`/api/todos/${t.id}`, "PATCH", values); await refreshAll(); }, { success });

  function moreMenu(anchor, t) {
    Menu(anchor, [
      { label: "Détails et prix", icon: "euro", onClick: () => openPanel(t) },
      t.status === "a_acheter" ? { label: "Prix cible", hint: t.target_price != null ? eur(t.target_price) : "aucun", icon: "star", onClick: () => targetDialog(t) } : null,
      t.status !== "achete" ? { label: t.priority === 1 ? "Priorité normale" : "Priorité haute", icon: "star", onClick: () => patch(t, { priority: t.priority === 1 ? 2 : 1 }, "Priorité modifiée") } : null,
      t.status === "a_acheter" ? { label: t.gift ? "Retirer de la liste cadeaux" : "Ajouter à la liste cadeaux", icon: "share", onClick: () => patch(t, { gift: !t.gift }, t.gift ? "Retiré de la liste cadeaux" : "Ajouté à la liste cadeaux") } : null,
      "sep",
      { label: "Supprimer", icon: "trash", danger: true, onClick: () => removeTodo(t) },
    ].filter(Boolean));
  }

  function openPanel(t) {
    const v = todoVolume(t);
    const form = h("form", { class: "form-grid form-grid--compact" },
      Field({ label: "Libellé", full: true, control: input({ name: "label", value: t.label, maxlength: "300" }) }),
      Field({ label: t.status === "achete" ? "Prix payé (€)" : "Prix prévu (€)", control: moneyInput("price", t.price != null ? String(t.price).replace(".", ",") : "") }),
      Field({ label: "Boutique", control: input({ name: "shop", value: t.shop || "", maxlength: "100" }) }),
      Field({ label: "Note", full: true, control: textarea({ name: "note", rows: 2, maxlength: "2000", value: t.note || "" }) }));
    const cat = catalogPrice(v);
    const info = h("dl", { class: "kv" },
      h("dt", { text: "Statut" }), h("dd", { text: GROUPS.find((g) => g.status === t.status)?.title || t.status }),
      v ? [h("dt", { text: "Sortie" }), h("dd", { text: dateOr(v.release_date) })] : null,
      cat ? [h("dt", { text: cat.estimated ? "Prix estimé" : "Prix public" }), h("dd", { text: `${eur(cat.value)} · ${cat.text.split(" · ")[1]}` })] : null,
      t.status === "achete" ? [h("dt", { text: "Payé (registre)" }), h("dd", { text: eur(paidByTodo.get(String(t.id)) ?? 0) })] : null,
      t.target_price != null ? [h("dt", { text: "Prix cible" }), h("dd", { text: eur(t.target_price) })] : null);
    const sheet = Sheet({
      title: t.label,
      content: [info, form, v || t.label ? PriceCompare({ volume: v, query: v ? "" : t.label }) : null],
      actions: [{ label: "Fermer", variant: "ghost", value: false }, {
        label: "Enregistrer", variant: "primary", onClick: async (e, m) => {
          await guard(e.currentTarget, async () => {
            const price = readMoney(form, "price", "Prix");
            await send(`/api/todos/${t.id}`, "PATCH", { label: form.elements.label.value.trim() || t.label, price, shop: form.elements.shop.value.trim() || null, note: form.elements.note.value.trim() || null });
            m.close(true);
            await refreshAll();
          }, { success: "Article enregistré" });
        },
      }],
    });
    return sheet;
  }

  function freeItemDialog() {
    const form = h("form", { class: "form-grid form-grid--compact" },
      Field({ label: "Article", full: true, control: input({ name: "label", required: true, maxlength: "300", placeholder: "Artbook, coffret, goodies…" }) }),
      Field({ label: "Prix prévu (€)", control: moneyInput("price", "") }),
      Field({ label: "Boutique", control: input({ name: "shop", maxlength: "100" }) }));
    Modal({ title: "Ajouter un article libre", content: form, actions: [{ label: "Annuler", variant: "ghost", value: false }, {
      label: "Ajouter", variant: "primary", icon: "plus", onClick: async (e, m) => {
        await guard(e.currentTarget, async () => {
          const label = form.elements.label.value.trim();
          if (!label) throw new Error("Article : obligatoire.");
          await send("/api/todos", "POST", { kind: "libre", label, price: readMoney(form, "price", "Prix"), shop: form.elements.shop.value.trim() || null });
          m.close(true);
          await refreshAll();
        }, { success: "Article ajouté" });
      },
    }] });
  }

  async function giftDialog() {
    const info = await get("/api/gift").catch(() => ({ token: null }));
    const count = store.todos().filter((t) => t.gift && t.status === "a_acheter").length;
    const content = h("div", { class: "stack-s" });
    const draw = (token) => {
      const url = token ? `${location.origin}/gift/${token}` : null;
      content.replaceChildren(
        h("p", { text: `${plural(count, "article")} « à acheter » marqué${count > 1 ? "s" : ""} cadeau (menu ⋯ d'un article). Vos proches voient la liste en lecture seule, sans compte.` }),
        url ? Field({ label: "Adresse à partager", control: input({ value: url, readonly: true, on: { focus: (e) => e.target.select() } }) }) : Notice({ text: "Aucune adresse active." }),
        h("div", { class: "btn-row" },
          url ? Button({ label: "Copier", icon: "copy", onClick: () => navigator.clipboard?.writeText(url).then(() => toast("Adresse copiée", { tone: "success" }), () => toast("Copie impossible : sélectionnez l'adresse", { tone: "error" })) }) : null,
          Button({ label: url ? "Nouvelle adresse" : "Créer l'adresse", icon: "share", variant: url ? "secondary" : "primary", onClick: (e) => guard(e.currentTarget, async () => draw((await send("/api/gift", "POST", { action: "create" })).token)) }),
          url ? Button({ label: "Désactiver", icon: "x", variant: "danger", onClick: (e) => guard(e.currentTarget, async () => draw((await send("/api/gift", "POST", { action: "disable" })).token)) }) : null));
    };
    draw(info.token);
    Modal({ title: "Liste cadeaux partageable", content, actions: [{ label: "Fermer", variant: "ghost", value: false }] });
  }

  function drawBulk() {
    const items = store.todos().filter((t) => selected.has(t.id));
    bulkBar.hidden = !selecting || !items.length;
    if (bulkBar.hidden) { bulkBar.replaceChildren(); return; }
    const toOrder = items.filter((t) => t.status === "a_acheter");
    const toReceive = items.filter((t) => t.status === "commande" || t.status === "precommande");
    bulkBar.replaceChildren(...[ // filtre : replaceChildren écrirait « null »
      h("span", { class: "bulk-count", text: `${plural(items.length, "sélectionné")}` }),
      toOrder.length ? Button({ label: `Commander (${toOrder.length})`, icon: "package", variant: "primary", size: "small", onClick: () => orderDialog(toOrder, { onDone: () => selected.clear() }) }) : null,
      toReceive.length ? Button({ label: `Reçu (${toReceive.length})`, icon: "check", size: "small", onClick: () => receiveDialog(toReceive, { onDone: () => selected.clear() }) }) : null,
      Button({ label: "Supprimer", icon: "trash", variant: "danger", size: "small", onClick: async (e) => {
        if (!await confirmDialog({ title: `Supprimer ${plural(items.length, "article")} ?`, text: "Les dépenses déjà reçues restent dans le registre.", confirmLabel: "Supprimer", danger: true })) return;
        await guard(e.currentTarget, async () => { for (const t of items) await send(`/api/todos/${t.id}`, "DELETE"); selected.clear(); await refreshAll(); }, { success: "Articles supprimés" });
      } })].filter(Boolean));
  }

  drawToolbar();
  drawGroups();
  loadNumbers();
  const off = store.subscribe(() => { drawGroups(); loadNumbers(); }, "todos");
  return () => off();
}


/* v3 — application autonome : connecteurs, corrections, exemplaires, coffrets, commandes,
   budget et plan d'achat calculés par le serveur. Chargé après app.js (mêmes globales). */
"use strict";

const V3 = { strategy: "equilibre", overview: null, plan: null };
const STRATEGY_LABEL = { equilibre: "Équilibré", sorties: "Ne rien rater", completer: "Compléter", economies: "Économies" };
const money = (n) => (n == null ? "inconnu" : eur(n));

// ---------------------------------------------------------------- budget et plan (serveur)
// Remplace renderBudget (app.js) : mêmes emplacements, calcul côté serveur (payé, engagé,
// estimé, remboursements, revente, report, budgets annuels et par série, 4 stratégies).
renderBudget = async function renderBudgetV3(el) { // eslint-disable-line no-global-assign
  el.innerHTML = '<p class="muted">Calcul du budget…</p>';
  try {
    [V3.overview, V3.plan] = await Promise.all([
      getJSON("/api/budget/overview"), send("/api/plan", "POST", { strategy: V3.strategy })]);
  } catch (error) { el.innerHTML = `<p class="empty">${esc(error.message)}</p>`; return; }
  const o = V3.overview, p = V3.plan, chosen = p.plan;
  const unknown = o.unknown_prices;
  const unknownNote = [
    unknown.committed_without_price ? `${unknown.committed_without_price} commande(s) sans prix` : "",
    unknown.paid_without_price ? `${unknown.paid_without_price} achat(s) sans prix` : "",
    unknown.undated_releases ? `${unknown.undated_releases} tome(s) annoncé(s) sans date` : "",
  ].filter(Boolean).join(" · ");
  el.innerHTML = `
    <div class="tiles">
      <div class="tile ${o.remaining < 0 ? "over" : "hero"}"><div class="label">Reste ${monthLong(o.month)}</div><div class="value">${eur(o.remaining)}</div>
        <div class="sub">${o.remaining < 0 ? "dépassement prévu" : "après engagements et sorties prévues"}</div></div>
      <div class="tile"><div class="label">Budget du mois</div>
        <form id="budget-form" class="inline-form"><input name="budget" type="number" min="0" step="5" value="${o.budget_base}" aria-label="Budget mensuel"><button class="btn small">OK</button></form>
        <label class="check"><input type="checkbox" data-budget-flag="budget_strict" ${o.strict ? "checked" : ""}> Strict</label>
        <label class="check"><input type="checkbox" data-budget-flag="budget_carry_over" ${S.data.settings.budget_carry_over ? "checked" : ""}> Reporter le reste</label>
        <div class="sub">${o.carry_over ? `+ ${eur(o.carry_over)} reporté` : ""}${o.exceptional ? ` + ${eur(o.exceptional)} exceptionnel` : ""}</div></div>
      <div class="tile"><div class="label">Payé</div><div class="value">${eur(o.paid)}</div>
        <div class="sub">${o.refunds ? `${eur(o.refunds)} remboursé · ` : ""}${o.resale ? `${eur(o.resale)} revendu` : "date d'achat réelle"}</div></div>
      <div class="tile"><div class="label">Engagé (commandé)</div><div class="value">${eur(o.committed)}</div><div class="sub">non encore reçu</div></div>
      <div class="tile"><div class="label">Sorties estimées</div><div class="value">${eur(o.estimated)}</div><div class="sub">tomes suivis du mois</div></div>
    </div>
    ${unknownNote ? `<p class="muted" data-unknowns>Inconnues : ${esc(unknownNote)}.</p>` : ""}
    <div class="grid two">
      <section class="card"><h3>Plan d'achat · ${monthLong(o.month)}</h3>
        <label class="facet"><span>Stratégie</span><select data-strategy>${Object.entries(STRATEGY_LABEL).map(([k, l]) =>
          `<option value="${k}" ${k === V3.strategy ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <p class="muted">${esc(chosen.label)}. Disponible : ${eur(p.available)}${p.shipping ? ` (dont ${eur(p.shipping)} de port réservés)` : ""}.</p>
        ${chosen.items.length ? `<p class="muted">${chosen.count} tome(s) pour ${eur(chosen.total)} — reste ${eur(chosen.left)}${chosen.estimated_prices ? ` · ${chosen.estimated_prices} prix estimé(s), à vérifier` : ""}.</p>
          <div class="plan">${chosen.items.map((i) => `<div class="plan-item">
            ${cover(i.image)}<span><strong>${esc(i.series)}</strong> t.${i.number ?? "?"}${i.edition !== "Édition simple" ? ` <span class="muted">${esc(i.edition)}</span>` : ""}<br>
              <span class="badge ${i.price_known ? "" : "warn"}">${esc(i.why)}</span> <span class="muted">${i.release_date ? dfr(i.release_date) : ""}</span></span>
            <span class="num">${eur(i.price)}</span>
            <button class="btn small ghost" data-compare-plan="${esc(i.id)}" title="Comparer les boutiques" aria-label="Comparer les boutiques">⌕</button></div>`).join("")}</div>
          <div class="toolbar mt"><button class="btn primary" data-plan-add>＋ Ajouter le plan à la liste</button></div>`
        : `<p class="empty">${p.available <= 0 ? "Budget du mois déjà engagé." : "Rien à acheter : collection à jour 🎉"}</p>`}
        ${chosen.skipped.length ? `<details class="mt"><summary>Écartés (${chosen.skipped.length})</summary><ul class="plain">${chosen.skipped.map((s) =>
          `<li>${esc(s.label)} — <span class="muted">${esc(s.why)}</span></li>`).join("")}</ul></details>` : ""}
        <details class="mt"><summary>Comparer les stratégies</summary><ul class="plain">${Object.entries(p.alternatives).map(([k, a]) =>
          `<li><button class="btn small ghost" data-use-strategy="${k}">${esc(STRATEGY_LABEL[k])}</button> ${a.count} tome(s), ${eur(a.total)}</li>`).join("")}</ul></details>
      </section>
      <section class="card"><h3>Prévisionnel 12 mois</h3>
        <div class="forecast">${o.forecast.map((f) => `<div class="forecast-row ${f.cost > o.budget_base ? "over" : ""}">
          <span class="name">${esc(monthLong(f.month))}</span>
          <span class="track"><span class="fill" data-w="${o.budget_base ? Math.min(100, (100 * f.cost) / o.budget_base) : 0}"></span></span>
          <span class="val">${eur(f.cost)} <span class="muted">· ${f.count} t.${f.estimated_prices ? ` · ${f.estimated_prices} estimé(s)` : ""}</span></span></div>`).join("")}</div>
        <p class="muted">Barre pleine = budget mensuel. Les prix « estimés » sont des moyennes : l'incertitude est réelle tant qu'aucun prix n'est relevé.</p>
        ${o.annual.budget != null ? `<p>Budget ${o.month.slice(0, 4)} : <strong>${eur(o.annual.paid)}</strong> payés sur ${eur(o.annual.budget)} — reste <strong>${eur(o.annual.remaining)}</strong></p>` : ""}
        ${o.series_budgets.map((b) => `<p>${esc(b.series || "Série")} (${esc(b.period)}) : ${eur(b.spent)} / ${eur(b.amount)} — reste ${eur(b.remaining)}</p>`).join("")}
        <p class="muted">Coût pour compléter : <strong>${eur(o.completion_cost)}</strong> (${o.missing_count} tome(s) manquant(s)) · valeur neuve de la collection ${eur(o.collection.value_new)}.</p>
        <div id="spend-chart"></div>
        <details class="mt" id="budgets-manage"><summary>Budgets : annuel, exceptionnel, par série, report</summary><div data-budgets></div></details>
      </section>
    </div>`;
  Charts.applyWidths(el);
  const history = o.history.map((h) => ({ label: h.month, count: h.paid }));
  if (history.some((h) => h.count > 0)) Charts.columns($("#spend-chart", el), history, { fmt: eur, labelFmt: monthFr });
  $("#budget-form", el).addEventListener("submit", (e) => {
    e.preventDefault();
    guarded(e.submitter, async () => {
      S.data.settings = await send("/api/settings", "PUT", { monthly_budget: Number(new FormData(e.target).get("budget")) || 0 });
      renderBudget(el); toast("Budget enregistré.");
    });
  });
  el.querySelectorAll("[data-budget-flag]").forEach((box) => box.addEventListener("change", () => guarded(null, async () => {
    S.data.settings = await send("/api/settings", "PUT", { [box.dataset.budgetFlag]: box.checked });
    renderBudget(el);
  })));
  $("[data-strategy]", el).addEventListener("change", (e) => { V3.strategy = e.target.value; renderBudget(el); });
  el.querySelectorAll("[data-use-strategy]").forEach((b) => b.addEventListener("click", () => { V3.strategy = b.dataset.useStrategy; renderBudget(el); }));
  $("[data-plan-add]", el)?.addEventListener("click", (e) => guarded(e.target, async () => {
    const items = chosen.items.map((i) => ({ kind: "volume", ref_id: i.id, label: `${i.series}${i.edition !== "Édition simple" ? ` (${i.edition})` : ""} — tome ${i.number ?? "?"}`,
      price: i.price, priority: 1, note: i.why }));
    const result = await send("/api/todos/bulk", "POST", { items });
    await reloadTodos(); render();
    toast(`${result.added} ajouté(s) à la liste${result.added < items.length ? ` (${items.length - result.added} déjà présents)` : ""}.`);
  }));
  el.querySelectorAll("[data-compare-plan]").forEach((b) => b.addEventListener("click", () => {
    const v = S.data.volumesById[b.dataset.comparePlan];
    if (!v) return;
    Object.assign(S.shopSearch, { input: volumeLabel(v), volume_id: v.id, data: null, pending: true });
    location.hash = "boutiques";
  }));
  $("#budgets-manage", el).addEventListener("toggle", (e) => { if (e.target.open) renderBudgets($("[data-budgets]", el), el); });
};

async function renderBudgets(box, budgetEl) {
  const list = await getJSON("/api/budgets");
  const series = [...new Map(S.data.editions.map((e) => [e.series_id, e.series])).entries()].sort((a, b) => a[1].localeCompare(b[1], "fr"));
  box.innerHTML = `
    ${list.length ? `<ul class="plain">${list.map((b) => `<li>${esc(b.period)} · ${eur(b.amount)}${b.scope === "series" ? ` · ${esc((series.find(([id]) => id === b.scope_id) || [, "série"])[1])}` : ""}${b.label ? ` · ${esc(b.label)}` : ""}${b.carry_over ? " · report" : ""}${b.strict ? " · strict" : ""}
      <button class="btn small ghost" data-del-budget="${b.id}" aria-label="Supprimer ce budget">🗑</button></li>`).join("")}</ul>`
      : '<p class="muted">Aucun budget détaillé : le budget mensuel ci-dessus s\'applique.</p>'}
    <form class="form-grid" data-budget-form>
      <label>Période<select name="period"><option value="annuel">Annuel</option><option value="exceptionnel">Exceptionnel (un mois)</option><option value="mensuel">Mensuel (par série)</option></select></label>
      <label>Montant (€)<input name="amount" type="number" min="0" step="1" required></label>
      <label>Portée<select name="scope_id"><option value="">Toute la collection</option>${series.map(([id, t]) => `<option value="${esc(id)}">${esc(t)}</option>`).join("")}</select></label>
      <label>Libellé (exceptionnel : commencer par AAAA-MM)<input name="label" maxlength="100" placeholder="2026-12 Convention"></label>
      <div><button class="btn" type="submit">Ajouter le budget</button></div>
    </form>`;
  box.querySelectorAll("[data-del-budget]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/budgets/${b.dataset.delBudget}`, "DELETE"); renderBudget(budgetEl);
  })));
  $("[data-budget-form]", box).addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    guarded(e.submitter, async () => {
      await send("/api/budgets", "POST", { period: f.get("period"), amount: Number(f.get("amount")), scope: f.get("scope_id") ? "series" : "global",
        scope_id: f.get("scope_id") || null, label: f.get("label") || null });
      toast("Budget ajouté."); renderBudget(budgetEl);
    });
  });
}

// ---------------------------------------------------------------- accueil : budget calculé par le serveur
const _accueilV2 = VIEWS.accueil;
VIEWS.accueil = (root) => {
  _accueilV2(root);
  const tile = $("[data-home-budget]", root);
  if (!tile) return;
  getJSON("/api/budget/overview").then((o) => {
    if (!tile.isConnected) return;
    tile.classList.toggle("over", o.remaining < 0);
    $(".value", tile).textContent = eur(o.remaining);
    $(".sub", tile).textContent = o.budget ? `restant sur ${eur(o.budget)} (engagements et sorties déduits)` : "à définir";
  }).catch(() => {});
};

// ---------------------------------------------------------------- commandes (liste d'achats)
// Boutons d'action ajoutés par app.js (colonne « Suivi ») ; délégation : un seul écouteur.
function orderDialog(todo) {
  openDialog(`<div class="dialog-head"><div><h2>Commander</h2><p class="muted">${esc(todo.label)}</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    <form class="form-grid" data-order-form>
      <label>Date de commande<input name="ordered_at" type="date" value="${S.data.today}"></label>
      <label>Prix (€)<input name="price" type="number" step="0.01" min="0" value="${todo.price ?? ""}"></label>
      <label>Frais de port (€)<input name="shipping" type="number" step="0.01" min="0" value="${todo.shipping ?? ""}"></label>
      <label>Boutique<input name="shop" maxlength="100" value="${esc(todo.shop || "")}"></label>
      <label>Référence / lot<input name="order_ref" maxlength="100" value="${esc(todo.order_ref || "")}"></label>
      <label>État<select name="condition"><option value="neuf">Neuf</option><option value="occasion" ${todo.condition === "occasion" ? "selected" : ""}>Occasion</option></select></label>
      <div class="toolbar"><button class="btn primary" type="submit">Enregistrer la commande</button></div>
    </form>`);
  $("[data-order-form]").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target), num = (k) => (f.get(k) === "" ? null : Number(f.get(k)));
    guarded(e.submitter, async () => {
      await send(`/api/todos/${todo.id}/order`, "POST", { ordered_at: f.get("ordered_at") || null, price: num("price"), shipping: num("shipping"),
        shop: f.get("shop") || null, order_ref: f.get("order_ref") || null, condition: f.get("condition") });
      closeDialog(); await reloadTodos(); render(); toast("Commande enregistrée : montant engagé.");
    });
  });
}

document.addEventListener("click", (e) => {
  const button = e.target.closest("[data-todo-action]");
  if (!button) return;
  const todo = S.todos.find((t) => String(t.id) === button.dataset.id);
  if (!todo) return;
  const action = button.dataset.todoAction;
  if (action === "order") { orderDialog(todo); return; }
  guarded(button, async () => {
    if (action === "receive") {
      const r = await send(`/api/todos/${todo.id}/receive`, "POST", {});
      toast(r.already ? "Déjà reçu : rien n'a changé." : "Reçu : tome ajouté à la collection.");
      await reload();
    } else if (action === "cancel") {
      await send(`/api/todos/${todo.id}/cancel`, "POST");
      toast("Commande annulée.");
    } else if (action === "refund") {
      const amount = prompt("Montant remboursé (€)", String((todo.price || 0) + (todo.shipping || 0)));
      if (amount === null) return;
      await send(`/api/todos/${todo.id}/refund`, "POST", { amount: Number(amount.replace(",", ".")) || 0 });
      toast("Remboursement enregistré.");
    } else if (action === "target") {
      const value = prompt("Prix cible (€) — vide pour retirer", todo.target_price ?? "");
      if (value === null) return;
      await send(`/api/todos/${todo.id}/target`, "PUT", { target_price: value.trim() === "" ? null : Number(value.replace(",", ".")) });
      toast("Prix cible enregistré.");
    }
    await reloadTodos(); render();
  });
});

function todoActions(t) {
  const b = (action, label, title) => `<button class="btn small ghost" type="button" data-todo-action="${action}" data-id="${t.id}" title="${title}">${label}</button>`;
  const parts = [];
  if (t.status === "a_acheter" || t.status === "abandonne") parts.push(b("order", "Commander", "Enregistrer une commande (montant engagé)"));
  if (t.status === "commande") parts.push(b("receive", "Reçu", "Réception : le tome devient possédé"), b("cancel", "Annuler", "Annuler la commande"));
  if (t.status === "achete") parts.push(b("refund", t.refund ? `Remb. ${eur(t.refund)}` : "Remboursement", "Enregistrer un remboursement"));
  if (t.kind === "volume" && t.status !== "achete") parts.push(b("target", t.target_price != null ? `Cible ${eur(t.target_price)}` : "Prix cible", "Prix cible : le plan d'achat attend ce prix"));
  return `<span class="todo-actions">${parts.join("")}</span>`;
}

// ---------------------------------------------------------------- fiche tome : exemplaires et corrections
const _openVolumeV2 = openVolume;
openVolume = async function openVolumeV3(id) { // eslint-disable-line no-global-assign
  await _openVolumeV2(id);
  const host = $("#volume-personal");
  if (!host) return;
  const section = document.createElement("div");
  section.id = "volume-v3";
  host.after(section);
  await renderVolumeV3(section, id);
};

async function renderVolumeV3(section, id) {
  const v = S.data.volumesById[id] || {};
  const copies = await getJSON(`/api/volumes/${encodeURIComponent(id)}/copies`);
  section.innerHTML = `
    <h3 class="mt">Lecture</h3>
    <div class="toolbar">${v.read
      ? `<span class="badge good">✓ Lu${v.read_at ? ` le ${dfr(v.read_at)}` : ""}</span><button class="btn small ghost" type="button" data-read-one="0">Marquer non lu</button>`
      : `<button class="btn small primary" type="button" data-read-one="1">✓ Lu</button>
         ${v.number > 1 ? `<button class="btn small" type="button" data-read-until>Lu jusqu'ici (t.1 → ${v.number})</button>` : ""}`}</div>
    <h3 class="mt">Exemplaires <span class="muted">· ${copies.count}</span></h3>
    ${copies.extra.length ? `<div class="shop-list">${copies.extra.map((c) => `<div class="shop-row"><span>${esc(c.condition || "état ?")}${c.location ? ` · ${esc(c.location)}` : ""}${c.paid_price != null ? ` · ${eur(c.paid_price)}` : ""}</span>
      <span><select data-copy-status="${c.id}" aria-label="Statut de l'exemplaire">${[["possede", "Possédé"], ["a_vendre", "À vendre"], ["vendu", "Vendu"]].map(([k, l]) =>
        `<option value="${k}" ${c.status === k ? "selected" : ""}>${l}</option>`).join("")}</select>
      ${c.status === "vendu" ? `<span class="muted">${eur(c.sold_price)}</span>` : ""}
      <button class="btn small ghost" data-copy-del="${c.id}" aria-label="Supprimer l'exemplaire">🗑</button></span></div>`).join("")}</div>`
      : `<p class="muted">${copies.owned ? "Un exemplaire (détails dans « Mon exemplaire »)." : "Pas encore possédé."}</p>`}
    <details><summary>${copies.owned ? "＋ Exemplaire supplémentaire (doublon, lecture…)" : "＋ Je l'ai (avec prix, état…)"}</summary>
      <form class="form-grid" data-copy-form>
        <label>État<input name="condition" maxlength="40" placeholder="neuf, très bon, abîmé…"></label>
        <label>Emplacement<input name="location" maxlength="120"></label>
        <label>Prix payé (€)<input name="paid_price" type="number" step="0.01" min="0"></label>
        <label>Date d'achat<input name="purchase_date" type="date"></label>
        <label>Boutique<input name="shop" maxlength="100"></label>
        <div><button class="btn" type="submit">Ajouter</button></div>
      </form></details>
    <details class="mt"><summary>✎ Corriger les informations</summary>
      <p class="muted">${String(id).startsWith("local-") ? "Tome créé ici : la modification est directe." : "Correction verrouillée : elle prime sur la source et survit aux synchronisations. « Annuler » revient à la valeur de la source."}</p>
      <form class="form-grid" data-fix-form>
        <label>Date de sortie<input name="release_date" type="date" value="${esc(v.release_date || "")}"></label>
        <label>ISBN<input name="isbn" maxlength="20" value="${esc(v.isbn || "")}"></label>
        <label>Titre du tome<input name="title" maxlength="200" value="${esc(v.title || "")}"></label>
        <div class="toolbar"><button class="btn" type="submit">Enregistrer</button>
          ${String(id).startsWith("local-") ? "" : '<button class="btn ghost" type="button" data-fix-reset>Annuler mes corrections</button>'}</div>
      </form></details>`;
  section.querySelectorAll("[data-read-one]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/volumes/${encodeURIComponent(id)}/read`, "POST", { read: b.dataset.readOne === "1" });
    await reload(); renderVolumeV3(section, id);
  })));
  $("[data-read-until]", section)?.addEventListener("click", (e) => guarded(e.target, async () => {
    const r = await send(`/api/volumes/${encodeURIComponent(id)}/read-until`, "POST", { read: true });
    toast(`${r.changed} tome(s) marqué(s) lus.`); await reload(); renderVolumeV3(section, id);
  }));
  section.querySelectorAll("[data-copy-status]").forEach((s) => s.addEventListener("change", () => guarded(null, async () => {
    const body = { status: s.value };
    if (s.value === "vendu") {
      const price = prompt("Prix de vente (€)", "");
      if (price === null) { s.value = "a_vendre"; return; }
      body.sold_price = Number(price.replace(",", ".")) || 0;
    }
    await send(`/api/copies/${s.dataset.copyStatus}`, "PATCH", body);
    renderVolumeV3(section, id);
  })));
  section.querySelectorAll("[data-copy-del]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/copies/${b.dataset.copyDel}`, "DELETE"); renderVolumeV3(section, id);
  })));
  $("[data-copy-form]", section).addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    guarded(e.submitter, async () => {
      const r = await send("/api/copies", "POST", { volume_id: id, condition: f.get("condition") || null, location: f.get("location") || null,
        paid_price: f.get("paid_price") ? Number(f.get("paid_price")) : null, purchase_date: f.get("purchase_date") || null, shop: f.get("shop") || null });
      toast(r.mode === "premier" ? "Ajouté à la collection." : "Exemplaire supplémentaire ajouté.");
      await reload(); renderVolumeV3(section, id);
    });
  });
  $("[data-fix-form]", section).addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    guarded(e.submitter, async () => {
      for (const field of ["release_date", "isbn", "title"]) {
        const value = f.get(field) || null;
        if ((value || null) !== (v[field] || null)) await send(`/api/catalog/volume/${encodeURIComponent(id)}`, "PUT", { field, value });
      }
      toast("Informations corrigées."); await reload();
    });
  });
  $("[data-fix-reset]", section)?.addEventListener("click", (e) => guarded(e.target, async () => {
    await send(`/api/catalog/volume/${encodeURIComponent(id)}/corrections`, "DELETE");
    toast("Valeurs de la source rétablies."); await reload(); closeDialog();
  }));
}

// ---------------------------------------------------------------- réglages : connecteurs
const _reglagesV2 = VIEWS.reglages;
VIEWS.reglages = (root) => {
  _reglagesV2(root);
  const grid = $(".grid", root);
  if (!grid) return;
  const card = document.createElement("section");
  card.className = "card wide";
  card.id = "connectors-card";
  card.innerHTML = '<h2>Connecteurs externes</h2><p class="muted">Chargement…</p>';
  grid.prepend(card);
  renderConnectors(card);
};

async function renderConnectors(card) {
  const list = await getJSON("/api/connectors");
  card.innerHTML = `<h2>Connecteurs externes</h2>
    <p class="muted">Tous facultatifs : votre collection fonctionne sans eux, sans Internet. Un connecteur désactivé ne fait aucune requête.</p>
    <div class="shop-list">${list.map((c) => `<div class="shop-row connector">
      <span><strong>${esc(c.name)}</strong> ${c.capabilities.map((x) => `<span class="badge">${esc(x.label)}</span>`).join(" ")}<br>
        <span class="muted">${esc(c.terms)}</span><br>
        <span class="muted">${c.last_ok ? `Dernier succès ${dfr(c.last_ok)}` : "Jamais utilisé"}${c.last_error ? ` · dernière erreur ${dfr(c.last_error_at)} : ${esc(c.last_error)}` : ""}</span></span>
      <label class="switch"><input type="checkbox" data-connector="${esc(c.id)}" ${c.enabled ? "checked" : ""} aria-label="Activer ${esc(c.name)}"> ${c.enabled ? "Actif" : "Inactif"}</label>
    </div>`).join("")}</div>`;
  card.querySelectorAll("[data-connector]").forEach((input) => input.addEventListener("change", () => guarded(null, async () => {
    await send(`/api/connectors/${input.dataset.connector}`, "PUT", { enabled: input.checked });
    toast(`${input.checked ? "Activé" : "Désactivé"}.`);
    renderConnectors(card);
  })));
}

// ---------------------------------------------------------------- fiche édition : coffrets, autre édition
const _openEditionV2 = openEdition;
openEdition = function openEditionV3(id) { // eslint-disable-line no-global-assign
  _openEditionV2(id);
  const e = S.data.editionsById[id];
  const body = $("#dialog-body");
  if (!e || !body || $("#edition-v3", body)) return;
  const section = document.createElement("div");
  section.id = "edition-v3";
  body.append(section);
  renderEditionV3(section, e);
};

async function renderEditionV3(section, e) {
  const boxes = (await getJSON("/api/boxes")).filter((b) => b.edition_id === e.id);
  section.innerHTML = `
    <form class="toolbar mt" data-range-form>
      <label class="facet"><span>Tomes</span><input name="numbers" required maxlength="500" placeholder="ex. 3-12, 15" aria-label="Numéros de tomes"></label>
      <button class="btn" type="submit" name="owned" value="1">✓ Je les ai</button>
      <button class="btn ghost" type="submit" name="owned" value="0">Je ne les ai plus</button>
    </form>
    <h3 class="mt">Coffrets</h3>
    ${boxes.length ? `<div class="shop-list">${boxes.map((b) => `<div class="shop-row"><span><strong>${esc(b.title)}</strong>
        ${b.numbers.length ? `<span class="muted">t. ${esc(ranges(b.numbers))}</span>` : ""}${b.price != null ? ` · ${eur(b.price)}` : ""}</span>
        <label class="switch"><input type="checkbox" data-box="${esc(b.id)}" ${b.owned ? "checked" : ""}> Possédé</label></div>`).join("")}</div>`
      : '<p class="muted">Aucun coffret enregistré pour cette édition.</p>'}
    <details><summary>＋ Ajouter un coffret</summary>
      <form class="form-grid" data-box-form>
        <label>Nom<input name="title" required maxlength="200" placeholder="Coffret tomes 1 à 3"></label>
        <label>Tomes contenus<input name="numbers" maxlength="200" placeholder="1-3"></label>
        <label>Prix (€)<input name="price" type="number" step="0.01" min="0"></label>
        <label>ISBN<input name="isbn" maxlength="20"></label>
        <label class="check"><input type="checkbox" name="owned"> Je le possède (ses tomes deviennent possédés)</label>
        <div><button class="btn" type="submit">Ajouter le coffret</button></div>
      </form></details>
    <details class="mt"><summary>＋ Ajouter une autre édition de cette série (collector, perfect…)</summary>
      <form class="form-grid" data-edition-form>
        <label>Nom de l'édition<input name="title" required maxlength="200" placeholder="Perfect Edition"></label>
        <label>Éditeur<input name="publisher" maxlength="120" value="${esc(e.publisher === "Éditeur inconnu" ? "" : e.publisher)}"></label>
        <label>Tomes parus<input name="released" type="number" min="0" max="2000" value="1"></label>
        <label>Tomes possédés<input name="owned" maxlength="500" placeholder="1-3, 5"></label>
        <label>Statut<select name="status"><option value="en_cours">En cours</option><option value="terminee">Terminée</option><option value="arret">Arrêt de commercialisation</option></select></label>
        <div><button class="btn" type="submit">Créer l'édition</button></div>
      </form></details>`;
  $("[data-range-form]", section).addEventListener("submit", (ev) => {
    ev.preventDefault();
    const owned = ev.submitter?.value !== "0";
    guarded(ev.submitter, async () => {
      const r = await send(`/api/editions/${encodeURIComponent(e.id)}/owned-range`, "POST", { numbers: new FormData(ev.target).get("numbers"), owned });
      toast(`${r.changed} tome(s) ${owned ? "ajouté(s)" : "retiré(s)"}${r.missing_numbers.length ? ` · inconnus : ${r.missing_numbers.join(", ")}` : ""}.`);
      await reload(); openEdition(e.id);
    });
  });
  section.querySelectorAll("[data-box]").forEach((box) => box.addEventListener("change", () => guarded(null, async () => {
    const r = await send(`/api/boxes/${encodeURIComponent(box.dataset.box)}/owned`, "PUT", { owned: box.checked });
    toast(box.checked ? `Coffret possédé${r.volumes_marked ? ` · ${r.volumes_marked} tome(s) ajouté(s)` : ""}.` : "Coffret retiré (ses tomes restent possédés).");
    await reload(); openEdition(e.id);
  })));
  $("[data-box-form]", section).addEventListener("submit", (ev) => {
    ev.preventDefault();
    const f = new FormData(ev.target);
    guarded(ev.submitter, async () => {
      await send("/api/boxes", "POST", { edition_id: e.id, title: f.get("title"), numbers: f.get("numbers") || "",
        price: f.get("price") ? Number(f.get("price")) : null, isbn: f.get("isbn") || null, owned: f.has("owned") });
      toast("Coffret ajouté."); await reload(); openEdition(e.id);
    });
  });
  $("[data-edition-form]", section).addEventListener("submit", (ev) => {
    ev.preventDefault();
    const f = new FormData(ev.target);
    guarded(ev.submitter, async () => {
      const r = await send(`/api/series/${encodeURIComponent(e.series_id)}/editions`, "POST", { title: f.get("title"), publisher: f.get("publisher") || "",
        released: Number(f.get("released")) || 0, owned: f.get("owned") || "", status: f.get("status") });
      toast("Édition créée."); await reload(); openEdition(r.edition_id);
    });
  });
}


// ---------------------------------------------------------------- installer l'application (PWA)
// Chrome / Edge / Android : l'événement beforeinstallprompt permet un vrai bouton « Installer ».
// iPhone / iPad (Safari) : pas d'API, on explique Partager → « Sur l'écran d'accueil ».
const Install = { prompt: null };
const isStandalone = () => window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const isIos = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

function installButton() {
  let button = $("#install-btn");
  if (isStandalone() || (!Install.prompt && !isIos())) { button?.remove(); return; }
  if (!button) {
    button = document.createElement("button");
    button.id = "install-btn";
    button.type = "button";
    button.className = "btn ghost small install-btn";
    button.textContent = "Installer l'app";
    button.title = "Installer MangaTrack comme une application";
    $(".top-actions").prepend(button);
    button.addEventListener("click", installApp);
  }
}

async function installApp() {
  if (Install.prompt) {
    Install.prompt.prompt();
    const choice = await Install.prompt.userChoice.catch(() => null);
    Install.prompt = null;
    if (choice?.outcome === "accepted") toast("MangaTrack est installé : retrouvez-le sur votre écran d'accueil.");
    installButton();
    return;
  }
  openDialog(`<div class="dialog-head"><div><h2>Installer MangaTrack</h2>
      <p class="muted">L'application s'ouvre ensuite en plein écran, comme une app, et reste consultable sans le serveur.</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    ${installHelp()}`);
}

function installHelp() {
  return `<ol class="install-steps">
      <li><strong>iPhone / iPad (Safari)</strong> : bouton <em>Partager</em> ⬆︎ → <em>Sur l'écran d'accueil</em> → <em>Ajouter</em>.</li>
      <li><strong>Android (Chrome)</strong> : menu ⋮ → <em>Installer l'application</em> (ou le bouton « Installer l'app » en haut).</li>
      <li><strong>Ordinateur (Chrome, Edge)</strong> : icône d'installation dans la barre d'adresse, ou bouton « Installer l'app ».</li>
    </ol>
    <p class="muted">Condition : une adresse HTTPS dont le certificat est approuvé par l'appareil (certificat Caddy du serveur importé, ou nom de domaine). Sinon le navigateur ne propose pas l'installation.</p>`;
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  Install.prompt = event;
  installButton();
});
window.addEventListener("appinstalled", () => { Install.prompt = null; installButton(); });
document.addEventListener("DOMContentLoaded", installButton);

const _reglagesInstall = VIEWS.reglages;
VIEWS.reglages = (root) => {
  _reglagesInstall(root);
  const grid = $(".grid", root);
  if (!grid) return;
  const card = document.createElement("section");
  card.className = "card";
  card.id = "install-card";
  card.innerHTML = `<h2>Application mobile</h2>
    <p>${isStandalone() ? '<span class="badge good">Installée</span> Vous utilisez déjà MangaTrack en mode application.'
      : `<button class="btn primary" type="button" data-install>Installer MangaTrack</button>`}</p>${installHelp()}`;
  grid.append(card);
  $("[data-install]", card)?.addEventListener("click", installApp);
};


// ---------------------------------------------------------------- base tarifaire : prix par éditeur
const _reglagesPrices = VIEWS.reglages;
VIEWS.reglages = (root) => {
  _reglagesPrices(root);
  const grid = $(".grid", root);
  if (!grid) return;
  const card = document.createElement("section");
  card.className = "card";
  card.id = "publisher-prices-card";
  grid.append(card);
  renderPublisherPrices(card);
};

function renderPublisherPrices(card, proposal = null) {
  const current = { ...(S.data.settings.price_by_publisher || {}) };
  const publishers = [...new Set(S.data.editions.map((e) => e.publisher).filter((p) => p && p !== "Éditeur inconnu"))].sort((a, b) => a.localeCompare(b, "fr"));
  const proposed = Object.fromEntries((proposal?.publishers || []).map((r) => [r.name, r]));
  card.innerHTML = `<h2>Prix par éditeur</h2>
    <p class="muted">Ordre de valorisation d'un tome : prix neuf relevé → prix de l'édition (fiche) → édition spéciale → <strong>prix de l'éditeur</strong> → prix du type → défaut. Vide = prix du type.</p>
    <div class="toolbar"><button class="btn small" type="button" data-learn>Proposer depuis mes prix payés et relevés</button></div>
    ${proposal ? `<p class="muted">${proposal.samples} prix analysés ; proposition = médiane, au moins ${proposal.min_samples} exemples par éditeur, éditions spéciales et occasion exclues.${proposal.publishers.length ? "" : " Pas encore assez de données."}</p>` : ""}
    <form class="form-grid" data-publisher-prices>
      ${publishers.map((p) => `<label>${esc(p)}${proposed[p] ? ` <span class="badge accent">proposé ${eur(proposed[p].median)} · ${proposed[p].samples} ex.</span>` : ""}
        <input type="number" step="0.01" min="0" name="${esc(p)}" value="${proposed[p] ? proposed[p].median : current[p] ?? ""}" placeholder="prix du type"></label>`).join("")}
      <div class="toolbar"><button class="btn primary" type="submit">Enregistrer</button></div>
    </form>`;
  $("[data-learn]", card).addEventListener("click", (e) => guarded(e.target, async () => {
    renderPublisherPrices(card, await getJSON("/api/prices/learn"));
    card.classList.add("open");
  }));
  $("[data-publisher-prices]", card).addEventListener("submit", (e) => {
    e.preventDefault();
    const values = {};
    for (const [name, value] of new FormData(e.target).entries()) if (value !== "") values[name] = Number(value);
    guarded(e.submitter, async () => {
      S.data.settings = await send("/api/settings", "PUT", { price_by_publisher: values });
      toast("Prix par éditeur enregistrés."); await reload();
    });
  });
}

/* Achats › Budget (lot L5). Tous les chiffres viennent du serveur (/api/budget/overview, /api/ledger) :
   aucun recalcul côté client, donc un seul « payé » partout.
   - payé = registre des dépenses (achats + port − remboursements) ;
   - engagé = commandes en cours + précommandes imputées au mois (pas encore payées) ;
   - sorties prévues = tomes suivis à paraître ce mois, au prix public ou estimé (pas engagés) ;
   - à compléter = coût des tomes manquants des séries suivies, et combien de mois de budget cela représente.
   Le budget, c'est ce que l'on met de côté pour compléter : la valeur actuelle de la collection
   (ce qu'elle coûterait aujourd'hui) est dans Statistiques › Finances, pas ici. */

import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { setQuery } from "../core/router.js";
import {
  Button, EmptyState, ErrorState, Field, Meter, Modal, Notice, Skeleton, Switch, Tag, confirmDialog, guard, h, input, select,
} from "../core/ui.js";
import { date, eur, month as fmtMonth, num, plural } from "../core/format.js";
import { budgetSettings, fetchOverview, moneyInput, readMoney, thisMonth, today } from "./achats-common.js";

const shift = (ym, delta) => {
  const [y, m] = ym.split("-").map(Number);
  const i = y * 12 + m - 1 + delta;
  return `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
};

export function render(body, params) {
  let month = /^\d{4}-\d{2}$/.test(params.query?.mois || "") ? params.query.mois : thisMonth();
  let token = 0;
  const host = h("div", { class: "stack budget" });
  body.append(host);

  async function draw() {
    const mine = ++token;
    host.replaceChildren(Skeleton({ kind: "lines", count: 8 }));
    let ov; let ledger; let budgets;
    try {
      [ov, ledger, budgets] = await Promise.all([fetchOverview(month), get(`/api/ledger?from=${month}&to=${month}`), get("/api/budgets")]);
    } catch (error) {
      if (mine === token) host.replaceChildren(ErrorState({ message: error.message, onRetry: draw }));
      return;
    }
    if (mine !== token) return;
    // replaceChildren convertirait un null en texte « null » : on filtre les blocs absents.
    host.replaceChildren(...[
      monthNav(),
      hero(ov),
      cards(ov),
      completeCard(ov),
      ov.month === thisMonth() ? null : Notice({ text: "Mois passé ou à venir : l'« engagé » ne compte que les précommandes imputées à ce mois ; les commandes en cours comptent dans le mois courant." }),
      h("div", { class: "card-grid" }, annualCard(ov), seriesCard(ov, budgets), historyCard(ov)),
      ledgerCard(ledger),
      settingsCard(budgets)].filter(Boolean));
  }

  function go(m) { month = m; setQuery({ mois: m === thisMonth() ? null : m }); draw(); }

  function monthNav() {
    return h("div", { class: "row budget-month" },
      Button({ label: "Mois précédent", icon: "chevron-left", iconOnly: true, variant: "ghost", onClick: () => go(shift(month, -1)) }),
      h("h2", { class: "budget-month-title", text: new Date(`${month}-01T00:00:00`).toLocaleDateString("fr-FR", { month: "long", year: "numeric" }) }),
      Button({ label: "Mois suivant", icon: "chevron-right", iconOnly: true, variant: "ghost", onClick: () => go(shift(month, 1)) }),
      month !== thisMonth() ? Button({ label: "Ce mois-ci", size: "small", variant: "ghost", onClick: () => go(thisMonth()) }) : null);
  }

  function hero(ov) {
    if (!ov.budget) {
      return h("section", { class: "card budget-hero" },
        h("p", { class: "stat-label", text: "Budget du mois" }),
        h("p", { class: "stat-value", text: "Non défini" }),
        h("p", { class: "muted", text: `Déjà payé ce mois : ${eur(ov.paid)} · engagé : ${eur(ov.committed)}.` }),
        Button({ label: "Définir mon budget", icon: "euro", variant: "primary", onClick: () => document.getElementById("budget-reglages")?.scrollIntoView({ behavior: "smooth" }) }));
    }
    const used = ov.paid + ov.committed;
    const over = ov.available < 0;
    const overForecast = !over && ov.remaining < 0;
    return h("section", { class: ["card budget-hero", over && "is-over"] },
      h("div", { class: "row-between" },
        h("div", { class: "stat" }, h("span", { class: "stat-label", text: "Reste à dépenser" }),
          h("span", { class: "stat-value", dataset: { testid: "budget-disponible" }, text: eur(ov.available) }),
          h("span", { class: "muted small", text: `Budget ${eur(ov.budget)} − payé ${eur(ov.paid)} − engagé ${eur(ov.committed)}` })),
        h("div", { class: "stat" }, h("span", { class: "stat-label", text: "Après les sorties prévues" }),
          h("span", { class: "stat-value budget-small-value", text: eur(ov.remaining) }),
          h("span", { class: "muted small", text: `sorties prévues ${eur(ov.estimated)} (prix publics ou estimés)` }))),
      Meter({ value: Math.min(used, ov.budget), max: ov.budget, tone: over ? "danger" : "brand", label: `Utilisé ${eur(used)} sur ${eur(ov.budget)}` }),
      over ? Notice({ tone: "warn", text: `Dépassement de ${eur(-ov.available)} : le payé et l'engagé dépassent le budget du mois${ov.strict ? " (budget strict)" : ""}.` })
        : overForecast ? Notice({ tone: "warn", text: `Attention : avec les sorties prévues, le mois dépasserait de ${eur(-ov.remaining)}.` }) : null);
  }

  /** Ce qui pèse sur le mois : payé, engagé, sorties prévues (le budget et le reste sont dans l'en-tête). */
  function cards(ov) {
    const stat = (label, value, sub, testid) => h("div", { class: "card budget-stat" },
      h("span", { class: "stat-label", text: label }), h("span", { class: "stat-value", dataset: { testid }, text: value }), sub ? h("span", { class: "muted xs", text: sub }) : null);
    const unknown = ov.unknown_prices || {};
    const pre = ov.preorders || {};
    return h("div", { class: "budget-stats" },
      stat("Payé ce mois", eur(ov.paid), [ov.refunds ? `dont remboursements −${eur(ov.refunds)}` : null, ov.shipping ? `dont port ${eur(ov.shipping)}` : null, unknown.paid_without_price ? `${plural(unknown.paid_without_price, "achat")} sans prix` : null].filter(Boolean).join(" · ") || "achats, port et remboursements", "budget-paye"),
      stat("Engagé", eur(ov.committed), [`${plural(ov.orders?.count || 0, "commande")} en cours${ov.month === thisMonth() ? "" : " (mois courant)"}`, pre.this_month ? `${plural(pre.this_month, "précommande")} ce mois` : null, "pas encore payé"].filter(Boolean).join(" · "), "budget-engage"),
      stat("Sorties prévues", eur(ov.estimated), unknown.undated_releases ? plural(unknown.undated_releases, "sortie sans date non comptée", "sorties sans date non comptées") : "tomes suivis à paraître ce mois, pas encore commandés", "budget-sorties"));
  }

  /** Objectif du budget : compléter ses séries. Coût des tomes manquants et durée au budget actuel. */
  function completeCard(ov) {
    const cost = Number(ov.completion_cost) || 0;
    const missing = ov.missing_count || 0;
    const monthly = Number(ov.budget_base || ov.budget) || 0;
    const months = monthly > 0 && cost > 0 ? Math.ceil(cost / monthly) : null;
    return h("section", { class: "card stack-s", dataset: { testid: "budget-completer" } },
      h("div", { class: "row-between" },
        h("div", { class: "stat" }, h("span", { class: "stat-label", text: "Pour compléter vos séries" }),
          h("span", { class: "stat-value budget-small-value", dataset: { testid: "budget-completer-cout" }, text: missing ? eur(cost) : "Rien à compléter" }),
          missing ? h("span", { class: "muted small", text: `${plural(missing, "tome manquant", "tomes manquants")} (prix publics ou estimés)` }) : null),
        h("div", { class: "btn-row" },
          missing ? Button({ label: "Voir le plan d'achat", icon: "star", size: "small", href: "#/achats/plan" }) : null)),
      missing ? h("p", { class: "small", text: months
        ? `Au budget de ${eur(monthly)} par mois, il faut environ ${plural(months, "mois", "mois")}${months >= 12 ? ` (${num(Math.round(months / 1.2) / 10)} ans)` : ""}, hors nouvelles sorties.`
        : "Définissez un budget mensuel pour savoir en combien de mois vous pouvez tout compléter." }) : null);
  }

  function annualCard(ov) {
    const a = ov.annual || {};
    return h("section", { class: "card stack-s" }, h("h3", { text: `Année ${ov.month.slice(0, 4)}` }),
      h("dl", { class: "kv" },
        h("dt", { text: "Budget annuel" }), h("dd", { class: "num", text: a.budget != null ? eur(a.budget) : "non défini" }),
        h("dt", { text: "Payé depuis janvier" }), h("dd", { class: "num", dataset: { testid: "budget-annuel-paye" }, text: eur(a.paid) }),
        a.remaining != null ? [h("dt", { text: "Reste" }), h("dd", { class: ["num", a.remaining < 0 && "is-negative"], text: eur(a.remaining) })] : null),
      a.budget ? Meter({ value: Math.min(a.paid, a.budget), max: a.budget, tone: a.paid > a.budget ? "danger" : "brand", label: "Budget annuel utilisé" }) : null);
  }

  function seriesCard(ov, budgets) {
    const rows = ov.series_budgets || [];
    return h("section", { class: "card stack-s" }, h("h3", { text: "Budgets par série" }),
      rows.length ? h("ul", { class: "list" }, rows.map((b) => h("li", { class: "list-row" },
        h("span", { class: "list-row-main" }, h("span", { text: b.series || "Série inconnue" }),
          h("small", { text: `${b.period === "annuel" ? "Annuel" : "Mensuel"} ${eur(b.amount)} · payé ${eur(b.spent)} · reste ${eur(b.remaining)}` })),
        b.remaining < 0 ? Tag("Dépassé", { tone: "missing", icon: "alert" }) : null,
        Button({ label: `Supprimer le budget ${b.series || ""}`, icon: "trash", iconOnly: true, variant: "ghost", size: "small", onClick: (e) => removeBudget(b.id, e.currentTarget) }))))
        : h("p", { class: "muted small", text: "Aucun. Utile pour plafonner une série chère (collector, intégrale)." }),
      Button({ label: "Budget par série", icon: "plus", size: "small", onClick: () => budgetDialog("series") }));
  }

  function historyCard(ov) {
    const hist = ov.history || [];
    const max = Math.max(...hist.map((m) => m.paid), ov.budget || 0, 1);
    return h("section", { class: "card stack-s budget-history" }, h("h3", { text: "Payé sur 12 mois" }),
      h("ol", { class: "bars", "aria-label": "Montant payé par mois" }, hist.map((m) => h("li", { class: ["bar", m.month === ov.month && "is-current", ov.budget && m.paid > ov.budget && "is-over"], vars: { "--p": Math.round((m.paid / max) * 100) }, title: `${fmtMonth(m.month)} : ${eur(m.paid)}` },
        h("span", { class: "bar-value num", text: m.paid ? eur(m.paid, { round: true }) : "" }),
        h("span", { class: "bar-fill", "aria-hidden": "true" }),
        h("span", { class: "bar-label", text: new Date(`${m.month}-01T00:00:00`).toLocaleDateString("fr-FR", { month: "narrow" }) }),
        h("span", { class: "sr-only", text: `${fmtMonth(m.month)} : ${eur(m.paid)}` })))),
      ov.budget ? h("p", { class: "muted xs", text: `Barre marquée : au-dessus du budget mensuel actuel (${eur(ov.budget)}).` }) : null);
  }

  const KIND = { achat: "Achat", port: "Port", remboursement: "Remboursement", revente: "Revente" };
  const SOURCE = { todo: "liste d'achats", exemplaire: "tome", copie: "exemplaire", coffret: "coffret", manuel: "saisie manuelle" };
  function ledgerCard(ledger) {
    const lines = ledger.lines || [];
    const t = ledger.totals || {};
    return h("section", { class: "card stack-s", id: "registre" },
      h("div", { class: "row-between" }, h("h3", { text: "Registre des dépenses" }), Button({ label: "Ajouter une dépense", icon: "plus", size: "small", onClick: ledgerDialog })),
      h("p", { class: "muted small", dataset: { testid: "registre-total" }, text: `${plural(lines.length, "ligne")} · payé ${eur(t.paid)} (achats ${eur(t.purchases)} + port ${eur(t.shipping)} − remboursements ${eur(t.refunds)})${t.resale ? ` · revente ${eur(t.resale)} à part` : ""}` }),
      lines.length ? h("ul", { class: "list ledger-list" }, lines.map((l) => h("li", { class: "list-row", dataset: { kind: l.kind } },
        h("span", { class: "list-row-main" },
          h("span", { text: l.series ? `${l.series}${l.number != null ? ` t.${l.number}` : ""}` : (l.label || KIND[l.kind]) }),
          h("small", { text: [date(l.booked_on), KIND[l.kind], SOURCE[l.source] || l.source, l.shop].filter(Boolean).join(" · ") })),
        h("b", { class: ["num", l.kind === "remboursement" && "is-credit"], text: l.kind === "remboursement" ? `−${eur(Math.abs(l.amount))}` : eur(l.amount) }),
        l.source === "manuel" ? Button({ label: "Supprimer la ligne", icon: "trash", iconOnly: true, variant: "ghost", size: "small", onClick: (e) => removeLine(l.id, e.currentTarget) }) : null)))
        : EmptyState({ icon: "euro", title: "Aucune dépense ce mois-ci", text: "Les achats reçus, les achats en magasin et vos saisies apparaissent ici." }));
  }

  function settingsCard(budgets) {
    const st = budgetSettings();
    const annual = budgets.find((b) => b.period === "annuel" && b.scope === "global");
    const form = h("form", { class: "stack-s" },
      h("div", { class: "form-grid form-grid--compact" },
        Field({ label: "Budget mensuel (€)", control: moneyInput("monthly", st.monthly ? String(st.monthly).replace(".", ",") : "") }),
        Field({ label: "Frais de port par commande (€)", control: moneyInput("shipping", st.shipping ? String(st.shipping).replace(".", ",") : ""), help: "Utilisé par le plan d'achat." })),
      Switch({ name: "strict", label: "Budget strict : signaler tout achat qui dépasse", checked: st.strict }),
      Switch({ name: "carry", label: "Reporter le reste non dépensé sur le mois suivant", checked: st.carry }),
      h("div", { class: "form-actions" }, Button({ label: "Enregistrer", type: "submit", variant: "primary" })));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      await guard(form.querySelector("[type=submit]"), async () => {
        const values = { monthly_budget: readMoney(form, "monthly", "Budget mensuel") ?? 0, shipping_per_order: readMoney(form, "shipping", "Frais de port") ?? 0,
          budget_strict: form.elements.strict.checked, budget_carry_over: form.elements.carry.checked };
        await send("/api/settings", "PUT", values);
        store.patchSettings(values);
        draw();
      }, { success: "Budget enregistré" });
    });
    return h("section", { class: "card stack-s", id: "budget-reglages" }, h("h3", { text: "Réglages du budget" }), form,
      h("div", { class: "row-between budget-annual-row" },
        h("span", { class: "small", text: annual ? `Budget annuel : ${eur(annual.amount)}` : "Pas de budget annuel." }),
        h("div", { class: "btn-row" },
          annual ? Button({ label: "Retirer", icon: "trash", size: "small", variant: "ghost", onClick: (e) => removeBudget(annual.id, e.currentTarget) }) : null,
          Button({ label: annual ? "Remplacer" : "Budget annuel", icon: "plus", size: "small", onClick: () => budgetDialog("annuel", annual) }),
          Button({ label: "Budget exceptionnel", icon: "plus", size: "small", onClick: () => budgetDialog("exceptionnel") }))));
  }

  function budgetDialog(kind, replace) {
    const seriesOptions = store.seriesList().filter((s) => s.following).sort((a, b) => a.title.localeCompare(b.title, "fr")).map((s) => [s.id, s.title]);
    const form = h("form", { class: "form-grid form-grid--compact" },
      kind === "series" ? Field({ label: "Série", full: true, control: select({ name: "series" }, seriesOptions) }) : null,
      kind === "series" ? Field({ label: "Période", control: select({ name: "period", value: "mensuel" }, [["mensuel", "Par mois"], ["annuel", "Par an"]]) }) : null,
      kind === "exceptionnel" ? Field({ label: "Mois concerné", control: input({ name: "month", type: "month", value: month }) }) : null,
      kind === "exceptionnel" ? Field({ label: "Motif", control: input({ name: "label", maxlength: "80", placeholder: "Convention, anniversaire…" }) }) : null,
      Field({ label: "Montant (€)", control: moneyInput("amount", "") }));
    const titles = { series: "Budget par série", annuel: "Budget annuel", exceptionnel: "Budget exceptionnel (s'ajoute au mois)" };
    Modal({ title: titles[kind], content: form, actions: [{ label: "Annuler", variant: "ghost", value: false }, {
      label: "Enregistrer", variant: "primary", onClick: async (e, m) => {
        await guard(e.currentTarget, async () => {
          const amount = readMoney(form, "amount", "Montant");
          if (amount === null) throw new Error("Montant : obligatoire.");
          let payload;
          if (kind === "series") payload = { period: form.elements.period.value, amount, scope: "series", scope_id: form.elements.series.value };
          else if (kind === "annuel") payload = { period: "annuel", amount, scope: "global" };
          else payload = { period: "exceptionnel", amount, scope: "global", label: `${form.elements.month.value} ${form.elements.label.value.trim()}`.trim() };
          await send("/api/budgets", "POST", payload);
          if (replace) await send(`/api/budgets/${replace.id}`, "DELETE");
          m.close(true);
          draw();
        }, { success: "Budget enregistré" });
      },
    }] });
  }

  async function removeBudget(id, btn) {
    if (!await confirmDialog({ title: "Supprimer ce budget ?", text: "Les dépenses ne changent pas.", confirmLabel: "Supprimer", danger: true })) return;
    await guard(btn, async () => { await send(`/api/budgets/${id}`, "DELETE"); draw(); }, { success: "Budget supprimé" });
  }

  function ledgerDialog() {
    const form = h("form", { class: "form-grid form-grid--compact" },
      Field({ label: "Type", control: select({ name: "kind", value: "achat" }, [["achat", "Achat"], ["port", "Frais de port"], ["remboursement", "Remboursement"], ["revente", "Revente"]]) }),
      Field({ label: "Montant (€)", control: moneyInput("amount", "") }),
      Field({ label: "Date de débit", control: input({ name: "booked_on", type: "date", value: month === thisMonth() ? today() : `${month}-01` }) }),
      Field({ label: "Libellé", full: true, control: input({ name: "label", maxlength: "200", placeholder: "Port commande groupée, artbook…" }) }),
      Field({ label: "Boutique", control: input({ name: "shop", maxlength: "100" }) }));
    Modal({ title: "Ajouter une dépense au registre", content: [form, Notice({ text: "Pour un tome, préférez « J'ai acheté » (mode magasin) ou « Reçu » : la possession suit." })],
      actions: [{ label: "Annuler", variant: "ghost", value: false }, {
        label: "Ajouter", variant: "primary", icon: "plus", onClick: async (e, m) => {
          await guard(e.currentTarget, async () => {
            const amount = readMoney(form, "amount", "Montant");
            if (!amount) throw new Error("Montant : obligatoire et supérieur à 0.");
            const label = form.elements.label.value.trim();
            if (!label) throw new Error("Libellé : obligatoire.");
            await send("/api/ledger", "POST", { kind: form.elements.kind.value, amount, booked_on: form.elements.booked_on.value, label, shop: form.elements.shop.value.trim() || null });
            m.close(true);
            draw();
          }, { success: "Dépense ajoutée" });
        },
      }] });
  }

  async function removeLine(id, btn) {
    if (!await confirmDialog({ title: "Supprimer cette ligne ?", text: "Seules les saisies manuelles se suppriment ici.", confirmLabel: "Supprimer", danger: true })) return;
    await guard(btn, async () => { await send(`/api/ledger/${id}`, "DELETE"); draw(); }, { success: "Ligne supprimée" });
  }

  draw();
  const off = store.subscribe(() => draw(), "todos");
  return () => { off(); token += 1; };
}


/* Onglets secondaires de la collection : Lecture (/api/reading), Prêts (/api/loans),
   Doublons / à vendre (exemplaires supplémentaires), Idées (/api/recommendations + fiche découverte). */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { href, navigate } from "../core/router.js";
import {
  Button, Cover, EmptyState, ErrorState, Field, Meter, Modal, SectionHead, Skeleton, Tag,
  guard, h, icon, input, select, toast,
} from "../core/ui.js";
import { date, eur, num, plural, relative } from "../core/format.js";
import { runPool } from "./collection-shared.js";
import { activeConnectors } from "./serie-actions.js";
import { getView, setView } from "../core/state.js";

/** Affiche un squelette, charge, puis dessine ; « Réessayer » en cas d'erreur. */
async function loading(host, load, draw) {
  host.replaceChildren(Skeleton({ kind: "lines", count: 6 }));
  try {
    const data = await load();
    draw(data);
  } catch (error) {
    host.replaceChildren(ErrorState({ message: error.message, onRetry: () => loading(host, load, draw) }));
  }
}
const seriesHref = (sid) => href("/serie", sid);
const tomeHref = (vid) => {
  const v = store.volume(vid);
  const sid = store.seriesOfVolume(v)?.id;
  return sid ? href("/serie", sid, "tome", vid) : null;
};

/** « 1-3, 5 » → [1, 2, 3, 5] (bornes incluses, au plus 500 numéros) ; null si illisible. */
function parseNumbers(text) {
  const out = new Set();
  for (const part of String(text || "").split(/[,;\s]+/).filter(Boolean)) {
    const m = part.match(/^(\d+)(?:-(\d+))?$/);
    if (!m) return null;
    const [a, b] = [Number(m[1]), Number(m[2] ?? m[1])];
    for (let n = Math.min(a, b); n <= Math.max(a, b) && out.size < 500; n += 1) out.add(n);
  }
  return [...out];
}

/**
 * Choix de tomes possédés (série → édition → numéros) dans une modale.
 * onSubmit(volumes, champs) écrit et renvoie le message de succès ; une erreur laisse la modale ouverte.
 */
function pickOwnedVolumes({ title, intro, numbersLabel, numbersHelp, single = false, fields = [], confirmLabel, onSubmit }) {
  const owned = store.seriesList().filter((s) => s.owned > 0).sort((a, b) => a.title.localeCompare(b.title, "fr"));
  if (!owned.length) { toast("Aucun tome possédé : ajoutez d'abord des tomes à votre collection.", { tone: "error" }); return; }
  const seriesSel = select({ name: "serie" }, owned.map((s) => [s.id, s.title]));
  const editionSel = select({ name: "edition" }, []);
  const numbers = input({ name: "tomes", inputmode: single ? "numeric" : "text", autocomplete: "off", placeholder: single ? "3" : "1-3, 5" });
  const error = h("p", { class: "field-error", role: "alert", hidden: true });
  const editionField = Field({ label: "Édition", control: editionSel });
  const fillEditions = () => {
    const eds = (store.series(seriesSel.value)?.editions || []).filter((e) => (e.owned || 0) > 0);
    editionSel.replaceChildren(...eds.map((e) => h("option", { value: e.id, text: `${e.edition || "Édition"} (${num(e.owned)} possédés)` })));
    editionField.hidden = eds.length < 2;
  };
  seriesSel.addEventListener("change", fillEditions);
  Modal({
    title,
    content: h("div", { class: "stack" }, intro ? h("p", { class: "muted small", text: intro }) : null,
      h("div", { class: "form-grid" }, Field({ label: "Série", control: seriesSel }), editionField,
        Field({ label: numbersLabel, control: numbers, help: numbersHelp }), ...fields.map((f) => f.field)), error),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: confirmLabel, variant: "primary", onClick: (e, modal) => {
      const wanted = parseNumbers(numbers.value);
      const vols = store.volumesOf(editionSel.value).filter((v) => store.volumeState(v).owned);
      const picked = wanted ? vols.filter((v) => wanted.includes(Number(v.number))) : [];
      const fail = (text) => { error.replaceChildren(icon("alert", "ico-s"), text); error.hidden = false; };
      if (!wanted?.length) return fail("Numéros illisibles : saisissez par exemple « 3 » ou « 1-3, 5 ».");
      if (single && wanted.length !== 1) return fail("Un seul numéro de tome.");
      if (!picked.length) return fail("Aucun de ces tomes n'est possédé dans cette édition.");
      const values = Object.fromEntries(fields.map((f) => [f.name, String(f.control.value || "").trim()]));
      const missing = fields.find((f) => f.required && !values[f.name]);
      if (missing) return fail(`Champ requis : ${missing.label}.`);
      error.hidden = true;
      return guard(e.currentTarget, async () => {
        const message = await onSubmit(picked, values);
        modal.close(true);
        toast(message, { tone: "success" });
      });
    } }],
  });
  fillEditions();
  numbers.focus();
}
const textField = (name, label, attrs = {}, required = false) => {
  const control = input({ name, ...attrs });
  return { name, label, control, required, field: Field({ label, control }) };
};

// ------------------------------------------------------------------ Lecture
export function renderReading(host) {
  const load = () => get("/api/reading");
  const reload = () => loading(host, load, draw);

  function item(e, { queue = false, index = 0, total = 0 } = {}) {
    const next = e.next;
    const readNext = next ? Button({ label: `Lu : t.${next.number}`, icon: "check", variant: "primary", size: "small", onClick: (ev) => guard(ev.currentTarget, async () => {
      await store.mutate({ apply: () => store.patchVolume(next.id, { read: true }), run: () => send(`/api/volumes/${encodeURIComponent(next.id)}/read`, "POST", { read: true }) });
      reload();
    }, { success: `Tome ${next.number} marqué lu.` }) }) : null;
    const queueBtn = queue
      ? Button({ label: "Retirer de la pile", icon: "x", variant: "ghost", size: "small", iconOnly: true, onClick: (ev) => guard(ev.currentTarget, async () => { await send(`/api/reading/queue/${encodeURIComponent(e.edition_id)}`, "DELETE"); reload(); }) })
      : Button({ label: e.in_queue ? "Dans la pile" : "À lire ensuite", icon: e.in_queue ? "check" : "plus", variant: "ghost", size: "small", attrs: { disabled: e.in_queue }, onClick: (ev) => guard(ev.currentTarget, async () => { await send(`/api/reading/queue/${encodeURIComponent(e.edition_id)}`, "POST", {}); reload(); }, { success: "Ajouté à la pile à lire." }) });
    const move = queue ? [
      Button({ label: "Monter", icon: "chevron-down", variant: "ghost", size: "small", iconOnly: true, attrs: { disabled: index === 0, class: "btn btn--ghost btn--small btn--icon lib-up" }, onClick: (ev) => reorder(ev.currentTarget, index, -1) }),
      Button({ label: "Descendre", icon: "chevron-down", variant: "ghost", size: "small", iconOnly: true, attrs: { disabled: index === total - 1 }, onClick: (ev) => reorder(ev.currentTarget, index, 1) }),
    ] : [];
    return h("li", { class: "lib-read-item" },
      h("a", { class: "lib-thumb", href: seriesHref(e.series_id), "aria-label": e.series }, Cover({ src: e.cover, title: e.series })),
      h("div", { class: "lib-row-main" },
        h("a", { class: "lib-row-title", href: seriesHref(e.series_id), text: e.edition && e.edition !== "Édition simple" ? `${e.series} · ${e.edition}` : e.series }),
        Meter({ value: e.read, max: e.owned, tone: "read", label: `${e.read} lus sur ${e.owned} possédés` }),
        h("span", { class: "muted xs", text: `${num(e.read)}/${num(e.owned)} lus${e.unread ? ` · ${plural(e.unread, "tome")} à lire` : ""}${e.last_read ? ` · dernière lecture ${relative(e.last_read)}` : ""}` })),
      h("div", { class: "lib-read-actions" }, readNext, move, queueBtn));
  }
  let queueIds = [];
  async function reorder(button, index, delta) {
    const ids = [...queueIds];
    const [moved] = ids.splice(index, 1);
    ids.splice(index + delta, 0, moved);
    await guard(button, async () => { await send("/api/reading/queue", "PUT", { edition_ids: ids }); reload(); });
  }

  function section(title, list, opts = {}) {
    if (!list.length) return null;
    const limit = opts.limit || 30;
    const ul = h("ul", { class: "lib-read-list" });
    const more = h("button", { class: "btn btn--ghost", type: "button", text: `Afficher les ${num(list.length - limit)} autres` });
    const fill = (n) => ul.replaceChildren(...list.slice(0, n).map((e, i) => item(e, { ...opts, index: i, total: list.length })));
    fill(limit);
    more.hidden = list.length <= limit;
    more.addEventListener("click", () => { fill(list.length); more.hidden = true; });
    return h("section", { class: "stack-s" }, SectionHead({ title: `${title} (${num(list.length)})` }), ul, more);
  }

  function draw(r) {
    const s = r.stats || {};
    queueIds = (r.queue || []).map((e) => e.edition_id);
    if (!(r.in_progress?.length || r.queue?.length || r.not_started?.length || r.finished?.length)) {
      host.replaceChildren(EmptyState({ icon: "book-open", title: "Rien à lire pour l'instant", text: "Les tomes possédés non lus apparaîtront ici, avec le suivant à lire pour chaque série.", action: { label: "Voir ma collection", href: "#/collection" } }));
      return;
    }
    host.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "lib-stats" },
        stat(num(s.pile ?? 0), "tomes à lire"), stat(`${s.percent_read ?? 0} %`, "de la collection lue"),
        stat(num(s.this_month ?? 0), "lus ce mois-ci"), s.months_to_clear ? stat(`${String(s.months_to_clear).replace(".", ",")} mois`, "pour finir la pile") : null),
      section("Pile à lire", r.queue || [], { queue: true }),
      section("En cours", r.in_progress || []),
      section("Pas commencées", r.not_started || [], { limit: 12 }),
      r.finished?.length ? h("details", { class: "disclosure" }, h("summary", { text: `Terminées (${num(r.finished.length)})` }),
        h("ul", { class: "lib-read-list" }, r.finished.slice(0, 200).map((e) => item(e)))) : null));
  }
  reload();
}
const stat = (value, label) => h("div", { class: "stat card" }, h("span", { class: "stat-value", text: value }), h("span", { class: "stat-label", text: label }));

// ------------------------------------------------------------------ Prêts
export function renderLoans(host) {
  const reload = () => loading(host, () => get("/api/loans"), draw);
  const lend = () => pickOwnedVolumes({
    title: "Prêter des tomes", numbersLabel: "Tomes prêtés", numbersHelp: "Un numéro, une plage ou une liste : 3 · 1-5 · 1-3, 7.",
    fields: [textField("borrower", "Prêtés à", { maxlength: "100", autocomplete: "off" }, true)], confirmLabel: "Prêter",
    onSubmit: async (vols, { borrower }) => {
      const r = await send("/api/loans", "POST", { borrower, volume_ids: vols.map((v) => v.id) });
      for (const v of vols) if (!v.loaned_to) store.patchVolume(v.id, { loaned_to: borrower });
      store.revalidate({ delay: 0 });
      reload();
      return `${plural(r.added, "tome prêté", "tomes prêtés")} à ${borrower}${r.already_lent ? ` (${plural(r.already_lent, "tome déjà prêté", "tomes déjà prêtés")})` : ""}.`;
    },
  });
  function draw(rows) {
    const active = rows.filter((r) => !r.returned_at);
    const done = rows.filter((r) => r.returned_at);
    if (!rows.length) {
      host.replaceChildren(EmptyState({ icon: "arrow-out", title: "Aucun prêt en cours", text: "Notez ici les tomes que vous prêtez : à qui et depuis quand, puis « Rendu » à leur retour.", action: { label: "Prêter des tomes", icon: "arrow-out", onClick: lend } }));
      return;
    }
    const byBorrower = new Map();
    for (const r of active) { if (!byBorrower.has(r.borrower)) byBorrower.set(r.borrower, []); byBorrower.get(r.borrower).push(r); }
    const row = (r) => {
      const link = tomeHref(r.volume_id);
      return h("li", { class: "list-row" },
        h("div", { class: "list-row-main" }, link ? h("a", { href: link, text: r.label }) : h("span", { text: r.label }),
          h("small", { text: r.returned_at ? `Prêté le ${date(r.lent_at)} · rendu le ${date(r.returned_at)}` : `Prêté ${relative(r.lent_at)} (${date(r.lent_at)})` })),
        r.returned_at ? Tag("Rendu", { tone: "read", icon: "check" })
          : Button({ label: "Rendu", icon: "check", size: "small", onClick: (e) => guard(e.currentTarget, async () => {
            await store.mutate({ apply: () => store.patchVolume(r.volume_id, { loaned_to: null }), run: () => send(`/api/loans/${r.id}/return`, "POST", {}) });
            reload();
          }, { success: `${r.label} : rendu.` }) }));
    };
    host.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "row-between lib-wrap" },
        h("p", { class: "muted", text: active.length ? `${plural(active.length, "tome prêté", "tomes prêtés")} à ${plural(byBorrower.size, "personne")}.` : "Aucun prêt en cours." }),
        Button({ label: "Prêter des tomes", icon: "arrow-out", onClick: lend })),
      ...[...byBorrower].map(([who, list]) => h("section", { class: "card stack-s" }, h("h2", { class: "lib-h3" }, icon("user"), ` ${who} (${list.length})`), h("ul", { class: "list" }, list.map(row)))),
      done.length ? h("details", { class: "disclosure" }, h("summary", { text: `Historique (${num(done.length)})` }), h("ul", { class: "list" }, done.map(row))) : null));
  }
  reload();
}

// ------------------------------------------------------------------ Doublons / à vendre
const COPY_STATUS = { possede: ["En double", "owned", "copy"], a_vendre: ["À vendre", "loan", "euro"], vendu: ["Vendu", "unreleased", "check"] };
const COPIES_VIEW = "collection-doublons";
export function renderDuplicates(host) {
  async function load() {
    // Les exemplaires supplémentaires avec un prix payé ou une revente laissent une ligne « copie »
    // dans le registre ; on lit ensuite le détail des exemplaires de ces tomes. Ceux ajoutés ici sans
    // prix sont retenus dans l'état de la vue (aucune route ne liste tous les exemplaires).
    const ledger = await get("/api/ledger");
    const added = getView(COPIES_VIEW, { volumes: [] }).volumes;
    const ids = [...new Set([...(ledger.lines || []).filter((l) => l.source === "copie" && l.volume_id).map((l) => l.volume_id), ...added])]
      .filter((id) => store.volume(id));
    const details = [];
    await runPool(ids.map((id) => async () => { details.push(await get(`/api/volumes/${encodeURIComponent(id)}/copies`)); }), 6);
    // Éditions multiples d'une même série (collector + simple) : doublons d'œuvre possibles.
    const multi = store.seriesList().filter((s) => s.editions.filter((e) => (e.owned || 0) > 0).length > 1);
    return { details: details.filter((d) => d.extra?.length), multi };
  }
  const reload = () => loading(host, load, draw);
  const addCopy = () => {
    const condition = select({ name: "condition" }, [["", "Non précisé"], ["neuf", "Neuf"], ["très bon", "Très bon"], ["bon", "Bon"], ["moyen", "Moyen"], ["abîmé", "Abîmé"]]);
    pickOwnedVolumes({
      title: "Ajouter un exemplaire", intro: "Pour un tome déjà possédé : le doublon est compté à part, la possession ne change pas.",
      numbersLabel: "Tome", single: true, confirmLabel: "Ajouter l'exemplaire",
      fields: [{ name: "condition", label: "État", control: condition, field: Field({ label: "État", control: condition }) },
        textField("paid_price", "Prix payé (€, facultatif)", { type: "number", min: "0", step: "0.01", inputmode: "decimal" }),
        textField("location", "Emplacement (facultatif)", { maxlength: "120" })],
      onSubmit: async ([v], f) => {
        await send("/api/copies", "POST", { volume_id: v.id, condition: f.condition || null, location: f.location || null,
          paid_price: f.paid_price === "" ? null : Number(f.paid_price.replace(",", ".")), status: "possede" });
        const known = getView(COPIES_VIEW, { volumes: [] }).volumes;
        setView(COPIES_VIEW, { volumes: [...new Set([...known, v.id])].slice(-200) });
        store.revalidate({ delay: 0 });
        reload();
        return `Exemplaire supplémentaire ajouté : ${v.series} t.${v.number}.`;
      },
    });
  };
  function draw({ details, multi }) {
    const copies = details.flatMap((d) => d.extra.map((c) => ({ ...c, volume: store.volume(d.volume_id) })));
    if (!copies.length && !multi.length) {
      host.replaceChildren(h("div", { class: "stack" }, EmptyState({ icon: "copy", title: "Aucun doublon", text: "Ajoutez ici un exemplaire supplémentaire d'un tome déjà possédé, pour le garder ou le mettre en vente.", action: { label: "Ajouter un exemplaire", icon: "plus", onClick: addCopy } })));
      return;
    }
    const sale = copies.filter((c) => c.status === "a_vendre");
    const row = (c) => {
      const v = c.volume;
      const [label, tone, ico] = COPY_STATUS[c.status] || COPY_STATUS.possede;
      const link = v ? tomeHref(v.id) : null;
      const title = v ? `${v.series} t.${v.number}` : c.volume_id;
      const actions = [];
      if (c.status === "possede") actions.push(Button({ label: "Mettre en vente", icon: "euro", size: "small", onClick: (e) => guard(e.currentTarget, async () => { await send(`/api/copies/${c.id}`, "PATCH", { status: "a_vendre" }); reload(); }) }));
      if (c.status === "a_vendre") actions.push(Button({ label: "Vendu…", icon: "check", size: "small", onClick: () => sold(c, title) }));
      return h("li", { class: "list-row" },
        h("div", { class: "list-row-main" }, link ? h("a", { href: link, text: title }) : h("span", { text: title }),
          h("small", { text: [c.condition, c.location, c.paid_price != null ? `payé ${eur(c.paid_price)}` : null, c.sold_price != null ? `vendu ${eur(c.sold_price)}` : null].filter(Boolean).join(" · ") || "Exemplaire supplémentaire" })),
        Tag(label, { tone, icon: ico }), ...actions);
    };
    host.replaceChildren(h("div", { class: "stack" },
      h("div", { class: "btn-row" }, Button({ label: "Ajouter un exemplaire", icon: "plus", onClick: addCopy })),
      copies.length ? h("section", { class: "stack-s" }, SectionHead({ title: `Exemplaires en double (${num(copies.length)})` }),
        h("p", { class: "muted small", text: sale.length ? `${plural(sale.length, "exemplaire")} à vendre.` : "Mettez un exemplaire en vente pour le retrouver ici." }),
        h("ul", { class: "list card" }, copies.map(row))) : null,
      multi.length ? h("section", { class: "stack-s" }, SectionHead({ title: `Séries possédées en plusieurs éditions (${num(multi.length)})` }),
        h("ul", { class: "list card" }, multi.map((s) => h("li", { class: "list-row" },
          h("div", { class: "list-row-main" }, h("a", { href: seriesHref(s.id), text: s.title }),
            h("small", { text: s.editions.filter((e) => e.owned > 0).map((e) => `${e.edition} (${e.owned})`).join(" · ") })))))) : null,
      h("p", { class: "muted xs", text: "Sont listés les exemplaires supplémentaires saisis avec un prix payé ou une revente, et ceux ajoutés depuis cet appareil." })));
  }
  function sold(c, title) {
    const price = input({ type: "number", min: "0", step: "0.01", inputmode: "decimal", id: "lib-sold-price", placeholder: "0,00" });
    const day = input({ type: "date", id: "lib-sold-date", value: new Date().toISOString().slice(0, 10) });
    Modal({
      title: `Vendu : ${title}`,
      content: h("div", { class: "form-grid" }, h("div", { class: "field" }, h("label", { class: "field-label", for: "lib-sold-price", text: "Prix de vente (€)" }), price),
        h("div", { class: "field" }, h("label", { class: "field-label", for: "lib-sold-date", text: "Date" }), day)),
      actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Enregistrer la vente", variant: "primary", onClick: (e, modal) => guard(e.currentTarget, async () => {
        await send(`/api/copies/${c.id}`, "PATCH", { status: "vendu", sold_price: price.value === "" ? null : Number(price.value), sold_at: day.value || null });
        modal.close(true);
        reload();
      }, { success: "Vente enregistrée (registre des dépenses mis à jour)." }) }],
    });
  }
  reload();
}

// ------------------------------------------------------------------ Idées
export function renderIdeas(host) {
  async function load() {
    const [reco, enrichState, connectors] = await Promise.all([get("/api/recommendations"), get("/api/enrich").catch(() => null), activeConnectors({ force: true })]);
    return { reco, enrichState, anilist: connectors.anilist, suggestions: store.data()?.suggestions || [] };
  }
  const reload = () => loading(host, load, draw);
  function draw({ reco, enrichState, anilist, suggestions }) {
    const items = reco.items || [];
    const taste = reco.taste || {};
    const parts = [];
    if (taste.genres?.length) {
      parts.push(h("section", { class: "stack-s" }, SectionHead({ title: "Vos goûts" }),
        h("div", { class: "chip-row lib-wrap" }, taste.genres.slice(0, 8).map((g) => Tag(`${g.label} · ${num(g.count)}`, { tone: "brand" })))));
    }
    if (items.length) {
      parts.push(h("section", { class: "stack-s" }, SectionHead({ title: `Recommandées par les lecteurs de vos séries (${num(items.length)})` }),
        h("ul", { class: "lib-ideas" }, items.slice(0, 60).map((it) => h("li", {},
          h("button", { class: "lib-idea", type: "button", on: { click: () => openDiscover(it) }, "aria-label": `${it.title} — voir la fiche` },
            h("span", { class: "lib-thumb lib-thumb--l" }, Cover({ src: it.cover, title: it.title })),
            h("span", { class: "lib-row-main" }, h("span", { class: "lib-row-title", text: it.title }),
              h("span", { class: "muted xs", text: `Car vous lisez ${it.because.slice(0, 2).join(", ")}${it.because.length > 2 ? ` et ${plural(it.because.length - 2, "autre")}` : ""}` }),
              it.series_id ? Tag("Dans le catalogue", { tone: "read", icon: "check" }) : null)))))));
    }
    if (suggestions.length) {
      parts.push(h("section", { class: "stack-s" }, SectionHead({ title: `Suggestions du catalogue (${num(suggestions.length)})` }),
        h("ul", { class: "list card" }, suggestions.slice(0, 60).map((x) => h("li", { class: "list-row" },
          h("div", { class: "list-row-main" }, h("span", { text: x.series }), h("small", { text: [x.publisher, (x.reasons || []).join(", ")].filter(Boolean).join(" · ") })),
          Button({ label: "Plus tard", variant: "ghost", size: "small", onClick: (e) => guard(e.currentTarget, async () => { await send(`/api/suggestions/${encodeURIComponent(x.ref_id || x.id)}/dismiss`, "POST", {}); store.revalidate({ delay: 0 }); e.currentTarget.closest("li").remove(); }) }))))));
    }
    if (!parts.length || (!items.length && !suggestions.length)) {
      const running = enrichState?.running;
      // AniList coupé : l'analyse ne ferait aucune requête, elle n'est donc ni proposée ni annoncée.
      parts.push(!anilist && !running ? EmptyState({
        icon: "star", title: "Pas encore d'idées",
        text: "Les idées viennent des lecteurs de vos séries (source AniList), désactivée sur cette installation. Activez AniList dans Paramètres › Connecteurs pour lancer l'analyse. Rien n'est envoyé sans votre accord.",
        action: { label: "Activer AniList", icon: "plug", href: "#/parametres/connecteurs" },
      }) : EmptyState({
        icon: "star", title: running ? "Analyse en cours…" : "Pas encore d'idées",
        text: running ? "Les recommandations apparaîtront dès que l'analyse de vos séries sera terminée."
          : "Les idées viennent des lecteurs de vos séries (source AniList). Lancez l'analyse : les titres de vos séries sont envoyés à AniList.",
        action: running ? { label: "Actualiser", icon: "refresh", onClick: reload } : { label: "Lancer l'analyse", icon: "refresh", onClick: (e) => guard(e.currentTarget, async () => { await send("/api/enrich", "POST", {}); toast("Analyse lancée : revenez dans quelques minutes.", { tone: "success" }); setTimeout(reload, 1500); }) },
      }));
      parts.push(h("p", { class: "muted small lib-center" }, h("a", { href: "#/parametres/connecteurs", text: "Gérer les sources (Paramètres › Connecteurs)" })));
    }
    host.replaceChildren(h("div", { class: "stack" }, parts));
  }
  reload();
}

/** Fiche découverte : page #/decouverte/<anilist_id> (descriptif + « Suivre » / « Ajouter à mes achats »). */
export function openDiscover(item) {
  navigate(href("/decouverte", item.anilist_id, { q: item.title || "" }));
}

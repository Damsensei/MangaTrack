/* Mode magasin / convention : scanner ou saisir des ISBN en rafale, voir aussitôt
   « déjà possédé / déjà commandé / il vous manque », le total du panier et l'impact sur le
   budget du mois (calcul serveur : POST /api/plan { cart }). Aucune commande réelle.
   Panier conservé sur cet appareil (localStorage), vidé à la déconnexion. */
"use strict";

const CART_KEY = "manga-cart";
const Store = { cart: [], unknown: [], stream: null, scanning: false, lastCode: "", lastAt: 0 };

function cartLoad() {
  try { Store.cart = JSON.parse(localStorage.getItem(CART_KEY) || "[]"); } catch { Store.cart = []; }
}
function cartSave() {
  try { localStorage.setItem(CART_KEY, JSON.stringify(Store.cart)); } catch { /* stockage indisponible */ }
}
// Déconnexion : le panier ne doit pas survivre (même règle que les données hors ligne).
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-logout]")) { try { localStorage.removeItem(CART_KEY); } catch { /* indisponible */ } }
}, true);

BUY_TABS.push(["magasin", "Mode magasin"]);
const _buyCountStore = buyCount;
buyCount = (key) => (key === "magasin" ? Store.cart.length : _buyCountStore(key)); // eslint-disable-line no-global-assign

VIEWS.magasin = (root) => {
  cartLoad();
  const camera = "BarcodeDetector" in window && navigator.mediaDevices?.getUserMedia;
  root.innerHTML = `
    <p class="muted">En boutique ou en convention : scannez (ou tapez) les ISBN des tomes repérés. Vous voyez tout de suite ce que vous avez déjà et ce que coûte le panier.</p>
    <form class="toolbar" data-store-form>
      <input name="isbn" inputmode="numeric" enterkeyhint="go" autocomplete="off" placeholder="ISBN (code-barres)" aria-label="ISBN" required maxlength="20">
      <button class="btn primary" type="submit">Ajouter</button>
      ${camera ? '<button class="btn" type="button" data-store-camera>📷 Caméra</button>' : ""}
    </form>
    <video class="scan-video" data-store-video playsinline muted hidden></video>
    <div id="store-cart"><p class="muted">Chargement…</p></div>`;
  const form = $("[data-store-form]", root);
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const isbn = new FormData(form).get("isbn");
    guarded(e.submitter, async () => { await storeAdd(isbn); form.reset(); form.isbn.focus(); });
  });
  $("[data-store-camera]", root)?.addEventListener("click", () => storeCamera($("[data-store-video]", root)));
  renderCart($("#store-cart", root));
  // Sur mobile, l'onglet actif peut être hors champ dans la barre défilante.
  document.querySelector(".subnav a.active")?.scrollIntoView({ inline: "center", block: "nearest" });
};

async function storeAdd(raw) {
  const isbn = String(raw || "").replace(/[^0-9Xx]/g, "");
  if (isbn.length !== 10 && isbn.length !== 13) { toast("ISBN à 10 ou 13 chiffres."); return; }
  const r = await getJSON(`/api/isbn/${isbn}`);
  if (!r.found) {
    if (!Store.unknown.includes(isbn)) Store.unknown.push(isbn);
    toast(`ISBN ${isbn} inconnu de votre catalogue.`);
  } else if (Store.cart.includes(r.volume.id)) {
    toast("Déjà dans le panier.");
  } else {
    Store.cart.push(r.volume.id);
    cartSave();
    const v = r.volume;
    toast(v.state === "possede" ? `⚠ Vous avez déjà ${v.series} t.${v.number}` : `${v.series} t.${v.number} ajouté`);
  }
  const el = $("#store-cart");
  if (el) renderCart(el);
}

async function storeCamera(video) {
  if (Store.scanning) { storeStop(video); return; }
  try {
    Store.stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
  } catch { toast("Caméra indisponible (autorisation refusée ou adresse non sécurisée)."); return; }
  video.srcObject = Store.stream;
  video.hidden = false;
  await video.play();
  Store.scanning = true;
  const detector = new BarcodeDetector({ formats: ["ean_13"] });
  const loop = async () => {
    if (!Store.scanning) return;
    try {
      const [code] = await detector.detect(video);
      const now = Date.now();
      // Rafale : le même code n'est pris qu'une fois toutes les 3 s.
      if (code && (code.rawValue !== Store.lastCode || now - Store.lastAt > 3000)) {
        Store.lastCode = code.rawValue; Store.lastAt = now;
        await storeAdd(code.rawValue);
      }
    } catch { /* image illisible : on continue */ }
    setTimeout(loop, 250);
  };
  loop();
}
function storeStop(video) {
  Store.scanning = false;
  Store.stream?.getTracks().forEach((t) => t.stop());
  Store.stream = null;
  if (video) video.hidden = true;
}
window.addEventListener("hashchange", () => { if (Store.scanning) storeStop($("[data-store-video]")); });

async function renderCart(el) {
  if (!Store.cart.length && !Store.unknown.length) {
    el.innerHTML = '<p class="empty">Panier vide : scannez un premier tome.</p>';
    return;
  }
  // Scan en rafale : plusieurs rendus peuvent être en vol ; seul le plus récent s'affiche.
  const token = (Store.renderToken = (Store.renderToken || 0) + 1);
  const p = await send("/api/plan", "POST", { cart: Store.cart });
  if (token !== Store.renderToken) return;
  const cart = p.cart || { lines: [], total: 0, remaining_after: p.available, over_budget: false };
  const label = { ok: ["accent", "Il vous manque"], deja_possede: ["warn", "Déjà possédé"], deja_commande: ["warn", "Déjà commandé"], inconnu: ["", "Inconnu"] };
  const buyable = cart.lines.filter((l) => l.status === "ok");
  el.innerHTML = `
    <div class="tiles">
      <div class="tile ${cart.over_budget ? "over" : "hero"}"><div class="label">Panier</div><div class="value">${eur(cart.total)}</div>
        <div class="sub">${buyable.length} tome(s) à acheter${p.shipping ? ` · port ${eur(p.shipping)} inclus` : ""}</div></div>
      <div class="tile"><div class="label">Budget restant après</div><div class="value">${eur(cart.remaining_after)}</div>
        <div class="sub">${cart.over_budget ? (p.strict ? "dépasse votre budget strict" : "dépasse le budget du mois") : `sur ${eur(p.available)} disponibles`}</div></div>
    </div>
    <div class="shop-list">${cart.lines.map((l) => {
      const v = S.data.volumesById[l.id];
      const [cls, text] = label[l.status] || ["", l.status];
      return `<div class="shop-row store-line"><span>${cover(v?.image)}<span><strong>${esc(l.label || l.id)}</strong><br>
          <span class="badge ${cls}">${text}</span>${l.price != null ? ` <span class="muted">${eur(l.price)}${v && !v.price_source.startsWith("prix moyen") ? "" : " (estimé)"}</span>` : ""}</span></span>
        <button class="btn small ghost" type="button" data-cart-del="${esc(l.id)}" aria-label="Retirer du panier">✕</button></div>`;
    }).join("")}</div>
    ${Store.unknown.length ? `<p class="muted">Inconnus : ${Store.unknown.map(esc).join(", ")} — ajoutez la série (＋ Ajouter) puis rescannez.</p>` : ""}
    <div class="toolbar mt">
      ${buyable.length ? '<button class="btn primary" type="button" data-cart-bought>J\'ai acheté ces tomes</button><button class="btn" type="button" data-cart-list>Mettre à la liste d\'achats</button>' : ""}
      <button class="btn ghost" type="button" data-cart-clear>Vider le panier</button>
    </div>`;
  el.querySelectorAll("[data-cart-del]").forEach((b) => b.addEventListener("click", () => {
    Store.cart = Store.cart.filter((id) => id !== b.dataset.cartDel); cartSave(); renderCart(el);
  }));
  $("[data-cart-clear]", el).addEventListener("click", () => { Store.cart = []; Store.unknown = []; cartSave(); renderCart(el); });
  const toTodos = async (bought) => {
    const items = buyable.map((l) => ({ kind: "volume", ref_id: l.id, label: l.label, price: l.price, priority: 1, note: "Mode magasin" }));
    await send("/api/todos/bulk", "POST", { items });
    await reloadTodos();
    if (bought) {
      for (const l of buyable) {
        const todo = S.todos.find((t) => t.kind === "volume" && t.ref_id === l.id);
        if (todo && todo.status !== "achete") await send(`/api/todos/${todo.id}/receive`, "POST", { price: l.price });
      }
    }
    Store.cart = Store.cart.filter((id) => !buyable.some((l) => l.id === id)); cartSave();
    await reload(); await reloadTodos(); render();
  };
  $("[data-cart-bought]", el)?.addEventListener("click", (e) => guarded(e.target, async () => {
    await toTodos(true); toast("Achats enregistrés : tomes ajoutés à la collection et au budget du mois.");
  }));
  $("[data-cart-list]", el)?.addEventListener("click", (e) => guarded(e.target, async () => {
    await toTodos(false); toast("Ajoutés à la liste d'achats.");
  }));
}

// Exécuté dans l'onglet actif, seulement après un clic de l'utilisateur (permission activeTab).
// Lit les données produit publiques déjà affichées : JSON-LD schema.org, microdonnées, OpenGraph,
// puis quelques sélecteurs de prix visibles. Aucune requête réseau, aucune navigation.
(() => {
  const out = { url: location.href, title: document.title.slice(0, 200), price: null, currency: null, isbn: null, source: null };
  const asList = (x) => (Array.isArray(x) ? x : x ? [x] : []);
  const walk = (node, found) => {
    for (const n of asList(node)) {
      if (!n || typeof n !== "object") continue;
      if (n["@graph"]) walk(n["@graph"], found);
      const types = asList(n["@type"]).map(String);
      if (types.some((t) => /Product|Book/i.test(t))) found.push(n);
    }
  };
  const products = [];
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try { walk(JSON.parse(s.textContent), products); } catch { /* JSON invalide : ignoré */ }
  }
  for (const p of products) {
    const offer = asList(p.offers).flatMap((o) => (o && o["@type"] === "AggregateOffer" ? [{ price: o.lowPrice, priceCurrency: o.priceCurrency }] : [o]))[0];
    if (offer && offer.price != null) {
      out.price = String(offer.price); out.currency = offer.priceCurrency || null; out.source = "json-ld";
      out.isbn = p.isbn || p.gtin13 || p.gtin || null; out.title = String(p.name || out.title).slice(0, 200);
      break;
    }
  }
  const meta = (sel) => document.querySelector(sel)?.getAttribute("content");
  if (!out.price) {
    const micro = document.querySelector('[itemprop="price"]');
    const og = meta('meta[property="product:price:amount"], meta[property="og:price:amount"]');
    const value = micro?.getAttribute("content") || micro?.textContent || og;
    if (value) { out.price = value.trim(); out.currency = meta('meta[property="product:price:currency"]') || null; out.source = micro ? "microdonnees" : "opengraph"; }
  }
  if (!out.price) {
    const visible = document.querySelector("#corePrice_feature_div .a-offscreen, .f-faPriceBox__price, .userPrice, .product-price, .price");
    if (visible) { out.price = visible.textContent.trim(); out.source = "prix-affiche"; }
  }
  if (out.price) out.price = out.price.replace(/[^\d,.]/g, "").replace(",", ".");
  if (!out.isbn) out.isbn = (document.body.innerText.match(/97[89][\d-]{10,14}/) || [null])[0];
  return out;
})();

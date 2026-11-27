/* Graphiques mono-série (une seule teinte) : barres horizontales, colonnes, courbe cumulée. */
const Charts = (() => {
  const tip = () => document.getElementById("tooltip");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function showTip(event, html) {
    const t = tip();
    t.innerHTML = html;
    t.hidden = false;
    const x = Math.min(event.clientX + 12, window.innerWidth - t.offsetWidth - 8);
    const y = Math.max(8, event.clientY - t.offsetHeight - 12);
    t.style.left = x + "px";
    t.style.top = y + "px";
  }
  const hideTip = () => { tip().hidden = true; };

  function bindTips(root) {
    root.querySelectorAll("[data-tip]").forEach((el) => {
      el.addEventListener("pointermove", (e) => showTip(e, el.dataset.tip));
      el.addEventListener("pointerleave", hideTip);
    });
  }

  function hbars(el, items, { fmt = (v) => v, extra = null, limit = 12 } = {}) {
    const rows = items.slice(0, limit);
    if (!rows.length) { el.innerHTML = '<p class="empty">Aucune donnée.</p>'; return; }
    const max = Math.max(...rows.map((r) => r.count)) || 1;
    el.innerHTML = `<div class="hbars">${rows.map((r) => {
      const detail = `<strong>${esc(r.label)}</strong><br>${esc(fmt(r.count))}${extra ? "<br>" + esc(extra(r)) : ""}`;
      return `<div class="hbar" data-tip="${esc(detail)}"><span class="name">${esc(r.label)}</span>
        <span class="track"><span class="fill" data-w="${(100 * r.count) / max}"></span></span>
        <span class="val">${esc(fmt(r.count))}</span></div>`;
    }).join("")}</div>`;
    applyWidths(el);
    bindTips(el);
  }

  // La CSP interdit les attributs style= : les largeurs passent par le CSSOM.
  function applyWidths(root) {
    root.querySelectorAll("[data-w]").forEach((n) => { n.style.width = Math.max(0, Math.min(100, +n.dataset.w)) + "%"; });
  }

  function columns(el, items, { fmt = (v) => v, labelFmt = (l) => l } = {}) {
    if (!items.length) { el.innerHTML = '<p class="empty">Aucune donnée.</p>'; return; }
    const W = 600, H = 180, pad = { l: 8, r: 8, t: 12, b: 24 };
    const max = Math.max(...items.map((i) => i.count)) || 1;
    const step = (W - pad.l - pad.r) / items.length;
    const bw = Math.max(4, step - 4);
    const bars = items.map((item, i) => {
      const h = ((H - pad.t - pad.b) * item.count) / max;
      const x = pad.l + i * step + (step - bw) / 2, y = H - pad.b - h;
      const r = Math.min(4, bw / 2, h);
      const path = `M${x},${H - pad.b}V${y + r}Q${x},${y} ${x + r},${y}H${x + bw - r}Q${x + bw},${y} ${x + bw},${y + r}V${H - pad.b}Z`;
      const label = i % Math.ceil(items.length / 8) === 0 ? `<text class="tick" x="${x + bw / 2}" y="${H - 8}" text-anchor="middle">${esc(labelFmt(item.label))}</text>` : "";
      // Zone de survol plus large que la barre.
      return `<g><rect x="${pad.l + i * step}" y="${pad.t}" width="${step}" height="${H - pad.t - pad.b}" fill="transparent"
        data-tip="${esc(`<strong>${esc(labelFmt(item.label))}</strong><br>${esc(fmt(item.count))}`)}"></rect>
        <path class="col" d="${path}" pointer-events="none"></path>${label}</g>`;
    }).join("");
    el.innerHTML = `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img"><line class="axis" x1="${pad.l}" x2="${W - pad.r}" y1="${H - pad.b}" y2="${H - pad.b}"></line>${bars}</svg></div>`;
    bindTips(el);
  }

  function line(el, items, { fmt = (v) => v, labelFmt = (l) => l } = {}) {
    if (items.length < 2) { el.innerHTML = '<p class="empty">Pas assez de données.</p>'; return; }
    const W = 600, H = 180, pad = { l: 8, r: 8, t: 12, b: 24 };
    const max = Math.max(...items.map((i) => i.count)) || 1;
    const x = (i) => pad.l + (i * (W - pad.l - pad.r)) / (items.length - 1);
    const y = (v) => H - pad.b - ((H - pad.t - pad.b) * v) / max;
    const pts = items.map((it, i) => `${x(i)},${y(it.count)}`).join(" ");
    const ticks = [0, Math.floor(items.length / 2), items.length - 1].map((i) =>
      `<text class="tick" x="${x(i)}" y="${H - 8}" text-anchor="${i === 0 ? "start" : i === items.length - 1 ? "end" : "middle"}">${esc(labelFmt(items[i].label))}</text>`).join("");
    el.innerHTML = `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img">
      <polygon class="area" points="${x(0)},${H - pad.b} ${pts} ${x(items.length - 1)},${H - pad.b}"></polygon>
      <line class="axis" x1="${pad.l}" x2="${W - pad.r}" y1="${H - pad.b}" y2="${H - pad.b}"></line>
      <polyline class="line" points="${pts}"></polyline>
      <line class="cross" y1="${pad.t}" y2="${H - pad.b}" visibility="hidden"></line>
      <circle class="dot" r="5" visibility="hidden"></circle>${ticks}
      <rect class="hit" x="0" y="0" width="${W}" height="${H}" fill="transparent"></rect></svg></div>`;
    const svg = el.querySelector("svg"), cross = svg.querySelector(".cross"), dot = svg.querySelector(".dot");
    svg.querySelector(".hit").addEventListener("pointermove", (e) => {
      const box = svg.getBoundingClientRect();
      const px = ((e.clientX - box.left) / box.width) * W;
      const i = Math.max(0, Math.min(items.length - 1, Math.round(((px - pad.l) / (W - pad.l - pad.r)) * (items.length - 1))));
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      dot.setAttribute("cx", x(i)); dot.setAttribute("cy", y(items[i].count)); dot.setAttribute("visibility", "visible");
      showTip(e, `<strong>${esc(labelFmt(items[i].label))}</strong><br>${esc(fmt(items[i].count))}`);
    });
    svg.querySelector(".hit").addEventListener("pointerleave", () => {
      cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); hideTip();
    });
  }

  return { hbars, columns, line, esc, applyWidths, bindTips };
})();

import { PageHead, Tabs, h } from "../core/ui.js";
import { renderLibrary } from "./collection-library.js";
import { useCss } from "./collection-shared.js";
import { renderDuplicates, renderIdeas, renderLoans, renderReading } from "./collection-tabs.js";

const tabs = [
  ["series", "Mes séries", renderLibrary],
  ["lecture", "Lecture", renderReading],
  ["prets", "Prêts", renderLoans],
  ["doublons", "Doublons", renderDuplicates],
  ["idees", "Idées", renderIdeas],
];

export function render(root, params, ctx) {
  useCss("collection");
  const [tab, , draw] = tabs.find(([id]) => id === (params.tab || params.query?.vue)) || tabs[0];
  const host = h("div", { class: "stack" });
  root.append(h("div", { class: "page" }, PageHead({ title: "Collection" }),
    Tabs({ label: "Vues de la collection", current: tab,
      items: tabs.map(([id, label]) => ({ id, label, href: id === "series" ? "#/collection" : "#/collection/" + id })) }),
    host));
  return draw(host, params, ctx);
}

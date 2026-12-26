// Lit la page active (après le clic sur l'icône), puis ouvre /capture de MangaTrack : la route
// existante prépare un formulaire que l'utilisateur confirme (app/capture.py, aucune écriture avant).
const api = globalThis.browser || globalThis.chrome;
const $ = (id) => document.getElementById(id);

async function main() {
  const { serveur } = await api.storage.sync.get("serveur");
  if (!serveur) { $("etat").textContent = "Indiquez d'abord l'adresse de votre MangaTrack (lien ci-dessous)."; return; }
  const [tab] = await api.tabs.query({ active: true, currentWindow: true });
  const [{ result }] = await api.scripting.executeScript({ target: { tabId: tab.id }, files: ["lire-page.js"] });
  if (!result || !result.price) { $("etat").textContent = "Aucun prix lisible sur cette page."; return; }
  $("etat").textContent = result.title;
  $("prix").textContent = `${result.price} ${result.currency || "EUR"}`;
  $("isbn").textContent = result.isbn || "non trouvé";
  $("source").textContent = result.source;
  $("detail").hidden = false;
  const params = new URLSearchParams({ url: result.url, title: result.title, price: result.price });
  if (result.isbn) params.set("isbn", result.isbn);
  if (result.currency) params.set("currency", result.currency);
  $("envoyer").hidden = false;
  $("envoyer").addEventListener("click", () => api.tabs.create({ url: `${serveur.replace(/\/+$/, "")}/capture?${params}` }));
}
main().catch((e) => { $("etat").textContent = `Erreur : ${e.message}`; });

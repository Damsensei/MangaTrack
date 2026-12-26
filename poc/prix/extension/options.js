const api = globalThis.browser || globalThis.chrome;
const champ = document.getElementById("serveur");
api.storage.sync.get("serveur").then(({ serveur }) => { if (serveur) champ.value = serveur; });
document.getElementById("enregistrer").addEventListener("click", async () => {
  const value = champ.value.trim();
  if (!/^https:\/\/[^\s]+$/.test(value)) { document.getElementById("etat").textContent = "Adresse https requise."; return; }
  await api.storage.sync.set({ serveur: value });
  document.getElementById("etat").textContent = "Enregistré.";
});

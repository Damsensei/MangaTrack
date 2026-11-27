(async () => {
  const state = await fetch("/api/setup").then((r) => r.json()).catch(() => ({ needed: true }));
  if (!state.needed) { location.href = "/login"; return; }
  const user = document.getElementById("mc-user");
  user.value = state.mangacollec_user || "";
  if (state.user_locked) { user.disabled = true; user.title = "Défini par le déploiement"; }
  else user.required = true;
  if (state.discord_locked) {
    const discord = document.getElementById("discord");
    discord.disabled = true;
    discord.placeholder = "Défini par le déploiement";
  }
})();

document.getElementById("setup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  const error = document.getElementById("setup-error");
  error.textContent = "";
  if (form.get("password") !== form.get("confirm")) { error.textContent = "Les mots de passe diffèrent."; return; }
  const response = await fetch("/api/setup", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" },
    body: JSON.stringify({
      username: form.get("username"), password: form.get("password"),
      mangacollec_user: (form.get("mangacollec_user") || "").trim(),
      discord_webhook: (form.get("discord_webhook") || "").trim(),
    }),
  });
  if (response.ok) { location.href = "/"; return; }
  const body = await response.json().catch(() => ({}));
  error.textContent = typeof body.detail === "string" ? body.detail : body.detail?.[0]?.msg || "Installation refusée.";
});

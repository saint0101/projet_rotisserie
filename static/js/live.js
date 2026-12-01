/* Écrans en direct (cuisine, poste opérateur, livreur) : WebSocket Channels → rafraîchissement HTMX.
   <body data-live="cuisine|operateur|livreur"> ; chaque élément hx-trigger="live from:body" se recharge.
   Le son « Prête » (T-27) se joue côté opérateur ; une nouvelle commande sonne en cuisine.
   Reconnexion automatique ; en secours, les fragments se rechargent aussi seuls (hx-trigger every). */
(() => {
  const screen = document.body.dataset.live;
  if (!screen) return;
  const sound = new Audio(document.body.dataset.sound || "");
  const status = document.getElementById("live-status");
  let delay = 1000;

  const soundOn = () => localStorage.getItem("tr-son") !== "off";
  window.trToggleSound = (button) => {
    localStorage.setItem("tr-son", soundOn() ? "off" : "on");
    button.setAttribute("aria-pressed", String(soundOn()));
    if (soundOn()) sound.play().catch(() => {});
  };
  document.querySelectorAll("[data-sound-toggle]").forEach((b) => b.setAttribute("aria-pressed", String(soundOn())));

  const toast = (text) => {
    const box = document.getElementById("live-toasts");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "alert alert-success shadow fw-bold fs-5 mb-2";
    el.setAttribute("role", "status");
    el.textContent = text;
    box.prepend(el);
    setTimeout(() => el.remove(), 15000);
  };

  const connect = () => {
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/live/${screen}/`);
    ws.onopen = () => { delay = 1000; status?.classList.add("d-none"); htmx.trigger(document.body, "live"); };
    ws.onmessage = (message) => {
      const data = JSON.parse(message.data);
      htmx.trigger(document.body, "live", data);
      const ready = screen === "operateur" && data.ready;
      const arrived = screen === "cuisine" && data.event === "order.validated";
      // Livreur : seulement ses courses (nouvelle course confiée, commande prête à emporter).
      const mine = screen === "livreur" && String(data.courier_id) === document.body.dataset.user;
      const assigned = mine && data.event === "order.assigned";
      const readyForMe = mine && data.ready;
      if ((ready || arrived || assigned || readyForMe) && soundOn()) sound.play().catch(() => {});
      if (ready || readyForMe) toast(`Commande #${data.number} prête`);
      if (assigned) toast(`Nouvelle course : #${data.number}`);
    };
    ws.onclose = () => {
      status?.classList.remove("d-none");
      setTimeout(connect, delay);
      delay = Math.min(delay * 2, 15000);
    };
  };
  connect();
})();

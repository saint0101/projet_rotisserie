/* Écran de saisie (T-16 à T-24). Rôle volontairement limité :
   - tenir le panier et le brouillon dans le navigateur (localStorage) : une coupure ou un
     rechargement ne perd rien (T-24) ;
   - mesurer la durée de saisie (KPI-09) ;
   - demander au SERVEUR l'aperçu des montants (aucun prix n'est calculé ici, T-18) ;
   - envoyer la commande avec sa clé client_uuid et réessayer tant que le réseau manque :
     le serveur ne crée jamais deux fois la même commande.
   Le reste (règles, prix, statuts) est en Python, dans apps/orders. */
(() => {
  const form = document.getElementById("entry-form");
  if (!form) return;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const csrf = $("input[name=csrfmiddlewaretoken]", form).value;
  const initial = JSON.parse($("#initial-state").textContent || "{}");
  const editing = initial.mode === "edit";
  const draftKey = form.dataset.draftKey;
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`.replace(".", ""));

  const blank = () => ({
    client_uuid: uuid(), channel: $("input[name=channel]:checked")?.value || "", fulfillment: "LIVRAISON",
    customer_id: null, phone: "", address_id: null, customer_name: "", platform_reference: "", platform_time: "",
    note: "", payment_method: "", discount: { kind: "AMOUNT", value: "", reason_id: "", note: "" },
    lines: [], opened_at: null,
  });
  let state = blank();

  // ------------------------------------------------------------ brouillon (T-24)
  const save = () => { try { localStorage.setItem(draftKey, JSON.stringify(state)); } catch { /* stockage plein ou interdit */ } };
  const clearDraft = () => { try { localStorage.removeItem(draftKey); } catch { /* idem */ } };
  const restore = () => {
    if (editing) { state = { ...blank(), ...initial, client_uuid: null }; return false; }
    try {
      const saved = JSON.parse(localStorage.getItem(draftKey) || "null");
      if (saved && saved.lines?.length) { state = { ...blank(), ...saved }; return true; }
    } catch { /* brouillon illisible : on repart de zéro */ }
    return false;
  };

  // ------------------------------------------------------------------ chrono
  const timer = $("#timer");
  const touch = () => { if (!state.opened_at) state.opened_at = Date.now(); };
  setInterval(() => {
    if (!timer) return;
    const s = state.opened_at ? Math.floor((Date.now() - state.opened_at) / 1000) : 0;
    timer.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    timer.classList.toggle("is-slow", s >= 35);  // objectif : 35 s (EF-05)
  }, 500);

  // ---------------------------------------------------------- canal et champs
  const channelInput = () => $("input[name=channel]:checked");
  const kind = () => {
    const input = channelInput();
    if (!input) return "";
    return input.dataset.platform ? "platform" : input.dataset.counter ? "counter" : "direct";
  };
  const applyChannel = () => {
    $$("[data-for]", form).forEach((el) => el.classList.toggle("d-none", !el.dataset.for.split(" ").includes(kind())));
  };
  const reloadGrid = () => {
    if (!state.channel) return;
    htmx.ajax("GET", `${form.dataset.gridUrl}?channel=${encodeURIComponent(state.channel)}`, { target: "#grid", swap: "innerHTML" });
  };

  const writeFields = () => {
    $$("input[name=channel]", form).forEach((i) => { i.checked = i.value === state.channel; });
    $$("[data-field]", form).forEach((el) => {
      const value = state[el.dataset.field] ?? "";
      if (el.type === "radio") el.checked = String(el.value) === String(value);
      else el.value = value;
    });
    $$("[data-discount]", form).forEach((el) => { el.value = state.discount?.[el.dataset.discount] ?? ""; });
    if (state.discount?.value) $("#discount-panel").open = true;
    applyChannel();
  };

  form.addEventListener("change", (event) => {
    const el = event.target;
    touch();
    if (el.name === "channel") {
      state.channel = el.value;
      applyChannel();
      reloadGrid();  // prix du canal (RG-04)
    } else if (el.dataset.field) {
      state[el.dataset.field] = el.type === "radio" ? el.value : el.value.trim();
    } else if (el.dataset.discount) {
      state.discount[el.dataset.discount] = el.value;
    }
    changed();
  });
  form.addEventListener("input", (event) => {
    const el = event.target;
    if (el.matches("textarea[data-field], input[type=text][data-field], input:not([type])[data-field]")) {
      state[el.dataset.field] = el.value;
      changed(800);
    } else if (el.dataset.discount) {
      state.discount[el.dataset.discount] = el.value;
      changed(800);
    }
  });

  // ------------------------------------------------------------- client
  const readCustomer = () => {
    const card = $("#lookup-result [data-customer-id]");
    state.customer_id = card ? Number(card.dataset.customerId) : null;
    state.phone = $("#tel")?.value.replace(/\D/g, "") || state.phone;
    const address = $("#lookup-result [name=address_id]:checked") || $("#lookup-result input[type=hidden][name=address_id]");
    if (card && address && (!state.address_id || !$(`#lookup-result [name=address_id][value="${state.address_id}"]`))) {
      state.address_id = Number(address.value);
    }
    if (card && state.address_id) {
      const radio = $(`#lookup-result input[type=radio][name=address_id][value="${state.address_id}"]`);
      if (radio) radio.checked = true;
    }
    changed();
  };
  document.body.addEventListener("htmx:afterSwap", (event) => {
    if (event.target.id === "lookup-result") readCustomer();
    if (event.target.id === "grid") renderCart();
  });

  // ---------------------------------------------------------------- panier
  const menu = () => JSON.parse($("#menu-data")?.textContent || "[]");
  const product = (id) => menu().find((p) => p.id === Number(id));
  const sameLine = (a, b) => a.product_id === b.product_id && a.note === b.note
    && [...a.option_ids].sort().join() === [...b.option_ids].sort().join();

  const addLine = (line) => {
    touch();
    const existing = state.lines.find((l) => sameLine(l, line));
    if (existing) existing.quantity = Math.min(99, existing.quantity + line.quantity);
    else state.lines.push({ ...line, key: uuid() });
    renderCart();
    changed();
  };

  const renderCart = () => {
    const list = $("#cart-lines");
    list.replaceChildren(...state.lines.map((line) => {
      const li = document.createElement("li");
      li.className = "cart-line";
      const label = document.createElement("div");
      label.className = "flex-grow-1";
      const name = document.createElement("b");
      name.textContent = line.name;
      label.append(name);
      for (const extra of [line.options_label, line.note]) {
        if (!extra) continue;
        const small = document.createElement("span");
        small.className = "d-block small text-body-secondary";
        small.textContent = extra;
        label.append(small);
      }
      const qty = document.createElement("div");
      qty.className = "btn-group";
      qty.setAttribute("role", "group");
      qty.setAttribute("aria-label", `Quantité de ${line.name}`);
      const button = (text, aria, delta) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn btn-outline-secondary";
        b.textContent = text;
        b.setAttribute("aria-label", aria);
        b.addEventListener("click", () => {
          line.quantity += delta;
          if (line.quantity < 1) state.lines = state.lines.filter((l) => l !== line);
          renderCart();
          changed();
        });
        return b;
      };
      const count = document.createElement("span");
      count.className = "btn btn-light disabled tabular fw-bold";
      count.textContent = line.quantity;
      qty.append(button("−", `Retirer un ${line.name}`, -1), count, button("+", `Ajouter un ${line.name}`, 1));
      li.append(label, qty);
      return li;
    }));
    if (!state.lines.length) {
      const empty = document.createElement("li");
      empty.className = "text-body-secondary";
      empty.textContent = "Panier vide : touchez un article.";
      list.append(empty);
    }
  };

  // Options d'un article (accompagnement, sauce, cuisson…)
  const optionsModal = new bootstrap.Modal("#options-modal");
  let pending = null;
  form.addEventListener("click", (event) => {
    const btn = event.target.closest(".product-btn");
    if (!btn || btn.disabled) return;
    const item = product(btn.dataset.productId);
    if (!item) return;
    const choices = item.groups.filter((g) => g.options.length > 1 || !g.is_required);
    if (!choices.length) {
      const defaults = item.groups.flatMap((g) => g.options.filter((o) => o.is_default).map((o) => o));
      addLine({ product_id: item.id, name: item.short_name, quantity: 1, option_ids: defaults.map((o) => o.id),
                options_label: defaults.map((o) => o.name).join(" · "), note: "" });
      return;
    }
    pending = item;
    $("#opt-t").textContent = item.short_name;
    const body = $("#options-body");
    body.replaceChildren(...item.groups.map((group) => {
      const fs = document.createElement("fieldset");
      fs.className = "mb-3";
      const legend = document.createElement("legend");
      legend.className = "fs-6 fw-bold";
      legend.textContent = group.name + (group.is_required ? "" : " (facultatif)");
      fs.append(legend);
      const multiple = group.max_choices > 1;
      const wrap = document.createElement("div");
      wrap.className = "d-flex flex-wrap gap-2";
      group.options.forEach((option) => {
        const id = `opt-${group.id}-${option.id}`;
        const input = document.createElement("input");
        Object.assign(input, { type: multiple ? "checkbox" : "radio", className: "btn-check", name: `g${group.id}`, id,
                               value: option.id, checked: option.is_default, disabled: !option.is_available });
        const label = document.createElement("label");
        label.className = "btn btn-outline-primary btn-lg";
        label.htmlFor = id;
        label.textContent = option.name + (option.price_delta ? ` +${option.price_delta}` : "") + (option.is_available ? "" : " (épuisé)");
        wrap.append(input, label);
      });
      fs.append(wrap);
      return fs;
    }), (() => {
      const note = document.createElement("input");
      Object.assign(note, { className: "form-control", id: "line-note", placeholder: "Note (bien grillé, sans piment…)", maxLength: 200 });
      note.setAttribute("aria-label", "Note pour cet article");
      return note;
    })());
    optionsModal.show();
  });

  document.addEventListener("click", (event) => {
    const action = event.target.closest("[data-action]")?.dataset.action;
    if (action === "add-with-options" && pending) {
      const checked = $$("#options-body input:checked");
      const names = checked.map((i) => $(`label[for="${i.id}"]`).textContent.replace(/ \+\d+$/, ""));
      addLine({ product_id: pending.id, name: pending.short_name, quantity: 1, option_ids: checked.map((i) => Number(i.value)),
                options_label: names.join(" · "), note: $("#line-note").value.trim() });
      optionsModal.hide();
      pending = null;
    } else if (action === "recap") {
      openRecap();
    } else if (action === "confirm") {
      send();
    } else if (action === "reset") {
      if (state.lines.length && !confirm("Effacer la commande en cours ?")) return;
      clearDraft();
      if (editing) { location.href = location.pathname.replace(/modifier\/$/, ""); return; }
      const channel = state.channel;
      state = { ...blank(), channel };
      $("#tel") && ($("#tel").value = "");
      $("#lookup-result") && $("#lookup-result").replaceChildren();
      $("#draft-banner").classList.add("d-none");
      writeFields(); renderCart(); changed();
    }
    const reorder = event.target.closest("[data-reorder-url]");
    if (reorder) {
      fetch(reorder.dataset.reorderUrl, { headers: { Accept: "application/json" } })
        .then((r) => r.json())
        .then((lines) => {
          const skipped = [];
          lines.forEach((l) => (l.is_available
            ? addLine({ product_id: l.product_id, name: l.product_name, quantity: l.quantity, option_ids: l.option_ids,
                        options_label: "", note: l.note })
            : skipped.push(`${l.product_name} (${l.unavailable_reason})`)));
          if (skipped.length) alert(`Non recopié : ${skipped.join(", ")}`);
        });
    }
  });

  // ------------------------------------------------------- aperçu serveur
  const payload = (extra = {}) => ({
    ...state,
    lines: state.lines.map(({ product_id, quantity, option_ids, note }) => ({ product_id, quantity, option_ids, note })),
    discount: state.discount?.value ? { ...state.discount, value: Number(state.discount.value),
                                        reason_id: state.discount.reason_id ? Number(state.discount.reason_id) : null } : null,
    platform_time: state.platform_time || null,
    manager_pin: $("#manager_pin")?.value || "",
    entry_seconds: state.opened_at ? Math.round((Date.now() - state.opened_at) / 1000) : 0,
    order_id: initial.order_id || null,
    reason: $("#edit_reason")?.value || "",
    ...extra,
  });
  const post = (url, body) => fetch(url, {
    method: "POST", body: JSON.stringify(body),
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
  });
  const network = (message) => {
    const banner = $("#network-banner");
    banner.classList.toggle("d-none", !message);
    $("span", banner).textContent = message || "";
  };

  let previewTimer = null;
  const changed = (wait = 250) => {
    save();
    clearTimeout(previewTimer);
    previewTimer = setTimeout(refreshPreview, wait);
  };
  let previewSeq = 0;  // seule la réponse la plus récente s'affiche (les réseaux lents désordonnent les réponses)
  const refreshPreview = async () => {
    const seq = ++previewSeq;
    if (!state.lines.length) {
      $("#summary").innerHTML = "<p class=\"text-body-secondary mb-0\">Ajoutez des articles : le total s'affiche ici.</p>";
      return;
    }
    try {
      const response = await post(form.dataset.previewUrl, payload());
      const html = await response.text();
      if (seq !== previewSeq) return;  // une saisie plus récente a déjà relancé l'aperçu
      $("#summary").innerHTML = html;
      $("#manager-pin-box").classList.toggle("d-none", !$("#summary").textContent.includes("code du gérant") && !initial.needs_manager);
      network("");
    } catch {
      network("Hors connexion : la commande est gardée sur ce poste. Le total sera recalculé au retour du réseau.");
    }
  };

  // ------------------------------------------------- récapitulatif et envoi
  const recapModal = new bootstrap.Modal("#recap-modal");
  const openRecap = async () => {
    try {
      const response = await post(form.dataset.previewUrl, payload({ recap: true }));
      $("#recap-body").innerHTML = await response.text();
      $("#send-status").textContent = "";
      $("[data-action=confirm]").disabled = Boolean($("#recap-body [data-error-field]"));
      recapModal.show();
    } catch {
      network("Hors connexion : impossible d'afficher le récapitulatif. Réessayez dans un instant.");
    }
  };

  let sending = false;
  const send = async () => {
    if (sending) return;
    sending = true;
    const button = $("[data-action=confirm]");
    button.disabled = true;
    const status = $("#send-status");
    for (let attempt = 1; ; attempt++) {
      status.textContent = attempt === 1 ? "Envoi…" : `Connexion perdue : nouvel essai (${attempt})…`;
      try {
        const response = await post(form.dataset.submitUrl, payload());
        const data = await response.json();
        if (!data.ok) {
          status.textContent = "";
          $("#recap-body").insertAdjacentHTML("afterbegin", `<div class="alert alert-danger" role="alert">${data.error.replace(/</g, "&lt;")}</div>`);
          if (data.field === "discount" || data.field === "manager_pin") $("#manager-pin-box").classList.remove("d-none");
          break;
        }
        clearDraft();
        if (editing || data.redirect) { location.href = data.redirect || data.url; return; }
        recapModal.hide();
        const channel = state.channel;
        state = { ...blank(), channel };
        $("#tel") && ($("#tel").value = "");
        $("#lookup-result") && $("#lookup-result").replaceChildren();
        writeFields(); renderCart(); changed();
        const box = document.getElementById("live-toasts");
        if (box) {
          const ok = document.createElement("div");
          ok.className = "alert alert-success shadow fw-bold fs-5";
          ok.setAttribute("role", "status");
          ok.textContent = `Commande #${data.number} envoyée en cuisine`;
          box.prepend(ok);
          setTimeout(() => ok.remove(), 8000);
        }
        break;
      } catch {
        // Réseau coupé : la commande reste en brouillon, on réessaie (même client_uuid : pas de doublon).
        await new Promise((resolve) => setTimeout(resolve, Math.min(3000 * attempt, 15000)));
      }
    }
    sending = false;
    button.disabled = false;
  };

  // ------------------------------------------------------------ démarrage
  const restored = restore();
  writeFields();
  renderCart();
  if (state.channel && $("#grid [data-channel]")?.dataset.channel !== state.channel) reloadGrid();
  if (state.phone && $("#tel")) {
    $("#tel").value = state.phone;
    // HTMX branche ses écouteurs au chargement de la page : on relance la recherche après lui.
    const relookup = () => htmx.trigger("#tel", "search");
    if (document.readyState === "complete") relookup();
    else window.addEventListener("load", relookup);
  }
  if (restored) $("#draft-banner").classList.remove("d-none");
  if (state.lines.length) refreshPreview();
})();

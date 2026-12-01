/* Formulaire d'encaissement (poste et livreur) : affiche la référence pour le mobile money
   et la carte, le montant reçu et la monnaie à rendre pour les espèces. Sans JS, tous les
   champs restent visibles et le serveur contrôle tout (EF-28, RG-07). */
(() => {
  document.querySelectorAll("form[data-payment]").forEach((form) => {
    const total = Number(form.dataset.total || 0);
    const refBox = form.querySelector("[data-ref-field]");
    const cashBox = form.querySelector("[data-cash-field]");
    const received = form.querySelector("input[name=cash_received]");
    const change = form.querySelector("[data-change]");
    const fcfa = (n) => `${n.toLocaleString("fr-FR").replace(/ /g, " ")} F CFA`;

    const update = () => {
      const checked = form.querySelector("input[name=method]:checked");
      const needsRef = checked?.dataset.ref === "1";
      const cash = checked?.value === "ESPECES";
      refBox?.classList.toggle("d-none", !needsRef);
      refBox?.querySelector("input")?.toggleAttribute("required", needsRef);
      cashBox?.classList.toggle("d-none", !cash);
      if (change && received) {
        const value = Number(received.value.replace(/\D/g, "")) || 0;
        change.textContent = !value ? "" : value >= total ? `Monnaie à rendre : ${fcfa(value - total)}` : "Montant insuffisant";
        change.classList.toggle("text-danger", value > 0 && value < total);
      }
    };
    form.addEventListener("change", update);
    form.addEventListener("input", update);
    form.querySelectorAll("[data-amount]").forEach((b) => b.addEventListener("click", () => {
      received.value = b.dataset.amount;
      update();
    }));
    update();
  });
})();

/* Pavé numérique du code PIN (amélioration progressive : sans JS, le champ reste saisissable).
   Boutons [data-digit] / [data-erase] et clavier physique ; envoi automatique au 4e chiffre. */
(() => {
  const form = document.querySelector("form:has(input[name=pin])");
  if (!form) return;
  const input = form.querySelector("input[name=pin]");
  const max = Number(input.maxLength) || 4;
  form.querySelector(".pin-input")?.classList.add("visually-hidden");  // les points suffisent

  const render = () =>
    form.querySelectorAll("[data-dot]").forEach((dot, i) => dot.classList.toggle("filled", i < input.value.length));
  const press = (digit) => {
    if (digit === null) input.value = input.value.slice(0, -1);
    else if (input.value.length < max) input.value += digit;
    render();
    if (input.value.length === max) form.requestSubmit();
  };

  form.addEventListener("click", (event) => {
    const key = event.target.closest("[data-digit], [data-erase]");
    if (key) press(key.dataset.erase !== undefined ? null : key.dataset.digit);
  });
  document.addEventListener("keydown", (event) => {
    if (/^\d$/.test(event.key)) { event.preventDefault(); press(event.key); }
    else if (event.key === "Backspace") { event.preventDefault(); press(null); }
  });
  input.addEventListener("focus", () => input.blur());  // évite le clavier du système sur tablette
})();

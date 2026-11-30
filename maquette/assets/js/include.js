/* Mini système d'include (équivalent maquette de {% include %} Django).
 *
 *   <div data-include="partials/badge-canal.html" data-arg-canal="o.canal"></div>
 *     ≈ {% include "components/badge_canal.html" with canal=o.canal %}
 *
 * Dans le partial, {{canal}} est remplacé par l'expression passée, {{root}} par le
 * chemin vers la racine de la maquette (balise <meta name="root">).
 * Les includes sont résolus (y compris dans les <template> Alpine) AVANT le
 * démarrage d'Alpine, qui est chargé ensuite par ce script.
 */
(function () {
  const root = document.querySelector('meta[name="root"]')?.content ?? "";
  const cache = {};
  const get = (src) => (cache[src] ??= fetch(root + src).then((r) => {
    if (!r.ok) throw new Error(`Partial introuvable : ${src}`);
    return r.text();
  }));

  async function resolve(scope) {
    for (let pass = 0; pass < 10; pass++) {
      const nodes = [];
      const collect = (s) => {
        nodes.push(...s.querySelectorAll("[data-include]"));
        s.querySelectorAll("template").forEach((t) => collect(t.content)); // templates Alpine, à toute profondeur
      };
      collect(scope);
      if (!nodes.length) return;
      await Promise.all(nodes.map(async (node) => {
        let html = await get(node.dataset.include);
        const args = { root };
        for (const [k, v] of Object.entries(node.dataset)) {
          if (k.startsWith("arg")) args[k.slice(3).toLowerCase()] = v;
        }
        html = html.replace(/<!--[\s\S]*?-->/, "").replace(/\{\{\s*(\w+)\s*\}\}/g, (m, k) => (k in args ? args[k] : ""));
        const tpl = document.createElement("template");
        tpl.innerHTML = html.trim();
        node.replaceWith(...tpl.content.childNodes);
      }));
    }
  }

  async function boot() {
    try {
      await resolve(document);
    } catch (e) {
      console.error(e);
    }
    const s = document.createElement("script");
    s.src = root + "assets/js/vendor/alpine.min.js";
    document.head.appendChild(s);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();

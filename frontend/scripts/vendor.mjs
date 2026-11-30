// Copie les bibliothèques JS (versions figées dans package.json) vers src/static/js/vendor.
// Pas de CDN : l'application doit fonctionner sur un réseau faible (ENF-04).
import { copyFileSync, mkdirSync } from "node:fs";

const out = new URL("../../src/static/js/vendor/", import.meta.url);
mkdirSync(out, { recursive: true });
const files = {
  "htmx.min.js": "../node_modules/htmx.org/dist/htmx.min.js",
  "bootstrap.bundle.min.js": "../node_modules/bootstrap/dist/js/bootstrap.bundle.min.js",
  // référencé par sourceMappingURL : requis par collectstatic (Manifest)
  "bootstrap.bundle.min.js.map": "../node_modules/bootstrap/dist/js/bootstrap.bundle.min.js.map",
};
for (const [name, src] of Object.entries(files)) {
  copyFileSync(new URL(src, import.meta.url), new URL(name, out));
  console.log(`vendor: ${name}`);
}

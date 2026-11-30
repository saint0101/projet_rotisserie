// Présentation de la maquette Tasty Roasty (lot 1, T-01) → maquette_rotisserie.pptx
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const IMG = path.join(__dirname, "img");
const OUT = process.argv[2] || path.join(__dirname, "maquette_rotisserie.pptx");
const img = (n) => path.join(IMG, n.endsWith(".png") ? n : n + ".jpg");

const THEME = {
  name: "Tasty Roasty",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "261E1A", lt1: "FFFFFF", dk2: "4E1710", lt2: "FFF8EC",
    accent1: "842719", accent2: "F68223", accent3: "F8A520", accent4: "CA2824",
    accent5: "6C5A4A", accent6: "1F7A3A", hlink: "B04B0E", folHlink: "6A1F14",
  },
};
const HEX = { border: "E9DCCB", shadow: "261E1A" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 × 7.5
pres.title = "Maquette interactive · Tasty Roasty";
pres.author = "Équipe projet";
pres.subject = "Application La Rôtisserie · lot 1 · T-01";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const W = 13.333, M = 0.6;

/* ---------- Layouts ---------- */
pres.defineSlideMaster({
  title: "Titre",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 3.55, w: 8.2, h: 1.5, fontSize: 44, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "Titre" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 5.2, w: 8.2, h: 1.2, fontSize: 20, color: C.background2, valign: "top", align: "left", margin: 0 }, text: "Sous-titre" } },
  ],
});
pres.defineSlideMaster({
  title: "Section",
  background: { color: C.accent1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.4, w: 8.5, h: 1.4, fontSize: 54, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "Section" } },
    { placeholder: { options: { name: "body", type: "body", x: M, y: 3.95, w: 8.5, h: 1.6, fontSize: 20, color: C.background2, valign: "top", align: "left", margin: 0 }, text: "Appareil et écrans" } },
  ],
  slideNumber: { x: W - 1.1, y: 6.95, w: 0.6, h: 0.3, fontSize: 10, color: C.background2, align: "right" },
});
pres.defineSlideMaster({
  title: "Contenu",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: W - 2 * M, h: 0.8, fontSize: 32, bold: true, color: C.accent1, valign: "middle", align: "left", margin: 0 }, text: "Titre" } },
    { text: { text: "Tasty Roasty · maquette interactive du lot 1 (T-01) · données fictives", options: { x: M, y: 6.95, w: 8, h: 0.3, fontSize: 10, color: C.accent5, margin: 0 } } },
  ],
  slideNumber: { x: W - 1.1, y: 6.95, w: 0.5, h: 0.3, fontSize: 10, color: C.accent5, align: "right" },
});

/* ---------- Appareils (motif : la capture dans son appareil) ---------- */
const KIND = {
  tab: { ar: 1.6, pad: 0.1, r: 0.16 },
  tv: { ar: 16 / 9, pad: 0.1, r: 0.06 },
  pc: { ar: 1.6, pad: 0.04, r: 0.06, light: true },
  phone: { ar: 780 / 1688, pad: 0.07, r: 0.2 },
  ticket: { ar: 320 / 703, pad: 0.03, r: 0.02, light: true },
};
const outerW = (kind, H) => { const k = KIND[kind]; return (H - 2 * k.pad) * k.ar + 2 * k.pad; };
function device(slide, name, kind, x, y, H) {
  const k = KIND[kind], w = outerW(kind, H);
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h: H, rectRadius: k.r, objectName: `Cadre ${name}`,
    fill: { color: k.light ? C.background1 : C.text1 },
    line: k.light ? { color: HEX.border, width: 0.75 } : { type: "none" },
    shadow: { type: "outer", color: HEX.shadow, opacity: 0.22, blur: 10, offset: 3, angle: 90 },
  });
  slide.addImage({ path: img(name), x: x + k.pad, y: y + k.pad, w: w - 2 * k.pad, h: H - 2 * k.pad, altText: `Capture ${name}`, objectName: `Capture ${name}` });
  return w;
}

/** Rangée d'appareils centrée avec légende sous chacun. items: [{img, kind, cap, sub}] */
function row(slide, items, { top0 = 1.35, bottom = 6.75, maxH = 4.45, gap = 0.45 } = {}) {
  const avail = W - 2 * M - gap * (items.length - 1);
  let H = maxH;
  const total = (h) => items.reduce((s, it) => s + outerW(it.kind, h), 0);
  if (total(H) > avail) { let lo = 1, hi = H; for (let i = 0; i < 30; i++) { const mid = (lo + hi) / 2; total(mid) > avail ? (hi = mid) : (lo = mid); } H = lo; }
  const top = top0 + Math.max(0, (bottom - top0 - (H + 1.0)) / 2);
  let x = (W - total(H) - gap * (items.length - 1)) / 2;
  for (const it of items) {
    const w = device(slide, it.img, it.kind, x, top, H);
    const cw = Math.max(w, 2.6), cx = x + w / 2 - cw / 2;
    slide.addText([
      { text: it.cap, options: { bold: true, fontSize: 15, color: C.text1, breakLine: !!it.sub } },
      ...(it.sub ? [{ text: it.sub, options: { fontSize: 12, color: C.accent5 } }] : []),
    ], { x: cx, y: top + H + 0.15, w: cw, h: 0.85, align: "center", valign: "top", margin: 0, isTextBox: true, objectName: `Légende ${it.img}` });
    x += w + gap;
  }
}

/** Grande capture à gauche, explications à droite. */
function hero(slide, { img: name, kind, label, points }) {
  const H = kind === "tv" ? 4.95 : 5.3;
  const w = device(slide, name, kind, M, 1.4, H);
  const x = M + w + 0.5, cw = W - M - x;
  slide.addText(label, { x, y: 1.5, w: cw, h: 0.4, fontSize: 13, bold: true, color: C.accent4, margin: 0, isTextBox: true, objectName: "Repère écran" });
  slide.addText(points.map((p, i) => ({ text: p, options: { bullet: { indent: 16 }, breakLine: i < points.length - 1 } })),
    { x, y: 2.0, w: cw, h: 4.6, fontSize: 16, color: C.text1, valign: "top", margin: 0, paraSpaceAfter: 12, isTextBox: true, objectName: "Points clés" });
}

const content = (title, section, notes) => {
  const s = pres.addSlide({ masterName: "Contenu", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  if (notes) s.addNotes(notes);
  return s;
};
const divider = (title, sub, notes) => {
  pres.addSection({ title });
  const s = pres.addSlide({ masterName: "Section", sectionTitle: title });
  s.addText(title, { placeholder: "title" });
  s.addText(sub, { placeholder: "body" });
  s.addImage({ path: img("emblem-dark.png"), x: 9.6, y: 2.0, w: 3.1, h: 3.1, altText: "Emblème Tasty Roasty", objectName: "Emblème" });
  if (notes) s.addNotes(notes);
  return s;
};

/* ============ 1. Ouverture ============ */
pres.addSection({ title: "Ouverture" });
{
  const s = pres.addSlide({ masterName: "Titre", sectionTitle: "Ouverture" });
  s.addImage({ path: img("logo-dark.png"), x: M - 0.15, y: 0.7, w: 5.6, h: 5.6 / 2.245, altText: "Logo Tasty Roasty · Saveurs du monde", objectName: "Logo" });
  s.addText("Maquette interactive de l'application", { placeholder: "title" });
  s.addText([
    { text: "La Rôtisserie · lot 1 · tâche T-01", options: { breakLine: true } },
    { text: "Présentation au gérant · 25 novembre 2026", options: { fontSize: 16, color: C.accent3 } },
  ], { placeholder: "body" });
  s.addNotes("Objectif de la séance : parcourir la maquette écran par écran et recueillir vos remarques avant le développement. Tout est cliquable dans le navigateur ; ces diapositives en sont les captures.");
}
{
  const s = content("Valider l'ergonomie avant d'écrire une ligne de code", "Ouverture",
    "La maquette est un prototype : elle se parcourt dans le navigateur comme la vraie application, mais rien n'est enregistré. Chaque remarque faite maintenant coûte beaucoup moins cher qu'après le développement.");
  const stats = [
    ["28", "écrans", "couvrant tout le lot 1"],
    ["5", "profils", "opérateur, cuisine, livreur, gérant, client"],
    ["35 s", "par commande", "objectif de saisie au téléphone"],
  ];
  const cw = 3.75, gap = (W - 2 * M - 3 * cw) / 2;
  stats.forEach(([n, u, d], i) => {
    const x = M + i * (cw + gap);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.6, w: cw, h: 3.0, rectRadius: 0.15, fill: { color: C.background2 }, line: { type: "none" }, objectName: `Carte ${u}` });
    s.addText(n, { x: x + 0.35, y: 1.85, w: cw - 0.7, h: 1.3, fontSize: 66, bold: true, color: C.accent1, margin: 0, valign: "bottom", isTextBox: true, objectName: `Chiffre ${u}` });
    s.addText([{ text: u, options: { bold: true, fontSize: 20, color: C.text1, breakLine: true } }, { text: d, options: { fontSize: 14, color: C.accent5 } }],
      { x: x + 0.35, y: 3.25, w: cw - 0.7, h: 1.15, margin: 0, valign: "top", isTextBox: true, objectName: `Libellé ${u}` });
  });
  s.addText([
    { text: "Prototype cliquable, sans serveur : ", options: { bold: true } },
    { text: "données fictives ivoiriennes, rien n'est enregistré. Vos remarques sont intégrées avant le développement Django." },
  ], { x: M, y: 5.1, w: W - 2 * M, h: 0.9, fontSize: 16, color: C.text1, margin: 0, isTextBox: true, objectName: "Principe" });
}
{
  const s = content("Le parcours d'une commande, de l'appel au tableau de bord", "Ouverture",
    "C'est le fil conducteur de la démonstration : on suit une même commande à travers les cinq profils.");
  const steps = [
    ["Appel ou message", "Opérateur"], ["Saisie", "Opérateur"], ["Préparation", "Cuisine"], ["Livraison", "Livreur"],
    ["Paiement", "Opérateur ou livreur"], ["Justificatif", "Client"], ["Tableau de bord", "Gérant"],
  ];
  const n = steps.length, D = 0.95, span = W - 2 * M, step = span / n, cy = 2.6;
  s.addShape(pres.shapes.LINE, { x: M + step / 2, y: cy + D / 2, w: step * (n - 1), h: 0, line: { color: C.accent3, width: 3 }, objectName: "Fil du parcours" });
  steps.forEach(([t, r], i) => {
    const cx = M + step * i + step / 2;
    s.addShape(pres.shapes.OVAL, { x: cx - D / 2, y: cy, w: D, h: D, fill: { color: i === 1 ? C.accent2 : C.accent1 }, line: { color: C.background1, width: 3 }, objectName: `Étape ${i + 1}` });
    s.addText(String(i + 1), { x: cx - D / 2, y: cy, w: D, h: D, fontSize: 30, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: `Numéro ${i + 1}` });
    s.addText([{ text: t, options: { bold: true, fontSize: 16, color: C.text1, breakLine: true } }, { text: r, options: { fontSize: 13, color: C.accent5 } }],
      { x: cx - step / 2 + 0.05, y: cy + D + 0.25, w: step - 0.1, h: 1.0, align: "center", valign: "top", margin: 0, isTextBox: true, objectName: `Libellé étape ${i + 1}` });
  });
  s.addText("L'étape 2, la saisie, est l'écran clé : c'est là que se jouent les 35 secondes.", { x: M, y: 5.3, w: W - 2 * M, h: 0.5, fontSize: 16, italic: true, color: C.accent5, align: "center", margin: 0, isTextBox: true, objectName: "Remarque" });
}
{
  const s = content("Une charte tirée du logo Tasty Roasty", "Ouverture",
    "Les couleurs viennent du logo. Le cahier des charges imposait une palette chaude : elle l'est naturellement. Les couleurs des canaux reviennent sur tous les écrans pour reconnaître d'un coup d'œil d'où vient une commande.");
  s.addImage({ path: img("logo.png"), x: M, y: 1.4, w: 3.6, h: 3.6 / 2.245, altText: "Logo Tasty Roasty", objectName: "Logo" });
  const sw = [["Brun", "842719"], ["Flamme", "CA2824"], ["Braise", "F36321"], ["Orange", "F68223"], ["Ambre", "F8A520"]];
  s.addText("Couleurs de la marque", { x: M, y: 3.25, w: 6, h: 0.35, fontSize: 14, bold: true, color: C.text1, margin: 0, isTextBox: true });
  sw.forEach(([nom, hx], i) => {
    const x = M + i * 1.25;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 3.7, w: 1.05, h: 1.05, rectRadius: 0.12, fill: { color: hx }, line: { type: "none" }, objectName: `Couleur ${nom}` });
    s.addText([{ text: nom, options: { bold: true, breakLine: true } }, { text: "#" + hx, options: { color: C.accent5 } }],
      { x: x - 0.05, y: 4.82, w: 1.15, h: 0.55, fontSize: 11, color: C.text1, align: "center", margin: 0, isTextBox: true });
  });
  const canaux = [["Téléphone", "1D5FA8", "FFFFFF"], ["WhatsApp", "14804A", "FFFFFF"], ["Yango Food", "B3245F", "FFFFFF"], ["Glovo", "FFC83D", "3A2A00"], ["Comptoir", "842719", "FFFFFF"]];
  s.addText("Un code couleur par canal", { x: M, y: 5.55, w: 6, h: 0.35, fontSize: 14, bold: true, color: C.text1, margin: 0, isTextBox: true });
  let cx = M;
  canaux.forEach(([nom, bg, fg]) => {
    const w = 0.22 + nom.length * 0.105;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: cx, y: 6.0, w, h: 0.4, rectRadius: 0.2, fill: { color: bg }, line: { type: "none" }, objectName: `Canal ${nom}` });
    s.addText(nom, { x: cx, y: 6.0, w, h: 0.4, fontSize: 12, bold: true, color: fg, align: "center", valign: "middle", margin: 0, isTextBox: true });
    cx += w + 0.15;
  });
  const pts = [
    ["Palette chaude", "imposée par le cahier des charges, issue du logo"],
    ["Lisible partout", "contrastes vérifiés au niveau AA"],
    ["Fait pour le doigt", "boutons d'au moins 48 px, peu de texte"],
    ["Cuisine en sombre", "lisible à 2 mètres sur l'écran TV"],
  ];
  pts.forEach(([t, d], i) => {
    const y = 1.5 + i * 1.2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.6, y, w: 5.13, h: 1.0, rectRadius: 0.12, fill: { color: C.background2 }, line: { type: "none" }, objectName: `Principe ${i + 1}` });
    s.addText([{ text: t, options: { bold: true, fontSize: 16, color: C.accent1, breakLine: true } }, { text: d, options: { fontSize: 14, color: C.text1 } }],
      { x: 7.85, y, w: 4.7, h: 1.0, valign: "middle", margin: 0, isTextBox: true });
  });
}

/* ============ 2. Opérateur ============ */
const OP = "Opérateur";
divider(OP, "Tablette en caisse (1280 × 800) et PC\nÉcrans 1 à 11 · objectif : une commande saisie en 35 s",
  "L'opérateur prend les appels et les messages, saisit les commandes, suit leur avancement et encaisse.");
row(content("Connexion rapide par code PIN", OP,
  "Chaque membre de l'équipe choisit son profil puis tape son code. Après 5 erreurs, le compte est verrouillé. Le gérant se connecte avec un mot de passe et un code à 6 chiffres reçu sur son téléphone."), [
  { img: "01-auth-choix", kind: "tab", cap: "Choix du profil", sub: "Écran 1 · T-04, T-08" },
  { img: "01b-auth-pin", kind: "phone", cap: "Pavé PIN", sub: "Verrouillé après 5 échecs" },
  { img: "02b-auth-2fa", kind: "phone", cap: "Gérant : code 2FA", sub: "Écran 2 · T-08" },
]);
hero(content("Saisie multicanal : toute la commande sur un seul écran", OP,
  "C'est l'écran le plus important. On choisit le canal, on tape le numéro du client : sa fiche apparaît avec sa dernière commande. On touche les articles, le total se calcule tout seul. Le chronomètre en haut mesure le temps de saisie."), {
  img: "03b-saisie-remplie", kind: "tab", label: "Écran 3 · T-13 à T-20",
  points: [
    "Canal obligatoire en tête : Téléphone, WhatsApp, Yango, Glovo, Comptoir",
    "Client retrouvé par son numéro ; « Même commande » en un clic",
    "Gros boutons d'articles, panier et total calculés en direct",
    "Livraison offerte affichée dès que le seuil est atteint",
    "Chronomètre visible : objectif 35\u00a0s",
  ],
});
row(content("Options et commandes des plateformes", OP,
  "Les options s'ouvrent dans une fenêtre à gros boutons. Pour Yango et Glovo, la référence de la plateforme est obligatoire et un doublon est signalé tout de suite."), [
  { img: "03c-saisie-options", kind: "tab", cap: "Options d'un article", sub: "Taille, accompagnement, sauce, note · T-17" },
  { img: "03d-saisie-glovo", kind: "tab", cap: "Commande Glovo", sub: "Référence en double détectée · T-19" },
]);
row(content("Remise contrôlée, puis envoi en cuisine", OP,
  "Toute remise demande un motif et votre code PIN de gérant. Après le récapitulatif, la commande part en cuisine et un message le confirme."), [
  { img: "04b-remise-pin", kind: "tab", cap: "Remise validée par le gérant", sub: "Motif obligatoire · écran 4 · T-18" },
  { img: "05b-envoyee", kind: "tab", cap: "« Envoyée en cuisine »", sub: "Récapitulatif et validation · écran 5 · T-22" },
]);
hero(content("Suivi des commandes du jour", OP,
  "Toutes les commandes du jour, rangées par statut. Quand la cuisine termine une commande, l'opérateur est prévenu par un signal sonore."), {
  img: "06b-suivi-prete", kind: "tab", label: "Écran 6 · T-27, T-31",
  points: [
    "Colonnes par statut, badge du canal, temps écoulé",
    "Signal sonore quand une commande est prête",
    "Recherche par numéro, nom ou téléphone",
    "Retards mis en évidence",
  ],
});
row(content("Détail d'une commande et annulation", OP,
  "Chaque changement de statut est horodaté avec son auteur. Une commande déjà en préparation ne peut être annulée que par le gérant, avec un motif."), [
  { img: "07-commande", kind: "tab", cap: "Historique horodaté", sub: "Écran 7 · T-23" },
  { img: "07c-annulation", kind: "tab", cap: "Annulation avec motif", sub: "Bloquée après préparation, sauf gérant" },
]);
row(content("Paiement et encaissement", OP,
  "Tous les moyens de paiement utilisés à Abidjan. Pour le mobile money, la référence de transaction est obligatoire et une même référence ne peut pas servir deux fois."), [
  { img: "08-paiement", kind: "tab", cap: "Choix du moyen de paiement", sub: "Wave, Orange Money, MTN, Moov, carte, espèces · T-38" },
  { img: "08b-paiement-doublon", kind: "tab", cap: "Référence en double refusée", sub: "Écran 8 · T-39" },
]);
hero(content("Justificatif et facture normalisée", OP,
  "Chaque paiement produit un reçu numéroté sans trou. L'opérateur l'envoie au client par WhatsApp, puis reporte le numéro de facture normalisée (FNE) donné par la DGI. L'automatisation avec la DGI est prévue au lot 2."), {
  img: "09-justificatif", kind: "tab", label: "Écran 9 · T-43 à T-45",
  points: [
    "Reçus numérotés en continu, sans trou",
    "Envoi au client par WhatsApp en un clic",
    "Liste des reçus en attente de numéro FNE",
    "Saisie manuelle du numéro FNE (API DGI au lot 2)",
  ],
});
row(content("Quand le réseau ou l'application fait défaut", OP,
  "Si l'application est indisponible, on continue sur bons papier, puis on les ressaisit avec l'heure réelle. Si le réseau faiblit, la commande en cours est gardée comme brouillon."), [
  { img: "10b-ressaisie-saisie", kind: "tab", cap: "Ressaisie des bons papier", sub: "Heure réelle et badge « Ressaisie » · écran 10 · T-60" },
  { img: "11-hors-ligne", kind: "tab", cap: "Réseau faible", sub: "Brouillon conservé, reprise automatique · écran 11 · T-24" },
]);

/* ============ 3. Cuisine ============ */
const CU = "Cuisine";
divider(CU, "Écran TV (1920 × 1080) et tablette\nThème sombre lisible à 2 m · écrans 12 et 13",
  "La cuisine voit arriver les commandes en temps réel, sans papier.");
hero(content("File de production sur l'écran TV", CU,
  "Les commandes arrivent dans l'ordre. Le cuisinier touche Commencer puis Terminer : l'opérateur et le livreur sont prévenus. Une carte change de couleur après 10 minutes. En haut, le total à produire, par exemple 12 demi-poulets."), {
  img: "12-cuisine-tv", kind: "tv", label: "Écran 12 · T-26 à T-29",
  points: [
    "Une carte par commande, dans l'ordre d'arrivée",
    "Boutons Commencer et Terminer géants",
    "Alerte de couleur au-delà de 10 minutes",
    "Bandeau des totaux à produire",
  ],
});
row(content("Produits épuisés et version tablette", CU,
  "Un produit épuisé se coupe en un clic : il disparaît aussitôt de l'écran de saisie de l'opérateur."), [
  { img: "13-epuises", kind: "tab", cap: "Épuisé en 1 clic", sub: "Écran 13 · T-10" },
  { img: "12b-cuisine-tablette", kind: "tab", cap: "La même file sur tablette", sub: "Écran 12" },
]);

/* ============ 4. Livreur ============ */
const LI = "Livreur";
divider(LI, "Smartphone, utilisable d'une main\nÉcrans 14 à 17",
  "Le livreur voit ses courses, appelle le client en un geste et tient sa caisse d'espèces.");
row(content("La tournée du livreur", LI,
  "Pour chaque course : quartier, point de repère, montant à encaisser. Un bouton pour appeler, un pour l'itinéraire, puis Partie et Livrée. En cas d'échec, un motif est obligatoire."), [
  { img: "14-livreur-courses", kind: "phone", cap: "Mes courses", sub: "Écran 14" },
  { img: "15-livreur-course", kind: "phone", cap: "Détail d'une course", sub: "Appeler, itinéraire · T-34" },
  { img: "16-livreur-echec", kind: "phone", cap: "Échec de livraison", sub: "Motif obligatoire · T-35" },
  { img: "17-livreur-caisse", kind: "phone", cap: "Ma caisse", sub: "Écran 17 · T-36" },
]);
row(content("Les espèces en poche sous contrôle", LI,
  "Le livreur voit la monnaie à rendre, est alerté quand il dépasse le plafond d'espèces, et clôture sa caisse en fin de service : l'écart est affiché."), [
  { img: "15c-livreur-encaisser", kind: "phone", cap: "Encaissement", sub: "Monnaie à rendre" },
  { img: "17b-livreur-plafond", kind: "phone", cap: "Plafond dépassé", sub: "Alerte de dépôt · RG-07" },
  { img: "17c-livreur-cloture", kind: "phone", cap: "Clôture de caisse", sub: "Écart affiché · T-36" },
]);

/* ============ 5. Gérant ============ */
const GE = "Gérant";
divider(GE, "PC (1440) et smartphone pour le tableau de bord\nÉcrans 18 à 27",
  "Le gérant pilote la journée, règle les paramètres et contrôle l'argent.");
row(content("Tableau de bord en direct", GE,
  "Ce qui se passe maintenant : commandes par statut et par canal, retards, chiffre d'affaires du jour. Le même tableau s'ouvre sur votre téléphone."), [
  { img: "18-gerant-live", kind: "pc", cap: "Opérations en cours", sub: "Statuts, canaux, retards, CA · écran 18 · T-48" },
  { img: "18b-gerant-live-mobile", kind: "phone", cap: "Sur smartphone", sub: "Écran 18" },
]);
row(content("Les indicateurs de la journée", GE,
  "Les 15 indicateurs du cahier des charges, comparés à la veille, avec flèches et écarts."), [
  { img: "19-gerant-journee", kind: "pc", cap: "KPI-01 à KPI-15 comparés à la veille", sub: "Écran 19 · CDC §6" },
  { img: "19b-gerant-journee-mobile", kind: "phone", cap: "Sur smartphone", sub: "Écran 19" },
]);
hero(content("Rapprochement des plateformes", GE,
  "Vous saisissez les totaux annoncés par Yango et Glovo à côté de ceux de la caisse : les écarts ressortent. L'indicateur KPI-16 mesure la part des commandes bien saisies."), {
  img: "20-gerant-rapprochement", kind: "pc", label: "Écran 20 · T-49 · KPI-16",
  points: [
    "Totaux Yango, Glovo et caisse côte à côte",
    "Écarts mis en évidence",
    "Couverture de saisie mesurée",
  ],
});
row(content("Catalogue et fichier clients", GE,
  "Chaque produit a trois prix : direct, Yango et Glovo. La fiche client garde téléphones, adresses, historique et la date du consentement."), [
  { img: "21-gerant-catalogue", kind: "pc", cap: "Catalogue", sub: "Prix direct, Yango, Glovo · écran 21 · T-09 à T-11" },
  { img: "22-gerant-clients", kind: "pc", cap: "Clients", sub: "Historique, consentement daté · écran 22 · T-14" },
]);
row(content("Paramètres et utilisateurs", GE,
  "Zones et frais de livraison, seuil de livraison offerte, horaires, seuils d'alerte. Création des comptes, rôles et réinitialisation des codes PIN."), [
  { img: "23-gerant-parametres", kind: "pc", cap: "Paramètres métier", sub: "Zones, frais, horaires, seuils · écran 23 · T-05" },
  { img: "24-gerant-utilisateurs", kind: "pc", cap: "Utilisateurs et rôles", sub: "PIN, matrice de droits · écran 24 · T-04" },
]);
row(content("Contrôle : journal d'audit et caisses", GE,
  "Toute action sensible est tracée : qui, quand, valeur avant et après. En fin de service, vous validez la caisse de chaque livreur et ses écarts."), [
  { img: "25-gerant-audit", kind: "pc", cap: "Journal d'audit", sub: "Auteur, date, avant / après · écran 25 · T-06" },
  { img: "26-gerant-caisses", kind: "pc", cap: "Clôture des caisses livreurs", sub: "Validation des écarts · écran 26 · T-36" },
]);
hero(content("Exports en un clic", GE,
  "Commandes, clients, catalogue, paiements, journal : chaque liste s'exporte en CSV ou Excel pour le comptable."), {
  img: "27-gerant-exports", kind: "pc", label: "Écran 27 · T-07",
  points: [
    "Commandes, clients, catalogue, paiements, audit",
    "Format CSV ou Excel",
    "Choix de la période",
  ],
});

/* ============ 6. Client ============ */
const CL = "Client";
divider(CL, "Page web publique ouverte depuis WhatsApp\nImprimable en ticket ou en A5 · écran 28",
  "Le client reçoit un lien par WhatsApp et garde son justificatif.");
row(content("Le justificatif reçu par le client", CL,
  "Le client ouvre le lien sur son téléphone : montant, paiement, reçu complet. Il peut l'imprimer ou l'enregistrer en PDF, en ticket 80 mm ou en A5. Le numéro FNE s'ajoute à la même page dès son émission."), [
  { img: "28-public-recu", kind: "phone", cap: "Page reçue par WhatsApp", sub: "Écran 28 · T-43, T-45" },
  { img: "28d-public-recu-impression", kind: "ticket", cap: "Ticket 80 mm imprimé", sub: "Une seule page" },
  { img: "28c-public-recu-a5", kind: "pc", cap: "Format A5", sub: "Pour les clients entreprises" },
]);

/* ============ 7. Suite ============ */
pres.addSection({ title: "Questions et suite" });
{
  const s = content("13 questions à trancher ensemble", "Questions et suite",
    "Pour chaque question, la maquette applique une hypothèse : il suffit de la confirmer ou de la corriger. Le détail est dans docs/QUESTIONS.md.");
  const Q = [
    "Nom affiché : Tasty Roasty ou La Rôtisserie ?",
    "Accompagnement inclus ou en supplément ?",
    "Prix exacts sur Yango et Glovo ?",
    "Liste des zones et frais de livraison ?",
    "Toute remise validée par le gérant ?",
    "Motifs de remise et d'annulation ?",
    "Calcul du délai annoncé au client ?",
    "Le livreur encaisse-t-il le mobile money ?",
    "Mentions légales et fiscales du reçu ?",
    "Code PIN à 4 ou 6 chiffres ?",
    "Retrait sur place pour téléphone et WhatsApp ?",
    "Durée de validité du lien du reçu ?",
    "Imprimante ticket 80 mm ? Format A5 ?",
  ];
  const colW = 5.9, rowH = 0.72;
  Q.forEach((q, i) => {
    const col = i < 7 ? 0 : 1, r = col ? i - 7 : i;
    const x = M + col * (colW + 0.33), y = 1.4 + r * rowH;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: y + 0.1, w: 0.85, h: 0.42, rectRadius: 0.21, fill: { color: C.accent1 }, line: { type: "none" }, objectName: `Pastille Q-${i + 1}` });
    s.addText(`Q-${String(i + 1).padStart(2, "0")}`, { x, y: y + 0.1, w: 0.85, h: 0.42, fontSize: 12, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
    s.addText(q, { x: x + 1.0, y, w: colW - 1.0, h: 0.62, fontSize: 15, color: C.text1, valign: "middle", margin: 0, isTextBox: true, objectName: `Question ${i + 1}` });
  });
}
{
  const s = pres.addSlide({ masterName: "Titre", sectionTitle: "Questions et suite" });
  s.addImage({ path: img("logo-dark.png"), x: M - 0.15, y: 0.8, w: 3.6, h: 3.6 / 2.245, altText: "Logo Tasty Roasty", objectName: "Logo" });
  s.addText("Prochaines étapes", { x: M, y: 2.75, w: 8, h: 0.9, fontSize: 40, bold: true, color: C.background1, margin: 0, isTextBox: true });
  const steps = [
    ["Vos remarques", "Sur les écrans et les 13 questions ouvertes"],
    ["Corrections", "Intégrées à la maquette, puis validation finale"],
    ["Développement", "Lot 1 en Django, à partir des écrans validés"],
  ];
  const cw = 3.75, gap = (W - 2 * M - 3 * cw) / 2;
  steps.forEach(([t, d], i) => {
    const x = M + i * (cw + gap), y = 4.0;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: cw, h: 2.4, rectRadius: 0.15, fill: { color: C.accent1 }, line: { type: "none" }, objectName: `Étape ${i + 1}` });
    s.addShape(pres.shapes.OVAL, { x: x + 0.35, y: y + 0.35, w: 0.75, h: 0.75, fill: { color: C.accent3 }, line: { type: "none" } });
    s.addText(String(i + 1), { x: x + 0.35, y: y + 0.35, w: 0.75, h: 0.75, fontSize: 24, bold: true, color: C.text2, align: "center", valign: "middle", margin: 0, isTextBox: true });
    s.addText([{ text: t, options: { bold: true, fontSize: 20, color: C.background1, breakLine: true } }, { text: d, options: { fontSize: 15, color: C.background2 } }],
      { x: x + 0.35, y: y + 1.2, w: cw - 0.7, h: 1.05, valign: "top", margin: 0, isTextBox: true });
  });
  s.addNotes("Proposition : vous parcourez la maquette dans le navigateur cette semaine, puis nous fixons ensemble les réponses aux questions ouvertes.");
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("OK", OUT);
})();

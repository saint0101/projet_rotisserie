/* Utilitaires et couche de données de la maquette.
 * Chargé avant include.js (qui démarre Alpine).
 * Dans Django : TR.computeTotal ⇢ orders/services/pricing.py (même règle, T-18),
 * TR.load ⇢ sélecteurs + API ; l'état « localStorage » ⇢ base de données.
 */
window.TR = (() => {
  const root = document.querySelector('meta[name="root"]')?.content ?? "";
  const NS = "tr-maquette:";
  const MIN = 60000;

  /* ---------- Stockage local (toujours protégé) ---------- */
  const ls = {
    get(k, d = null) {
      try { const v = localStorage.getItem(NS + k); return v === null ? d : JSON.parse(v); } catch { return d; }
    },
    set(k, v) { try { localStorage.setItem(NS + k, JSON.stringify(v)); } catch { /* navigation privée */ } },
    del(k) { try { localStorage.removeItem(NS + k); } catch { /* */ } },
    clear() { try { Object.keys(localStorage).filter((k) => k.startsWith(NS)).forEach((k) => localStorage.removeItem(k)); } catch { /* */ } },
  };

  /* ---------- Formats ---------- */
  const fcfa = (n) => `${Math.round(n || 0).toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ")} FCFA`;
  const tel = (s) => String(s || "").replace(/\D/g, "").replace(/(\d{2})(?=\d)/g, "$1 ");
  const hhmm = (d) => new Date(d).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", hour12: false });
  const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  const depuis = (ts) => {
    const m = Math.max(0, Math.floor((Date.now() - ts) / MIN));
    return m < 1 ? "à l'instant" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`;
  };

  /* ---------- Contraste WCAG ---------- */
  function contrast(a, b) {
    const lum = (hex) => {
      const c = hex.replace("#", "").match(/../g).map((x) => parseInt(x, 16) / 255)
        .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
      return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
    };
    const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
    return (x + 0.05) / (y + 0.05);
  }

  async function json(path) {
    const r = await fetch(root + path);
    if (!r.ok) throw new Error(`${path} : ${r.status}`);
    return r.json();
  }

  /* ---------- Libellés canal / statut ---------- */
  const CH = {
    telephone: { label: "Téléphone", icon: "phone" },
    whatsapp: { label: "WhatsApp", icon: "message-circle" },
    yango: { label: "Yango Food", icon: "bike" },
    glovo: { label: "Glovo", icon: "shopping-bag" },
    comptoir: { label: "Comptoir", icon: "store" },
  };
  const ST = {
    brouillon: { label: "Brouillon", icon: "pencil-line", group: "En cours" },
    validee: { label: "Nouvelle", icon: "inbox", group: "En cours" },
    en_preparation: { label: "En préparation", icon: "flame", group: "En cours" },
    prete: { label: "Prête", icon: "bell-ring", group: "Prête" },
    partie: { label: "Partie", icon: "bike", group: "Prête" },
    livree: { label: "Livrée", icon: "circle-check", group: "Livrée" },
    echec: { label: "Échec", icon: "triangle-alert", group: "Échec" },
    annulee: { label: "Annulée", icon: "circle-x", group: "Annulée" },
  };
  const PAY_ST = { a_payer: "À payer", paye: "Payé", rembourse: "Remboursé" };
  const ch = (k) => ({ ...(CH[k] || { label: "—", icon: "circle-help" }), solid: `bg-ch-${k}-solid text-ch-${k}-on`, soft: `bg-ch-${k}-soft text-ch-${k}-ink` });
  const st = (k) => ({ ...(ST[k] || { label: k, icon: "circle-help" }), solid: `bg-st-${k}-solid text-st-${k}-on`, soft: `bg-st-${k}-soft text-st-${k}-ink` });
  const isPlatform = (canal) => canal === "yango" || canal === "glovo";

  /* ---------- Prix et total (T-11, T-18, RG-04) ---------- */
  const tarif = (canal) => (isPlatform(canal) ? canal : "direct");
  function unitPrice(prod, canal, opts = {}) {
    let p = prod.prix[tarif(canal)];
    for (const o of prod.options || []) {
      const c = o.choix.find((x) => x.id === (opts[o.id] ?? o.defaut));
      if (c) p += c.prix;
    }
    return p;
  }
  function optionsLabel(prod, opts = {}) {
    return (prod.options || []).map((o) => [o, o.choix.find((x) => x.id === (opts[o.id] ?? o.defaut))])
      .filter(([o, c]) => c && c.id !== "normal" && !(o.id === "accomp" && c.id === "sans")).map(([, c]) => c.label).join(" · ");
  }
  /** Fonction pure : articles + frais de zone − remise ; livraison offerte au-delà du seuil. */
  function computeTotal({ lignes = [], canal, mode, zone, remise = 0 }, params) {
    const articles = lignes.reduce((s, l) => s + l.prix * l.qte, 0);
    const livraison = mode === "livraison" && !isPlatform(canal) && canal !== "comptoir";
    const fraisZone = livraison && zone ? zone.frais : 0;
    const offerte = livraison && fraisZone > 0 && articles >= params.seuil_livraison_offerte;
    const frais = offerte ? 0 : fraisZone;
    const r = Math.min(remise || 0, articles + frais);
    return { articles, fraisZone, frais, offerte, livraison, remise: r, total: articles + frais - r, reste: Math.max(0, params.seuil_livraison_offerte - articles) };
  }

  /* ---------- Données (chargées une fois par page) ---------- */
  let loading = null;
  function anchor() {
    // Les heures fictives sont relatives à une « ancre » : la démo reste cohérente pendant 3 h.
    let a = ls.get("anchor");
    if (!a || Date.now() - a > 3 * 60 * MIN) {
      const keep = ls.get("user");
      ls.clear();
      if (keep) ls.set("user", keep);
      a = Date.now();
      ls.set("anchor", a);
    }
    return a;
  }
  function load() {
    return (loading ??= (async () => {
      const [params, cat, clients, users, base, stats] = await Promise.all([
        json("data/params.json"), json("data/produits.json"), json("data/clients.json"),
        json("data/utilisateurs.json"), json("data/commandes.json"), json("data/stats.json"),
      ]);
      const a = anchor();
      Object.assign(params, ls.get("params_patch", {}));      // écran 23 : s'applique aux nouvelles commandes
      const zones = Object.fromEntries(params.zones.map((z) => [z.id, z]));
      const pp = ls.get("produits_patch", {});                 // écran 21 : prix, nom, catégorie
      cat.produits.forEach((p) => Object.assign(p, pp[p.id] || {}));
      cat.produits.push(...ls.get("produits_new", []));
      const up = ls.get("users_patch", {});                    // écran 24
      users.forEach((u) => Object.assign(u, up[u.id] || {}));
      users.push(...ls.get("users_new", []));
      const epuises = ls.get("epuises");
      if (epuises) cat.produits.forEach((p) => (p.epuise = epuises.includes(p.id)));
      const produits = Object.fromEntries(cat.produits.map((p) => [p.id, p]));
      const norm = (o) => ({
        ...o,
        events: o.events.map((e) => ({ ...e, ts: e.ts ?? a - e.min_ago * MIN })),
        heure_plateforme: o.heure_plateforme ?? (o.heure_plateforme_min_ago != null ? hhmm(a - o.heure_plateforme_min_ago * MIN) : null),
      });
      const patches = ls.get("patches", {});
      const orders = [...base, ...ls.get("orders", [])].map(norm).map((o) => ({ ...o, ...(patches[o.id] || {}) }));
      const at = (x) => ({ ...x, ts: x.ts ?? a - x.min_ago * MIN });
      stats.depots = stats.depots.map(at);
      Object.values(stats.clotures).forEach((c) => Object.assign(c, at(c)));
      return { params, categories: cat.categories, produitsList: cat.produits, produits, clients, users, zones, orders, stats };
    })());
  }

  /* ---------- Commandes ---------- */
  const evTs = (o, s) => [...o.events].reverse().find((e) => e.statut === s)?.ts;
  const sinceValidation = (o) => evTs(o, "validee") ?? o.events[0]?.ts ?? Date.now();
  function orderTotal(o, d) {
    return computeTotal({ lignes: o.lignes, canal: o.canal, mode: o.mode, zone: d.zones[o.zone], remise: o.remise }, d.params);
  }
  function nextId(d) {
    return String(Math.max(...d.orders.map((o) => +o.id)) + 1).padStart(3, "0");
  }
  function saveOrder(o, d) {
    const list = ls.get("orders", []);
    list.push(o);
    ls.set("orders", list);
    d?.orders.push(o);
  }
  /** Modifie une commande (statut, paiement, FNE…) ; les événements sont ajoutés, jamais modifiés. */
  function patchOrder(o, patch) {
    Object.assign(o, patch);
    const all = ls.get("patches", {});
    all[o.id] = { ...(all[o.id] || {}), ...patch };
    ls.set("patches", all);
  }
  function setStatus(o, statut, extra = {}) {
    const u = currentUser();
    const events = [...o.events, { statut, ts: Date.now(), auteur: u.nom, poste: u.poste, ...extra }];
    patchOrder(o, { statut, events });
  }
  /** Relit l'état partagé (autre onglet : opérateur ↔ cuisine). Simule le WebSocket du lot 1 (T-22, T-27).
   *  Retourne { nouvelles: [...], changees: [[commande, ancienStatut], ...] } */
  function refresh(d) {
    const nouvelles = [], changees = [];
    for (const raw of ls.get("orders", [])) {
      if (!d.orders.some((o) => o.id === raw.id)) { d.orders.push(raw); nouvelles.push(raw); }
    }
    const patches = ls.get("patches", {});
    for (const o of d.orders) {
      const p = patches[o.id];
      if (!p) continue;
      const before = o.statut;
      Object.assign(o, p);
      if (p.statut && p.statut !== before && !nouvelles.includes(o)) changees.push([o, before]);
    }
    const ep = ls.get("epuises");
    if (ep) d.produitsList.forEach((p) => (p.epuise = ep.includes(p.id)));
    return { nouvelles, changees };
  }
  /** Numéro de justificatif continu, sans trou (T-43, RG-09) */
  function nextReceiptNo(d) {
    return Math.max(0, ...d.orders.map((o) => o.recu_no || 0)) + 1;
  }

  /* ---------- Livreur : montant à encaisser, caisse (T-34, T-36, RG-07) ---------- */
  const aEncaisser = (o, d) => (o.paiement.statut === "paye" || isPlatform(o.canal) ? 0 : orderTotal(o, d).total);
  /** Caisse d'un livreur : espèces encaissées − dépôts déjà faits = espèces attendues à la clôture. */
  function caisseLivreur(d, nom) {
    const encaissements = d.orders
      .filter((o) => o.livreur === nom && o.mode === "livraison" && o.paiement.statut === "paye" && o.paiement.moyen === "especes")
      .map((o) => ({ o, montant: orderTotal(o, d).total, ts: evTs(o, "livree") ?? Date.now() }))
      .sort((a, b) => a.ts - b.ts);
    const depots = [...(d.stats?.depots || []), ...ls.get("depots", [])].filter((r) => r.livreur === nom);
    const encaisse = encaissements.reduce((s, x) => s + x.montant, 0);
    const depose = depots.reduce((s, x) => s + x.montant, 0);
    const cloture = clotures(d)[nom] || null;
    return { encaissements, depots, encaisse, depose, attendu: encaisse - depose, plafond: +(q("plafond") || d.params.plafond_especes_livreur), cloture };
  }
  /** Clôtures de caisse : données de démo + clôtures faites dans la maquette (écrans 17 et 26). */
  const clotures = (d) => ({ ...(d.stats?.clotures || {}), ...ls.get("clotures", {}) });
  /** Départ possible : payé, ou espèces autorisées sous le plafond par commande (RG-07). */
  const peutPartir = (o, d) => o.paiement.statut === "paye" || isPlatform(o.canal) || orderTotal(o, d).total <= d.params.plafond_especes_commande;
  const mapsUrl = (o) => `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${o.quartier}, ${o.repere}, Abidjan`)}`;

  /** Vignette de produit (en attendant les photos) : couleur par catégorie */
  const art = (cat) => ({ poulets: "bg-secondary-100 text-secondary-800", menus: "bg-accent-100 text-accent-800", accomp: "bg-neutral-100 text-neutral-700",
    sauces: "bg-danger-50 text-danger-700", boissons: "bg-info-50 text-info-700" }[cat] || "bg-neutral-100 text-neutral-700");

  /* ---------- Journal d'audit (EF-55) : ajout seul, jamais de modification ---------- */
  function audit(action, objet, avant, apres) {
    const u = location.pathname.includes("/gerant/") ? { nom: "Akissi Bamba", poste: "Bureau" } : location.pathname.includes("/livreur/") ? { nom: livreur().nom, poste: "Mobile" } : currentUser();
    ls.set("audit", [...ls.get("audit", []), { ts: Date.now(), auteur: u.nom, poste: u.poste, action, objet, avant, apres }]);
  }

  /* ---------- KPI du jour (CDC §6.1, KPI-01 à KPI-15) ---------- */
  const quantile = (xs, q) => {
    if (!xs.length) return null;
    const a = [...xs].sort((x, y) => x - y), i = (a.length - 1) * q, lo = Math.floor(i);
    return a[lo] + (a[Math.ceil(i)] - a[lo]) * (i - lo);
  };
  const dureeMin = (o, a, b) => { const x = evTs(o, a), y = evTs(o, b); return x != null && y != null ? (y - x) / MIN : null; };
  function kpis(d) {
    const valides = d.orders.filter((o) => o.statut !== "brouillon");
    const livrees = d.orders.filter((o) => o.statut === "livree");
    const ca = livrees.reduce((s, o) => s + orderTotal(o, d).total, 0);
    const par_canal = Object.fromEntries(Object.keys(CH).map((k) => [k, livrees.filter((o) => o.canal === k).length]));
    const ca_canal = Object.fromEntries(Object.keys(CH).map((k) => [k, livrees.filter((o) => o.canal === k).reduce((s, o) => s + orderTotal(o, d).total, 0)]));
    const qte = {};
    livrees.forEach((o) => o.lignes.forEach((l) => (qte[l.produit_id] = (qte[l.produit_id] || 0) + l.qte)));
    const classement = d.produitsList.filter((p) => p.actif !== false).map((p) => [p.id, qte[p.id] || 0]).sort((a, b) => b[1] - a[1]);
    const react = valides.map((o) => dureeMin(o, "validee", "en_preparation")).filter((x) => x != null);
    const prep = valides.map((o) => dureeMin(o, "en_preparation", "prete")).filter((x) => x != null);
    const liv = livrees.map((o) => dureeMin(o, "validee", "livree")).filter((x) => x != null);
    const saisie = valides.filter((o) => !o.ressaisie && !isPlatform(o.canal)).map((o) => o.duree_saisie_s).filter(Boolean);
    // KPI-10 : t_saisie − t_plateforme
    const ressaisie = valides.filter((o) => isPlatform(o.canal) && o.heure_plateforme_min_ago != null && o.events[0].min_ago != null)
      .map((o) => o.heure_plateforme_min_ago - o.events[0].min_ago);
    // KPI-11 : délai annoncé = attente + préparation standard + trajet de la zone (RG-05), marge 5 min
    const annonces = livrees.filter((o) => o.mode === "livraison").map((o) => {
      const annonce = d.params.preparation_standard_min + (d.zones[o.zone]?.trajet_min || 20) + 5;
      return dureeMin(o, "validee", "livree") <= annonce;
    });
    const especes = livrees.filter((o) => o.paiement.moyen === "especes").reduce((s, o) => s + orderTotal(o, d).total, 0);
    const annulees = valides.filter((o) => o.statut === "annulee");
    const departs = d.orders.filter((o) => evTs(o, "partie"));
    const echecs = d.orders.filter((o) => o.statut === "echec");
    const livreurs = d.users.filter((u) => u.role === "LIVREUR").map((u) => {
      const mine = d.orders.filter((o) => o.livreur === u.nom && evTs(o, "partie"));
      return { nom: u.nom, couleur: u.couleur, courses: mine.filter((o) => o.statut === "livree").length, echecs: mine.filter((o) => o.statut === "echec").length,
        trajet: quantile(mine.map((o) => dureeMin(o, "partie", "livree")).filter((x) => x != null), 0.5), especes: caisseLivreur(d, u.nom).encaisse };
    });
    // KPI-05 : commandes par tranche de 15 min (heure de validation)
    const slot = 15 * MIN, now = Date.now(), start = Math.floor((now - 14 * slot) / slot) * slot + slot;
    const tranches = Array.from({ length: 14 }, (_, i) => {
      const t0 = start + i * slot;
      return { t: t0, n: valides.filter((o) => { const v = sinceValidation(o); return v >= t0 && v < t0 + slot; }).length };
    });
    return {
      ca, livrees: livrees.length, par_canal, ca_canal, panier: livrees.length ? ca / livrees.length : 0,
      top: classement.slice(0, 5), flop: classement.slice(-5).reverse(), tranches,
      reactivite_med: quantile(react, 0.5), reactivite_p90: quantile(react, 0.9), prep_med: quantile(prep, 0.5),
      livraison_med: quantile(liv, 0.5), livraison_p90: quantile(liv, 0.9),
      saisie_med: quantile(saisie, 0.5), saisie_35: saisie.length ? saisie.filter((x) => x <= 35).length / saisie.length : 0,
      ressaisie_med: quantile(ressaisie, 0.5), fiabilite: annonces.length ? annonces.filter(Boolean).length / annonces.length : null,
      especes: ca ? especes / ca : 0, annulation: valides.length ? annulees.length / valides.length : 0,
      annul_motifs: annulees.map((o) => [...o.events].reverse().find((e) => e.statut === "annulee")?.motif || "—"),
      echec: departs.length ? echecs.length / departs.length : 0, nb_echecs: echecs.length, nb_departs: departs.length, livreurs,
    };
  }

  /* ---------- Session simulée ---------- */
  const DEFAULT_USER = { id: "awa", nom: "Awa Koné", role: "OPERATEUR", role_label: "Opératrice", poste: "Caisse 1", couleur: "#B04B0E" };
  const currentUser = () => ls.get("user", DEFAULT_USER);
  const LIVREUR_DEMO = { id: "yacouba", nom: "Yacouba Sylla", role: "LIVREUR", role_label: "Livreur", poste: "Moto 1", couleur: "#14804A" };
  const livreur = () => (currentUser().role === "LIVREUR" ? currentUser() : LIVREUR_DEMO);
  const initials = (nom) => nom.split(/\s+/).map((x) => x[0]).slice(0, 2).join("").toUpperCase();

  /* ---------- Son « Prête » ---------- */
  let audio;
  function ding() {
    try { audio ??= new Audio(root + "assets/sounds/prete.wav"); audio.currentTime = 0; audio.play().catch(() => {}); } catch { /* */ }
  }

  /* ---------- Paramètres d'URL (états de démo : ?etat=vide|chargement|erreur) ---------- */
  const q = (k) => new URLSearchParams(location.search).get(k);

  return {
    root, url: (p) => root + p, icon: (n) => `${root}assets/icons/sprite.svg#${n}`,
    ls, fcfa, tel, hhmm, mmss, depuis, contrast, json, q,
    CH, ST, PAY_ST, ch, st, isPlatform,
    unitPrice, optionsLabel, computeTotal, load, evTs, sinceValidation, orderTotal, nextId, saveOrder, patchOrder, setStatus, nextReceiptNo, refresh,
    aEncaisser, caisseLivreur, clotures, peutPartir, mapsUrl, audit, kpis, quantile, art,
    currentUser, livreur, initials, ding, MIN,
  };
})();

document.addEventListener("alpine:init", () => {
  /* Toasts : $store.toasts.push('Envoyée en cuisine', 'success') */
  Alpine.store("toasts", {
    items: [],
    push(text, kind = "success", ms = 3500, link = null) {
      const id = Date.now() + Math.random();
      this.items.push({ id, text, kind, link });
      setTimeout(() => (this.items = this.items.filter((t) => t.id !== id)), ms);
    },
  });

  /* Horloge partagée : rafraîchit les délais écoulés, seuil d'alerte (T-29) */
  Alpine.store("clock", {
    now: Date.now(), flash: null, alerteMin: 10,
    init() { setInterval(() => (this.now = Date.now()), 15000); },
    late(o) {
      return (o.statut === "validee" || o.statut === "en_preparation") && this.now - TR.sinceValidation(o) >= this.alerteMin * TR.MIN;
    },
  });

  /* Réseau : réel (navigator.onLine) + simulation pour la démo (T-24) */
  Alpine.store("net", {
    simOffline: TR.ls.get("offline", false),
    real: navigator.onLine,
    get online() { return this.real && !this.simOffline; },
    toggle() { this.simOffline = !this.simOffline; TR.ls.set("offline", this.simOffline); },
    init() {
      addEventListener("online", () => (this.real = true));
      addEventListener("offline", () => (this.real = false));
    },
  });

  /* Pavé PIN réutilisable : x-data="pinpad({ length: 4, onComplete(pin) {...} })" */
  Alpine.data("pinpad", (opts = {}) => ({
    length: opts.length || 4,
    pin: "",
    shake: false,
    press(d) {
      if (this.pin.length >= this.length) return;
      this.pin += d;
      if (this.pin.length === this.length) setTimeout(() => opts.onComplete?.call(this, this.pin), 120);
    },
    back() { this.pin = this.pin.slice(0, -1); },
    clear() { this.pin = ""; },
    fail() { this.shake = true; setTimeout(() => { this.shake = false; this.pin = ""; }, 400); },
  }));
});

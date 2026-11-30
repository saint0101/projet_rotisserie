#!/usr/bin/env python3
"""Génère les données fictives de la maquette (data/*.json). Réaliste et ivoirien.
Les heures des commandes sont stockées en « minutes avant maintenant » (min_ago)
pour que la démo soit toujours fraîche, quelle que soit l'heure de présentation."""
import json
from pathlib import Path
D = Path(__file__).resolve().parent.parent / "data"

def dump(name, obj):
    (D / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

# ---------------- Paramètres métier (T-05) ----------------
params = {
    "seuil_livraison_offerte": 15000,
    "alerte_cuisine_min": 10,
    "preparation_standard_min": 15,
    "plafond_especes_livreur": 50000,
    "plafond_especes_commande": 30000,
    "horaires": [{"jour": j, "ouvert": True, "debut": "10:30", "fin": "22:30"} for j in ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi"]] + [{"jour": "Dimanche", "ouvert": True, "debut": "12:00", "fin": "22:00"}],
    "messages_types": [
        {"id": "recu", "titre": "Envoi du justificatif", "texte": "Bonjour {client}, merci pour votre commande #{numero} chez Tasty Roasty ({total}). Votre justificatif : {lien}"},
        {"id": "depart", "titre": "Commande en route", "texte": "Bonjour {client}, votre commande #{numero} est partie. Livraison prévue vers {heure}."},
        {"id": "menu", "titre": "Menu et zones", "texte": "Bonjour ! Notre carte : {lien_menu}. Nous livrons Cocody, Riviera, Angré, Marcory, Plateau, Treichville, Yopougon. Livraison offerte dès {seuil}."},
        {"id": "ferme", "titre": "Hors horaires", "texte": "Bonjour, nous sommes fermés. Nous ouvrons à {ouverture}. À tout à l'heure !"},
    ],
    "motifs_echec": [{"id": "injoignable", "label": "Client injoignable", "icon": "phone-off"}, {"id": "adresse", "label": "Adresse introuvable", "icon": "map-pin-off"}, {"id": "refus", "label": "Refus du client", "icon": "thumbs-down"}, {"id": "autre", "label": "Autre", "icon": "circle-help"}],
    "pin_gerant_demo": "0000",
    "pin_demo": "1234",
    "zones": [
        {"id": "cocody", "nom": "Cocody", "frais": 1000, "trajet_min": 15},
        {"id": "riviera", "nom": "Riviera", "frais": 1000, "trajet_min": 15},
        {"id": "angre", "nom": "Angré", "frais": 1500, "trajet_min": 20},
        {"id": "plateau", "nom": "Plateau", "frais": 1500, "trajet_min": 20},
        {"id": "marcory", "nom": "Marcory", "frais": 1500, "trajet_min": 25},
        {"id": "treichville", "nom": "Treichville", "frais": 1500, "trajet_min": 25},
        {"id": "koumassi", "nom": "Koumassi", "frais": 2000, "trajet_min": 30},
        {"id": "yopougon", "nom": "Yopougon", "frais": 2000, "trajet_min": 35},
        {"id": "abobo", "nom": "Abobo", "frais": 2500, "trajet_min": 40},
    ],
    "motifs_remise": ["Client fidèle", "Retard", "Erreur de commande", "Geste commercial", "Autre"],
    "motifs_annulation": ["Client a annulé", "Doublon", "Produit épuisé", "Adresse hors zone", "Autre"],
    "moyens_paiement": [
        {"id": "wave", "label": "Wave", "icon": "smartphone", "ref": True},
        {"id": "orange_money", "label": "Orange Money", "icon": "smartphone", "ref": True},
        {"id": "mtn_momo", "label": "MTN MoMo", "icon": "smartphone", "ref": True},
        {"id": "moov", "label": "Moov Money", "icon": "smartphone", "ref": True},
        {"id": "carte", "label": "Carte", "icon": "credit-card", "ref": True},
        {"id": "especes", "label": "Espèces", "icon": "banknote", "ref": False},
        {"id": "plateforme", "label": "Plateforme", "icon": "store", "ref": False},
    ],
    "entreprise": {
        "nom": "Tasty Roasty", "raison_sociale": "LA RÔTISSERIE SARL",
        "adresse": "Riviera 2, Abidjan, Côte d'Ivoire", "telephone": "27 22 00 00 00",
        "rccm": "CI-ABJ-2026-B-00000", "ncc": "0000000 X",
    },
}

# ---------------- Catalogue (T-09 à T-11) ----------------
OPT_POULET = [
    {"id": "accomp", "label": "Accompagnement", "choix": [
        {"id": "sans", "label": "Sans accomp.", "prix": 0}, {"id": "attieke", "label": "Attiéké", "prix": 500},
        {"id": "alloco", "label": "Alloco", "prix": 1000}, {"id": "frites", "label": "Frites", "prix": 1000}], "defaut": "sans"},
    {"id": "sauce", "label": "Sauce", "choix": [
        {"id": "piment", "label": "Piment", "prix": 0}, {"id": "moutarde", "label": "Moutarde-oignon", "prix": 0},
        {"id": "sans", "label": "Sans sauce", "prix": 0}], "defaut": "piment"},
    {"id": "cuisson", "label": "Cuisson", "choix": [
        {"id": "normal", "label": "Normale", "prix": 0}, {"id": "grille", "label": "Bien grillé", "prix": 0}], "defaut": "normal"},
]
OPT_MENU = [{"id": "boisson", "label": "Boisson", "choix": [
    {"id": "bissap", "label": "Bissap", "prix": 0}, {"id": "gingembre", "label": "Gingembre", "prix": 0},
    {"id": "coca", "label": "Coca-Cola", "prix": 0}, {"id": "eau", "label": "Eau", "prix": 0}], "defaut": "bissap"}]

def p(id, nom, cat, direct, plat=None, options=None, epuise=False, court=None):
    plat = plat or round(direct * 1.15 / 100) * 100
    return {"id": id, "nom": nom, "court": court or nom, "categorie": cat,
            "prix": {"direct": direct, "yango": plat, "glovo": plat},
            "options": options or [], "epuise": epuise, "actif": True}

produits = {
    "categories": [
        {"id": "poulets", "label": "Poulets", "icon": "flame"},
        {"id": "menus", "label": "Menus", "icon": "utensils"},
        {"id": "accomp", "label": "Garnitures", "icon": "package"},
        {"id": "sauces", "label": "Sauces", "icon": "tag"},
        {"id": "boissons", "label": "Boissons", "icon": "shopping-bag"},
    ],
    "produits": [
        p("poulet-entier", "Poulet entier braisé", "poulets", 6500, 7500, OPT_POULET, court="Poulet entier"),
        p("demi-poulet", "Demi-poulet braisé", "poulets", 3500, 4000, OPT_POULET, court="Demi-poulet"),
        p("quart-poulet", "Quart de poulet", "poulets", 2000, 2500, OPT_POULET, court="Quart"),
        p("brochettes", "Brochettes de poulet (×4)", "poulets", 2500, 3000, OPT_POULET[1:], court="Brochettes ×4"),
        p("ailes", "Ailes de poulet (×6)", "poulets", 3000, 3500, OPT_POULET[1:], epuise=True, court="Ailes ×6"),
        p("menu-solo", "Menu Solo (quart + attiéké + boisson)", "menus", 3000, 3500, OPT_MENU, court="Menu Solo"),
        p("menu-duo", "Menu Duo (demi + 2 accomp. + 2 boissons)", "menus", 6000, 7000, OPT_MENU, court="Menu Duo"),
        p("menu-famille", "Menu Famille (entier + 2 alloco + 1,5 L)", "menus", 9500, 11000, court="Menu Famille"),
        p("attieke", "Attiéké", "accomp", 500, 600),
        p("alloco", "Alloco", "accomp", 1000, 1200),
        p("frites", "Frites", "accomp", 1000, 1200),
        p("riz", "Riz blanc", "accomp", 500, 600),
        p("salade", "Salade composée", "accomp", 1000, 1200, court="Salade"),
        p("sauce-piment", "Sauce piment", "sauces", 200, 300, court="Piment"),
        p("sauce-moutarde", "Moutarde-oignon", "sauces", 300, 400),
        p("mayonnaise", "Mayonnaise", "sauces", 200, 300),
        p("bissap", "Bissap 50 cl", "boissons", 500, 600, court="Bissap"),
        p("gingembre", "Gingembre 50 cl", "boissons", 500, 600, court="Gingembre"),
        p("coca", "Coca-Cola 33 cl", "boissons", 600, 700, court="Coca-Cola"),
        p("fanta", "Fanta 33 cl", "boissons", 600, 700, court="Fanta"),
        p("eau", "Eau minérale 1,5 L", "boissons", 600, 700, court="Eau 1,5 L"),
    ],
}

# ---------------- Clients (T-13 à T-15) ----------------
clients = [
    {"id": 1, "nom": "Aya Kouassi", "telephones": ["0707123456"], "zone": "riviera", "quartier": "Riviera 3", "repere": "Près de la pharmacie Sainte-Famille, portail vert", "nb_commandes": 23, "consentement": "2026-11-02", "derniere": {"jours": 3, "resume": "1 Poulet entier · 2 Attiéké · 1 Bissap", "lignes": [["poulet-entier", 1, {"accomp": "attieke", "sauce": "piment", "cuisson": "normal"}], ["attieke", 1, {}], ["bissap", 1, {}]]}},
    {"id": 2, "nom": "Koffi Yao", "telephones": ["0545678912"], "zone": "angre", "quartier": "Angré 8e tranche", "repere": "Derrière la station Total, immeuble jaune", "nb_commandes": 9, "consentement": "2026-11-05", "derniere": {"jours": 6, "resume": "2 Demi-poulets · 2 Alloco", "lignes": [["demi-poulet", 2, {"accomp": "alloco", "sauce": "piment", "cuisson": "grille"}]]}},
    {"id": 3, "nom": "Mariam Traoré", "telephones": ["0102345678", "0749001122"], "zone": "marcory", "quartier": "Marcory Zone 4", "repere": "Rue du Dr Blanchard, immeuble bleu, 2e étage", "nb_commandes": 15, "consentement": "2026-10-28", "derniere": {"jours": 1, "resume": "1 Menu Famille", "lignes": [["menu-famille", 1, {}]]}},
    {"id": 4, "nom": "Jean-Marc Kouadio", "telephones": ["0778901234"], "zone": "cocody", "quartier": "Cocody Danga", "repere": "En face de l'école Sainte-Marie", "nb_commandes": 4, "consentement": None, "derniere": {"jours": 12, "resume": "1 Quart · 1 Frites · 1 Coca-Cola", "lignes": [["quart-poulet", 1, {"accomp": "frites", "sauce": "moutarde", "cuisson": "normal"}], ["coca", 1, {}]]}},
    {"id": 5, "nom": "Fatou Diallo", "telephones": ["0556781234"], "zone": "yopougon", "quartier": "Yopougon Selmer", "repere": "Carrefour Siporex, boutique Chez Ali", "nb_commandes": 7, "consentement": "2026-11-10", "derniere": {"jours": 4, "resume": "2 Menus Solo", "lignes": [["menu-solo", 2, {"boisson": "gingembre"}]]}},
    {"id": 6, "nom": "Serge N'Guessan", "telephones": ["0123456789"], "zone": "plateau", "quartier": "Plateau", "repere": "Tour B, cité administrative, accueil", "nb_commandes": 31, "consentement": "2026-09-30", "derniere": {"jours": 0, "resume": "1 Demi-poulet · 1 Riz · 1 Eau", "lignes": [["demi-poulet", 1, {"accomp": "sans", "sauce": "piment", "cuisson": "normal"}], ["riz", 1, {}], ["eau", 1, {}]]}},
    {"id": 7, "nom": "Adjoua Konan", "telephones": ["0709876543"], "zone": "angre", "quartier": "Angré Château", "repere": "Villa 112, à côté de la mosquée", "nb_commandes": 2, "consentement": "2026-11-20", "derniere": {"jours": 9, "resume": "1 Poulet entier · 2 Alloco", "lignes": [["poulet-entier", 1, {"accomp": "alloco", "sauce": "piment", "cuisson": "grille"}], ["alloco", 1, {}]]}},
    {"id": 8, "nom": "Ibrahim Ouattara", "telephones": ["0587654321"], "zone": "treichville", "quartier": "Treichville Avenue 16", "repere": "Au-dessus de la quincaillerie Bamba", "nb_commandes": 11, "consentement": "2026-10-15", "derniere": {"jours": 2, "resume": "3 Brochettes ×4 · 3 Attiéké", "lignes": [["brochettes", 3, {"sauce": "piment"}], ["attieke", 3, {}]]}},
]

# ---------------- Utilisateurs (T-04) ----------------
users = [
    {"id": "awa", "nom": "Awa Koné", "role": "OPERATEUR", "role_label": "Opératrice", "poste": "Caisse 1", "couleur": "#B04B0E"},
    {"id": "brice", "nom": "Brice Aka", "role": "OPERATEUR", "role_label": "Opérateur", "poste": "Caisse 2", "couleur": "#1D5FA8"},
    {"id": "moussa", "nom": "Moussa Coulibaly", "role": "CUISINE", "role_label": "Chef cuisine", "poste": "Cuisine", "couleur": "#842719"},
    {"id": "yacouba", "nom": "Yacouba Sylla", "role": "LIVREUR", "role_label": "Livreur", "poste": "Moto 1", "couleur": "#14804A"},
    {"id": "didier", "nom": "Didier Kouamé", "role": "LIVREUR", "role_label": "Livreur", "poste": "Moto 2", "couleur": "#6A3FB5", "verrouille": True},
    {"id": "akissi", "nom": "Akissi Bamba", "role": "GERANT", "role_label": "Gérante", "poste": "Bureau", "couleur": "#3B2F28"},
]

# ---------------- Commandes du jour (T-16 à T-31) ----------------
C = {c["id"]: c for c in clients}
Z = {z["id"]: z for z in params["zones"]}
PR = {x["id"]: x for x in produits["produits"]}

def ligne(pid, qte, opts=None, canal="telephone", note=""):
    prod = PR[pid]; tarif = canal if canal in ("yango", "glovo") else "direct"
    prix = prod["prix"][tarif]; labels = []
    for o in prod["options"]:
        ch = next(c for c in o["choix"] if c["id"] == (opts or {}).get(o["id"], o["defaut"]))
        prix += ch["prix"]
        if ch["id"] != "normal" and not (o["id"] == "accomp" and ch["id"] == "sans"): labels.append(ch["label"])
    return {"produit_id": pid, "nom": prod["court"], "qte": qte, "prix": prix, "options": opts or {}, "options_label": " · ".join(labels), "note": note}

SAISIE = [28, 34, 31, 47, 26, 52, 30, 33, 38, 29, 41, 27, 36, 31, 25, 44, 32, 30]
STEPS = ["brouillon", "validee", "en_preparation", "prete", "partie", "livree"]
def cmd(num, canal, statut, ago, client=None, lignes=(), mode="livraison", pay=None, ref=None, note="", remise=0, motif=None, livreur=None, ressaisie=False, fne=None, echec=None, annul=None, recu=None, nom=None):
    c = C.get(client) if client else None
    ev = []; t = ago
    gaps = {"brouillon": 1, "validee": 2, "en_preparation": 9, "prete": 4, "partie": 18}
    path = STEPS[: STEPS.index(statut) + 1] if statut in STEPS else STEPS[:2] + (["en_preparation"] if annul == "late" else [])
    for s in path:
        ev.append({"statut": s, "min_ago": t, "auteur": {"brouillon": "Awa Koné", "validee": "Awa Koné", "en_preparation": "Moussa Coulibaly", "prete": "Moussa Coulibaly", "partie": livreur or "Yacouba Sylla", "livree": livreur or "Yacouba Sylla"}[s], "poste": {"brouillon": "Caisse 1", "validee": "Caisse 1", "en_preparation": "Cuisine", "prete": "Cuisine", "partie": "Mobile", "livree": "Mobile"}[s]})
        t -= gaps.get(s, 0)
        if t < 0: t = 0
    if statut == "echec": ev.append({"statut": "echec", "min_ago": max(0, t - 2), "auteur": livreur or "Yacouba Sylla", "poste": "Mobile", "motif": echec})
    if statut == "annulee": ev.append({"statut": "annulee", "min_ago": max(0, t - 1), "auteur": "Akissi Bamba" if annul == "late" else "Awa Koné", "poste": "Caisse 1", "motif": "Client a annulé"})
    zone = Z[c["zone"]] if c and mode == "livraison" else None
    return {
        "id": f"{num:03d}", "canal": canal, "statut": statut, "mode": mode,
        "client_id": client, "client_nom": (c["nom"] if c else nom), "telephone": (c["telephones"][0] if c else None),
        "quartier": c["quartier"] if c and mode == "livraison" else None, "repere": c["repere"] if c and mode == "livraison" else None,
        "zone": zone["id"] if zone else None,
        "lignes": [ligne(*l[:3], canal=canal, note=(l[3] if len(l) > 3 else "")) for l in lignes],
        "note": note, "remise": remise, "motif_remise": motif,
        "ref_plateforme": ref[0] if ref else None, "heure_plateforme_min_ago": ref[1] if ref else None,
        "paiement": pay or {"moyen": None, "statut": "a_payer", "ref": None},
        "livreur": livreur, "ressaisie": ressaisie, "fne": fne, "recu_no": recu, "events": ev, "duree_saisie_s": SAISIE[(num - 31) % len(SAISIE)],
    }

PAYE = lambda m, r=None: {"moyen": m, "statut": "paye", "ref": r}
commandes = [
    cmd(31, "telephone", "livree", 182, 6, [["demi-poulet", 1, {"accomp": "sans"}], ["riz", 1], ["eau", 1]], pay=PAYE("wave", "WV-7F3K2M9Q"), livreur="Yacouba Sylla", fne="FNE-2026-118934", recu=412),
    cmd(32, "comptoir", "livree", 171, None, [["quart-poulet", 2, {"accomp": "attieke"}], ["bissap", 2]], mode="retrait", pay=PAYE("especes"), recu=413, nom="Client comptoir"),
    cmd(33, "glovo", "livree", 160, None, [["menu-duo", 1, {"boisson": "coca"}]], mode="plateforme", pay=PAYE("plateforme"), ref=("GLV-481022", 162), recu=414, nom="Kevin (Glovo)"),
    cmd(34, "whatsapp", "livree", 148, 3, [["menu-famille", 1]], pay=PAYE("especes"), livreur="Yacouba Sylla", recu=415),
    cmd(35, "yango", "livree", 131, None, [["poulet-entier", 1, {"accomp": "alloco"}], ["alloco", 1]], mode="plateforme", pay=PAYE("plateforme"), ref=("YF-99821734", 133), recu=416, nom="Nadia (Yango)"),
    cmd(36, "telephone", "echec", 118, 5, [["menu-solo", 2, {"boisson": "gingembre"}]], livreur="Yacouba Sylla", echec="Client injoignable"),
    cmd(37, "telephone", "annulee", 102, 4, [["quart-poulet", 1, {"accomp": "frites", "sauce": "moutarde"}], ["coca", 1]]),
    cmd(38, "comptoir", "livree", 95, None, [["brochettes", 2, {"sauce": "piment"}], ["attieke", 2], ["gingembre", 2]], mode="retrait", pay=PAYE("mtn_momo", "MP261124.0942.C77120"), recu=417, nom="Client comptoir"),
    cmd(39, "telephone", "partie", 64, 8, [["brochettes", 3, {"sauce": "piment"}], ["attieke", 3]], pay={"moyen": "especes", "statut": "a_payer", "ref": None}, livreur="Yacouba Sylla", ressaisie=True),
    cmd(40, "whatsapp", "partie", 52, 2, [["demi-poulet", 2, {"accomp": "alloco", "cuisson": "grille"}], ["coca", 2]], pay=PAYE("wave", "WV-9QX2L7PA"), livreur="Didier Kouamé", remise=1000, motif="Client fidèle", recu=418),
    cmd(41, "glovo", "prete", 38, None, [["poulet-entier", 1, {"accomp": "frites"}], ["fanta", 2]], mode="plateforme", pay=PAYE("plateforme"), ref=("GLV-482193", 40), nom="Linda (Glovo)", recu=419),
    cmd(42, "telephone", "prete", 33, 3, [["menu-famille", 1], ["sauce-piment", 2]], livreur="Yacouba Sylla"),
    cmd(43, "comptoir", "en_preparation", 21, None, [["quart-poulet", 1, {"accomp": "attieke"}], ["bissap", 1]], mode="retrait", nom="Client comptoir"),
    cmd(44, "yango", "en_preparation", 17, None, [["demi-poulet", 2, {"accomp": "attieke", "sauce": "piment"}, "Bien pimenté svp"], ["alloco", 1]], mode="plateforme", pay=PAYE("plateforme"), ref=("YF-99834410", 19), nom="Paul (Yango)", recu=420),
    cmd(45, "telephone", "en_preparation", 13, 1, [["poulet-entier", 1, {"accomp": "attieke"}], ["attieke", 2], ["bissap", 1]], note="Sonner deux fois", livreur="Yacouba Sylla"),
    cmd(46, "whatsapp", "validee", 7, 7, [["poulet-entier", 1, {"accomp": "alloco", "cuisson": "grille"}], ["alloco", 1]]),
    cmd(47, "telephone", "validee", 4, 6, [["demi-poulet", 1, {"accomp": "sans"}], ["riz", 1], ["eau", 1]]),
    cmd(48, "glovo", "validee", 2, None, [["demi-poulet", 2, {"accomp": "alloco", "sauce": "piment"}], ["alloco", 2]], mode="plateforme", pay=PAYE("plateforme"), ref=("GLV-482377", 3), nom="Marc (Glovo)", note="Bien grillé"),
]
# ---------------- Gérant : veille, relevés, audit, clôtures (écrans 18-27) ----------------
# « Hier à la même heure » : base de comparaison des KPI-01 à KPI-15 (écran 19).
stats = {
    "hier": {"ca": 52300, "livrees": 7, "par_canal": {"telephone": 2, "whatsapp": 1, "yango": 1, "glovo": 2, "comptoir": 1},
             "panier": 7471, "reactivite_med": 3.0, "reactivite_p90": 7.0, "prep_med": 10.0, "livraison_med": 36.0, "livraison_p90": 49.0,
             "saisie_med": 36, "saisie_35": 0.55, "ressaisie_med": 4.0, "fiabilite": 0.82, "especes": 0.31, "annulation": 0.07, "echec": 0.10,
             "top": [["poulet-entier", 6], ["demi-poulet", 5], ["attieke", 5], ["alloco", 4], ["bissap", 3]]},
    # 15 min : commandes d'hier sur la même plage (motif de deux pics)
    "hier_tranches": [0, 1, 0, 1, 2, 1, 2, 3, 2, 1, 2, 1, 0, 1],
    "semaine_ca": [[ "Lun", 412000], ["Mar", 388500], ["Mer", 455000], ["Jeu", 431500], ["Ven", 598000], ["Sam", 642500]],
    # Relevés saisis par la gérante pour le rapprochement (KPI-16)
    "releves": {"yango": {"nb": 3, "montant": 30500}, "glovo": {"nb": 3, "montant": 29300}, "comptoir": {"nb": 4, "montant": None}},
    "releves_moyens": {"wave": 16800, "orange_money": None, "mtn_momo": 7000, "especes": 16500},
    "clotures": {"Didier Kouamé": {"livreur": "Didier Kouamé", "attendu": 18500, "remis": 18000, "ecart": -500, "min_ago": 650, "statut": "a_valider", "service": "hier soir"}},
    "depots": [],
}
audit = [
    {"min_ago": 1460, "auteur": "Akissi Bamba", "poste": "Bureau", "action": "prix", "objet": "Poulet entier braisé · prix Glovo", "avant": "7 000 FCFA", "apres": "7 500 FCFA"},
    {"min_ago": 1440, "auteur": "Akissi Bamba", "poste": "Bureau", "action": "parametre", "objet": "Livraison offerte · seuil", "avant": "20 000 FCFA", "apres": "15 000 FCFA"},
    {"min_ago": 1380, "auteur": "Akissi Bamba", "poste": "Bureau", "action": "utilisateur", "objet": "Brice Aka · PIN", "avant": "—", "apres": "PIN réinitialisé"},
    {"min_ago": 1310, "auteur": "Akissi Bamba", "poste": "Bureau", "action": "caisse", "objet": "Clôture Yacouba Sylla", "avant": "Attendu 23 500 FCFA", "apres": "Validée · écart 0"},
    {"min_ago": 1290, "auteur": "Akissi Bamba", "poste": "Bureau", "action": "remboursement", "objet": "Commande #027 · Wave", "avant": "Payé 8 000 FCFA", "apres": "Remboursé 2 000 FCFA (produit manquant)"},
    {"min_ago": 300, "auteur": "Didier Kouamé", "poste": "Mobile", "action": "utilisateur", "objet": "Didier Kouamé · connexion", "avant": "—", "apres": "Compte verrouillé (5 codes faux)"},
]
MOY = {m["id"]: m["label"] for m in params["moyens_paiement"]}
for o in commandes:
    paid = o["paiement"]; ev = o["events"]
    if paid["statut"] == "paye" and paid["moyen"] not in (None, "plateforme"):
        liv = paid["moyen"] == "especes" and o["mode"] == "livraison"
        audit.append({"min_ago": max(0, ev[-1]["min_ago"]), "auteur": o["livreur"] if liv else "Awa Koné", "poste": "Mobile" if liv else "Caisse 1", "action": "paiement",
                      "objet": f"Commande #{o['id']} · {MOY[paid['moyen']]}", "avant": "À payer", "apres": "Payé" + (f" · réf. {paid['ref']}" if paid["ref"] else "")})
    if o["remise"]:
        audit.append({"min_ago": ev[1]["min_ago"], "auteur": "Awa Koné", "poste": "Caisse 1", "action": "remise", "objet": f"Commande #{o['id']} · {o['motif_remise']}", "avant": "0 FCFA", "apres": f"{o['remise']:,} FCFA".replace(",", " ")})
    if o["statut"] == "annulee":
        audit.append({"min_ago": ev[-1]["min_ago"], "auteur": ev[-1]["auteur"], "poste": ev[-1]["poste"], "action": "annulation", "objet": f"Commande #{o['id']} · {ev[-1]['motif']}", "avant": "Nouvelle", "apres": "Annulée"})
audit.sort(key=lambda a: -a["min_ago"])
dump("stats.json", stats)
dump("audit.json", audit)
# Annulation tardive (gérant) pour l'historique
dump("params.json", params)
dump("produits.json", produits)
dump("clients.json", clients)
dump("utilisateurs.json", users)
dump("commandes.json", commandes)
print(len(produits["produits"]), "produits,", len(clients), "clients,", len(commandes), "commandes")

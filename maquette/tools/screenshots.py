#!/usr/bin/env python3
"""Capture chaque écran de la maquette à sa résolution cible → screenshots/.
Usage : maquette/.venv/bin/python tools/screenshots.py [filtre]
Nécessite un serveur local : make maquette (port 8000) ou PORT=8765.
Signale aussi : débordement horizontal, erreurs console, ressources 404."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "screenshots"
BASE = f"http://localhost:{os.environ.get('PORT', '8000')}/"
TAB, PC, MOB, TV = (1280, 800), (1440, 900), (390, 844), (1920, 1080)

def to_recap(pg):
    pg.goto(BASE + "operateur/saisie.html#demo"); pg.wait_for_timeout(900)
    pg.get_by_role("button", name="Récapitulatif").click(); pg.wait_for_timeout(900)

def pin_fail(pg):
    for _ in range(2):
        for k in "9999": pg.keyboard.press(k)
        pg.wait_for_timeout(500)

# (fichier, titre, rôle, tâches, url, viewport, action, pleine_page)
SCREENS = [
    ("01-auth-choix", "Choix de l'utilisateur", "Tous", "T-04, T-08", "auth/pin.html", TAB, None, False),
    ("01b-auth-pin", "Pavé PIN (2 échecs)", "Tous", "T-04, T-08", "auth/pin.html?user=awa", MOB, pin_fail, False),
    ("01c-auth-verrouille", "Compte verrouillé", "Tous", "T-08", "auth/pin.html?user=didier", MOB, None, False),
    ("02-auth-gerant", "Connexion gérant", "Gérant", "T-08", "auth/gerant.html", MOB, None, False),
    ("02b-auth-2fa", "Code 2FA", "Gérant", "T-08", "auth/gerant.html?etape=2fa", MOB, None, False),
    ("03-saisie-vide", "Saisie multicanal (départ)", "Opérateur", "T-13 à T-20", "operateur/saisie.html", TAB, None, False),
    ("03b-saisie-remplie", "Saisie multicanal (commande en cours)", "Opérateur", "T-13 à T-20", "operateur/saisie.html#demo", TAB, None, False),
    ("03c-saisie-options", "Modale d'options", "Opérateur", "T-17", "operateur/saisie.html#options", TAB, None, False),
    ("03d-saisie-glovo", "Saisie Glovo · référence en double", "Opérateur", "T-19", "operateur/saisie.html", TAB,
     lambda pg: (pg.get_by_role("radio", name="Glovo").click(), pg.fill("#ref", "GLV-482193"), pg.dispatch_event("#ref", "input"), pg.wait_for_timeout(300)), False),
    ("03e-saisie-nouveau-client", "Création rapide de client", "Opérateur", "T-13", "operateur/saisie.html", TAB,
     lambda pg: (pg.get_by_role("radio", name="Téléphone").click(), pg.type("#tel", "0749123456"), pg.wait_for_timeout(300)), False),
    ("03f-saisie-chargement", "Saisie · chargement", "Opérateur", "ENF-06", "operateur/saisie.html?etat=chargement", TAB, None, False),
    ("04-remise", "Remise · montant et motif", "Opérateur", "T-18", "operateur/saisie.html#remise", TAB,
     lambda pg: (pg.get_by_role("button", name="1 000 FCFA").first.click(), pg.get_by_role("button", name="Client fidèle").click()), False),
    ("04b-remise-pin", "Remise · validation gérant", "Opérateur", "T-18", "operateur/saisie.html#remise", TAB,
     lambda pg: (pg.get_by_role("button", name="1 000 FCFA").first.click(), pg.get_by_role("button", name="Client fidèle").click(), pg.get_by_role("button", name="Continuer").click(), pg.wait_for_timeout(300)), False),
    ("05-recap", "Récapitulatif et validation", "Opérateur", "T-22", "operateur/saisie.html#demo", TAB, lambda pg: to_recap(pg), False),
    ("05b-envoyee", "Toast « Envoyée en cuisine »", "Opérateur", "T-22", "operateur/saisie.html#demo", TAB,
     lambda pg: (to_recap(pg), pg.get_by_role("button", name="Valider et envoyer en cuisine").click(), pg.wait_for_timeout(1200)), False),
    ("06-suivi", "Suivi des commandes du jour", "Opérateur", "T-27, T-31", "operateur/suivi.html?calme=1", TAB, None, False),
    ("06b-suivi-prete", "Notification « Prête »", "Opérateur", "T-27", "operateur/suivi.html?calme=1", TAB,
     lambda pg: (pg.get_by_role("button", name="Démo « Prête »").click(), pg.wait_for_timeout(500)), False),
    ("06c-suivi-vide", "Suivi · aucun résultat", "Opérateur", "T-31", "operateur/suivi.html?etat=vide", TAB, None, False),
    ("07-commande", "Détail d'une commande", "Opérateur", "T-23", "operateur/commande.html?id=045", TAB, None, True),
    ("07b-annulation-bloquee", "Annulation après préparation (gérant)", "Opérateur", "T-23", "operateur/commande.html?id=044#annuler", TAB, None, False),
    ("07c-annulation", "Annulation avec motif", "Opérateur", "T-23", "operateur/commande.html?id=047#annuler", TAB,
     lambda pg: pg.get_by_role("button", name="Client a annulé").click(), False),
    ("08-paiement", "Paiement et encaissement", "Opérateur", "T-38, T-39", "operateur/paiement.html?id=042", TAB,
     lambda pg: pg.get_by_role("radio", name="Wave").click(), False),
    ("08b-paiement-doublon", "Référence de transaction en double", "Opérateur", "T-39", "operateur/paiement.html?id=046#doublon", TAB, None, False),
    ("08c-paiement-especes", "Espèces · monnaie à rendre", "Opérateur", "T-38", "operateur/paiement.html?id=047", TAB,
     lambda pg: (pg.get_by_role("radio", name="Espèces").click(), pg.get_by_role("button", name="10 000 FCFA").click()), False),
    ("09-justificatif", "Justificatif, WhatsApp, RNE/FNE", "Opérateur", "T-43 à T-45", "operateur/justificatif.html", TAB, None, False),
    ("10-ressaisie", "Mode dégradé · bons papier", "Opérateur", "T-60", "operateur/ressaisie.html", TAB, None, False),
    ("10b-ressaisie-saisie", "Ressaisie d'un bon avec l'heure réelle", "Opérateur", "T-60", "operateur/saisie.html?mode=ressaisie", TAB,
     lambda pg: (pg.get_by_role("radio", name="Comptoir").click(), pg.fill("input[type=time]", "12:40")), False),
    ("12-cuisine-tv", "File de production (TV)", "Cuisine", "T-26 à T-29", "cuisine/file.html?calme=1", TV, None, False),
    ("12b-cuisine-tablette", "File de production (tablette)", "Cuisine", "T-26 à T-29", "cuisine/file.html?calme=1", TAB, None, False),
    ("12c-cuisine-arrivee", "Nouvelle commande + Terminer", "Cuisine", "T-22, T-27", "cuisine/file.html?calme=1", TV,
     lambda pg: (pg.get_by_role("button", name="Démo").click(), pg.wait_for_timeout(300), pg.get_by_role("button", name="Terminer").first.click(), pg.wait_for_timeout(400)), False),
    ("12d-cuisine-vide", "File vide", "Cuisine", "T-26", "cuisine/file.html?etat=vide", TV, None, False),
    ("13-epuises", "Produits épuisés en 1 clic", "Cuisine", "T-10", "cuisine/epuises.html", TAB,
     lambda pg: pg.get_by_role("switch", name="Alloco, disponible").click(), False),
    ("14-livreur-courses", "Mes courses", "Livreur", "T-34", "livreur/courses.html?calme=1", MOB, None, True),
    ("14b-livreur-vide", "Aucune course", "Livreur", "T-34", "livreur/courses.html?etat=vide", MOB, None, False),
    ("15-livreur-course", "Détail d'une course (en livraison)", "Livreur", "T-34", "livreur/course.html?id=039", MOB, None, False),
    ("15b-livreur-prete", "Course prête · Partie", "Livreur", "T-34", "livreur/course.html?id=042", MOB, None, False),
    ("15c-livreur-encaisser", "Encaissement à la livraison", "Livreur", "T-34, RG-07", "livreur/course.html?id=039#encaisser", MOB,
     lambda pg: pg.get_by_role("button", name="11 000 FCFA").click(), False),
    ("16-livreur-echec", "Échec de livraison · motif", "Livreur", "T-35", "livreur/echec.html?id=039", MOB,
     lambda pg: pg.get_by_role("radio", name="Adresse introuvable").click(), False),
    ("16b-livreur-echec-ok", "Échec enregistré", "Livreur", "T-35", "livreur/echec.html?id=039", MOB,
     lambda pg: (pg.get_by_role("radio", name="Client injoignable").click(), pg.get_by_role("button", name="Déclarer l'échec").click()), False),
    ("17-livreur-caisse", "Ma caisse", "Livreur", "T-36", "livreur/caisse.html", MOB, None, True),
    ("17b-livreur-plafond", "Plafond d'espèces dépassé", "Livreur", "T-36, RG-07", "livreur/caisse.html?plafond=10000", MOB, None, False),
    ("17c-livreur-cloture", "Clôture avec écart", "Livreur", "T-36", "livreur/caisse.html#cloture", MOB,
     lambda pg: (pg.fill("#compte", "10500"), pg.locator("#cloture").scroll_into_view_if_needed()), False),
    ("18-gerant-live", "Opérations en direct", "Gérant", "T-48", "gerant/live.html", PC, None, True),
    ("18b-gerant-live-mobile", "En direct sur smartphone", "Gérant", "T-48", "gerant/live.html", MOB, None, True),
    ("19-gerant-journee", "Journée · KPI-01 à KPI-15", "Gérant", "T-48, §6", "gerant/journee.html", PC, None, True),
    ("19b-gerant-journee-mobile", "Journée sur smartphone", "Gérant", "§6", "gerant/journee.html", MOB, None, True),
    ("20-gerant-rapprochement", "Rapprochement · KPI-16", "Gérant", "T-49", "gerant/rapprochement.html", PC, None, True),
    ("21-gerant-catalogue", "Catalogue et fiche produit", "Gérant", "T-09 à T-11", "gerant/catalogue.html", PC, None, False),
    ("22-gerant-clients", "Clients · fiche et consentement", "Gérant", "T-14", "gerant/clients.html", PC, None, False),
    ("23-gerant-parametres", "Paramètres métier", "Gérant", "T-05", "gerant/parametres.html", PC, None, True),
    ("24-gerant-utilisateurs", "Utilisateurs, rôles et droits", "Gérant", "T-04", "gerant/utilisateurs.html", PC, None, True),
    ("25-gerant-audit", "Journal d'audit", "Gérant", "T-06", "gerant/audit.html", PC, None, False),
    ("26-gerant-caisses", "Clôture des caisses livreurs", "Gérant", "T-36", "gerant/caisses.html", PC,
     lambda pg: pg.get_by_role("button", name="À rembourser par le livreur").click(), False),
    ("27-gerant-exports", "Exports CSV / Excel", "Gérant", "T-07", "gerant/exports.html", PC, None, False),
    ("28-public-recu", "Justificatif client (mobile)", "Public", "T-43, T-45", "public/recu.html?id=031", MOB, None, True),
    ("28b-public-recu-attente-fne", "Justificatif · FNE en attente", "Public", "T-45", "public/recu.html?id=040", MOB, None, True),
    ("28c-public-recu-a5", "Justificatif · aperçu A5", "Public", "T-43", "public/recu.html?id=031&format=a5", PC, None, True),
    ("28d-public-recu-impression", "Justificatif · rendu imprimé ticket", "Public", "T-43", "public/recu.html?id=040", (320, 700),
     lambda pg: pg.emulate_media(media="print"), True),
    ("28e-public-recu-attente", "Justificatif avant paiement", "Public", "T-43, RG-09", "public/recu.html?id=045", MOB, None, False),
    ("28f-public-recu-introuvable", "Lien invalide", "Public", "T-43", "public/recu.html?id=999", MOB, None, False),
    ("11-hors-ligne", "Réseau faible · brouillon conservé", "Opérateur", "T-24", "operateur/saisie.html#horsligne", TAB, None, False),
]

def main(filt=None):
    OUT.mkdir(exist_ok=True)
    problems = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        for name, title, role, tasks, url, vp, action, full in SCREENS:
            if filt and filt not in name:
                continue
            ctx = b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2 if vp == MOB else 1, locale="fr-FR")
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(f"JS : {e}"))
            pg.on("console", lambda m: m.type == "error" and errs.append(f"console : {m.text}"))
            pg.on("response", lambda r: r.status >= 400 and errs.append(f"{r.status} {r.url}"))
            pg.goto(BASE + "index.html")
            pg.evaluate("localStorage.clear()")
            pg.goto(BASE + url, wait_until="networkidle")
            pg.wait_for_timeout(900)
            if action:
                action(pg)
                pg.wait_for_timeout(500)
            sw = pg.evaluate("document.documentElement.scrollWidth")
            if sw > vp[0]:
                errs.append(f"débordement horizontal {sw}px > {vp[0]}px")
            if full:  # page longue : on agrandit l'écran pour que les barres « sticky » restent en bas
                h = pg.evaluate("document.documentElement.scrollHeight")
                pg.set_viewport_size({"width": vp[0], "height": max(vp[1], h)}); pg.wait_for_timeout(300)
            pg.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
            print(("⚠ " if errs else "✓ ") + name, *errs, sep="\n    ")
            problems += errs
            ctx.close()
        b.close()
    return 1 if problems else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))

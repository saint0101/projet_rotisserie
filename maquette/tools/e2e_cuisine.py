#!/usr/bin/env python3
"""Temps réel simulé entre deux écrans (même navigateur) : caisse ⇄ cuisine.
Usage : PORT=8000 maquette/.venv/bin/python tools/e2e_cuisine.py"""
import os
from playwright.sync_api import sync_playwright, expect
BASE = f"http://localhost:{os.environ.get('PORT', '8000')}/"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome"); ctx = b.new_context(viewport={"width": 1280, "height": 800})
    errs = []
    caisse = ctx.new_page(); caisse.on("pageerror", lambda e: errs.append(str(e)))
    caisse.goto(BASE + "index.html"); caisse.evaluate("localStorage.clear()")
    cuisine = ctx.new_page(); cuisine.on("pageerror", lambda e: errs.append(str(e)))
    cuisine.goto(BASE + "cuisine/file.html?calme=1"); cuisine.wait_for_timeout(800)
    # 1. La caisse valide une commande → elle apparaît en cuisine
    caisse.goto(BASE + "operateur/saisie.html#demo"); caisse.wait_for_timeout(800)
    caisse.get_by_role("button", name="Récapitulatif").click()
    caisse.get_by_role("button", name="Valider et envoyer en cuisine").click(); caisse.wait_for_url("**envoyee=049")
    expect(cuisine.get_by_label("Commande 049")).to_be_visible(timeout=3000)
    expect(cuisine.get_by_text("Nouvelle commande #049")).to_be_visible(); print("✓ caisse → cuisine : #049 affichée en moins de 3 s")
    # 2. La cuisine commence puis termine → la caisse (suivi) est notifiée
    caisse.goto(BASE + "operateur/suivi.html?calme=1"); caisse.wait_for_timeout(800)
    carte = cuisine.get_by_label("Commande 049")
    carte.get_by_role("button", name="Commencer").click()
    carte.get_by_role("button", name="Terminer").click()
    expect(carte.get_by_text("#049 prête")).to_be_visible(); print("✓ cuisine : Commencer → Terminer (confirmation + annulation possible)")
    expect(caisse.get_by_text("Commande #049 prête")).to_be_visible(timeout=3000); print("✓ cuisine → caisse : notification « Prête » en moins de 3 s")
    # 3. Produit épuisé en 1 clic → grisé dans la saisie
    cuisine.goto(BASE + "cuisine/epuises.html"); cuisine.wait_for_timeout(600)
    caisse.goto(BASE + "operateur/saisie.html"); caisse.wait_for_timeout(600)
    cuisine.get_by_role("switch", name="Demi-poulet braisé, disponible").click()
    expect(caisse.get_by_role("button", name="Demi-poulet braisé, 3 500 FCFA, épuisé")).to_be_disabled(timeout=3000)
    print("✓ épuisé en 1 clic → grisé immédiatement dans la saisie")
    print("Erreurs JS :", errs or "aucune"); b.close()

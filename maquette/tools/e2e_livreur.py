#!/usr/bin/env python3
"""Parcours livreur + temps réel simulé avec la caisse (même navigateur).
Usage : PORT=8000 maquette/.venv/bin/python tools/e2e_livreur.py"""
import os
from playwright.sync_api import sync_playwright, expect
BASE = f"http://localhost:{os.environ.get('PORT', '8000')}/"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    errs = []
    caisse = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
    ctx = caisse.context
    caisse.on("pageerror", lambda e: errs.append(str(e)))
    caisse.goto(BASE + "index.html"); caisse.evaluate("localStorage.clear()")
    tel = ctx.new_page(); tel.set_viewport_size({"width": 390, "height": 844}); tel.on("pageerror", lambda e: errs.append(str(e)))
    # Connexion livreur par PIN
    tel.goto(BASE + "auth/pin.html"); tel.wait_for_timeout(600)
    tel.get_by_role("button", name="Yacouba Sylla").click()
    for k in "1234": tel.keyboard.press(k)
    tel.wait_for_url("**livreur/courses.html"); tel.wait_for_timeout(600); print("✓ PIN livreur → Mes courses")
    # 1. La caisse affecte #046 à Yacouba → notification sur le téléphone
    caisse.goto(BASE + "operateur/commande.html?id=046"); caisse.wait_for_timeout(700)
    caisse.get_by_role("radio", name="Yacouba Sylla").click()
    expect(tel.get_by_text("Nouvelle course #046")).to_be_visible(timeout=3000); print("✓ caisse → livreur : nouvelle course notifiée")
    # 2. Je pars avec #042, puis livrée + encaissement espèces
    caisse.goto(BASE + "operateur/suivi.html?calme=1"); caisse.wait_for_timeout(700)
    tel.get_by_role("button", name="Je pars").click()
    expect(tel.get_by_text("Partie · #042")).to_be_visible(); print("✓ « Partie » en 1 clic")
    tel.goto(BASE + "livreur/course.html?id=042"); tel.wait_for_timeout(600)
    tel.get_by_role("button", name="Livrée").click()
    tel.get_by_role("radio", name="Espèces").click()
    tel.get_by_role("button", name="Compte juste").click()
    tel.get_by_role("button", name="Livrée · payée").click()
    expect(caisse.get_by_text("#042 livrée · Yacouba Sylla")).to_be_visible(timeout=3000); print("✓ « Livrée » + espèces → caisse notifiée")
    tel.goto(BASE + "livreur/caisse.html"); tel.wait_for_timeout(600)
    expect(tel.get_by_text("22 400 FCFA").first).to_be_visible(); print("✓ Ma caisse : 11 000 + 11 400 = 22 400 FCFA en poche")
    # 3. Échec de #039 → caisse alertée avec le motif
    tel.goto(BASE + "livreur/echec.html?id=039"); tel.wait_for_timeout(600)
    expect(tel.get_by_role("button", name="Déclarer l'échec")).to_be_disabled()
    tel.get_by_role("radio", name="Client injoignable").click()
    tel.get_by_role("button", name="Déclarer l'échec").click()
    expect(caisse.get_by_text("Échec de livraison #039 · Client injoignable")).to_be_visible(timeout=3000); print("✓ échec avec motif → caisse alertée")
    # 4. Clôture avec écart
    tel.goto(BASE + "livreur/caisse.html"); tel.wait_for_timeout(600)
    tel.fill("#compte", "22000")
    expect(tel.get_by_text("Il manque")).to_be_visible()
    tel.get_by_role("button", name="Clôturer ma caisse").click()
    expect(tel.get_by_text("en attente de validation")).to_be_visible(); print("✓ clôture : écart − 400 FCFA envoyé à la gérante")
    print("Erreurs JS :", errs or "aucune"); b.close()

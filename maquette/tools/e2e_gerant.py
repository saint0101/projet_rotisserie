#!/usr/bin/env python3
"""Parcours gérant : connexion 2FA, temps réel, prix et paramètres appliqués à la saisie, clôture livreur, audit, export.
Usage : PORT=8000 maquette/.venv/bin/python tools/e2e_gerant.py"""
import os
from playwright.sync_api import sync_playwright, expect
BASE = f"http://localhost:{os.environ.get('PORT', '8000')}/"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    errs = []
    g = ctx.new_page(); g.on("pageerror", lambda e: errs.append(str(e)))
    g.goto(BASE + "index.html"); g.evaluate("localStorage.clear()")
    # Connexion gérant + 2FA
    g.goto(BASE + "auth/gerant.html"); g.wait_for_timeout(500)
    g.fill("#id", "akissi"); g.fill("#pw", "rotisserie"); g.get_by_role("button", name="Continuer").click()
    g.wait_for_timeout(300); g.locator("#otp").fill("123456"); g.get_by_role("button", name="Se connecter").click()
    g.wait_for_url("**gerant/live.html"); g.wait_for_timeout(600); print("✓ identifiant + 2FA → En direct")
    # Temps réel : la caisse valide une commande → « En direct » la voit
    c = ctx.new_page(); c.on("pageerror", lambda e: errs.append(str(e)))
    c.goto(BASE + "operateur/saisie.html#demo"); c.wait_for_timeout(800)
    c.get_by_role("button", name="Récapitulatif").click()
    c.get_by_role("button", name="Valider et envoyer en cuisine").click(); c.wait_for_url("**envoyee=049")
    expect(g.get_by_text("Nouvelle commande #049")).to_be_visible(timeout=3000)
    expect(g.get_by_role("link", name="#049").first).to_be_visible(); print("✓ caisse → En direct : #049 apparaît en moins de 3 s")
    # Prix modifié au catalogue → appliqué à la saisie + audit
    g.goto(BASE + "gerant/catalogue.html?id=demi-poulet"); g.wait_for_timeout(600)
    champ = g.locator("label", has_text="Direct").locator("input")
    champ.fill("3700"); g.get_by_role("button", name="Enregistrer").click()
    c.goto(BASE + "operateur/saisie.html"); c.wait_for_timeout(700)
    expect(c.get_by_role("button", name="Demi-poulet braisé, 3 700 FCFA")).to_be_visible(); print("✓ prix catalogue → saisie (3 500 → 3 700 FCFA)")
    # Paramètre : seuil de livraison offerte
    g.goto(BASE + "gerant/parametres.html"); g.wait_for_timeout(600)
    g.locator("label", has_text="Livraison offerte à partir de").locator("input").fill("12000")
    expect(g.get_by_text("1 changement(s) non enregistré(s)")).to_be_visible()
    g.get_by_role("button", name="Enregistrer", exact=True).click()
    assert c.evaluate("JSON.parse(localStorage.getItem('tr-maquette:params_patch')).seuil_livraison_offerte") == 12000
    print("✓ paramètre enregistré (seuil 12 000 FCFA) pour les nouvelles commandes")
    # Clôture livreur avec écart
    g.goto(BASE + "gerant/caisses.html"); g.wait_for_timeout(600)
    btn = g.get_by_role("button", name="Valider la clôture")
    expect(btn).to_be_disabled()
    g.get_by_role("button", name="À rembourser par le livreur").click(); btn.click()
    expect(g.get_by_text("Validée · À rembourser par le livreur")).to_be_visible(); print("✓ clôture Didier : écart − 500 FCFA validé avec décision")
    # Journal d'audit
    g.goto(BASE + "gerant/audit.html"); g.wait_for_timeout(700)
    for t in ["Demi-poulet braisé · prix direct", "Livraison offerte à partir de", "Clôture Didier Kouamé"]:
        expect(g.get_by_text(t).first).to_be_visible()
    print("✓ journal : prix, paramètre et clôture tracés avec avant / après")
    # Export
    g.goto(BASE + "gerant/exports.html"); g.wait_for_timeout(600)
    with g.expect_download() as dl:
        g.locator("article", has_text="Commandes").first.get_by_role("button", name="Excel").click()
    txt = open(dl.value.path(), encoding="utf-8-sig").read()
    assert txt.startswith("numero;date_validation") and "049" in txt
    print(f"✓ export Excel des commandes : {txt.count(chr(10))} lignes")
    print("Erreurs JS :", errs or "aucune"); b.close()

#!/usr/bin/env python3
"""Parcours de démo opérateur de bout en bout + comptage des touches (objectif ≤ 35 s).
Usage : PORT=8000 maquette/.venv/bin/python tools/e2e_operateur.py"""
import os, time
from playwright.sync_api import sync_playwright, expect
BASE = f"http://localhost:{os.environ.get('PORT', '8000')}/"
taps = 0
def tap(loc):
    global taps; taps += 1; loc.click()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome"); pg = b.new_page(viewport={"width": 1280, "height": 800})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + "index.html"); pg.evaluate("localStorage.clear()")
    # 1. Connexion
    pg.goto(BASE + "auth/pin.html"); pg.get_by_role("button", name="Awa Koné").click()
    for k in "1234": pg.get_by_role("button", name=k, exact=True).click()
    pg.wait_for_url("**/operateur/saisie.html"); print("✓ connexion PIN → saisie")
    # 2. Saisie d'un appel : client connu, « Même commande » + 1 alloco
    t0 = time.time(); taps = 0
    tap(pg.get_by_role("radio", name="Téléphone"))
    pg.locator("#tel").type("0707123456")
    expect(pg.get_by_role("button", name="Changer de client")).to_be_visible()
    tap(pg.get_by_role("button", name="Même commande"))
    tap(pg.get_by_role("tab", name="Garnitures")); tap(pg.get_by_role("button", name="Alloco,"))
    tap(pg.get_by_role("button", name="Récapitulatif"))
    pg.wait_for_url("**/recap.html")
    tap(pg.get_by_role("button", name="Valider et envoyer en cuisine"))
    pg.wait_for_url("**/saisie.html*")
    expect(pg.get_by_text("Commande #049 envoyée en cuisine")).to_be_visible()
    print(f"✓ commande #049 saisie et envoyée : {taps} touches + 10 chiffres, {time.time()-t0:.1f} s (automate)")
    # 3. Suivi : #049 dans « Nouvelles »
    pg.goto(BASE + "operateur/suivi.html?calme=1")
    expect(pg.locator("a", has_text="#049")).to_be_visible(); print("✓ #049 visible dans le suivi")
    # 4. Encaissement Wave
    pg.goto(BASE + "operateur/paiement.html?id=049")
    pg.get_by_role("radio", name="Wave").click(); pg.fill("#ref", "WV-TEST1234"); pg.dispatch_event("#ref", "input")
    pg.get_by_role("button", name="Confirmer · payé").click()
    expect(pg.get_by_text("Paiement enregistré")).to_be_visible(); print("✓ paiement Wave enregistré")
    # 5. Justificatif : numéro continu
    pg.goto(BASE + "operateur/justificatif.html?id=049")
    expect(pg.get_by_text("TR-2026-000421")).to_be_visible(); print("✓ justificatif TR-2026-000421 (numérotation continue)")
    pg.fill("#fne", "FNE-2026-555001"); pg.get_by_role("button", name="Enregistrer").click()
    expect(pg.get_by_text("Numéro FNE enregistré")).to_be_visible(); print("✓ numéro FNE saisi")
    # 6. Annulation bloquée pour une commande en préparation
    pg.goto(BASE + "operateur/commande.html?id=044#annuler")
    expect(pg.get_by_text("Seul le gérant peut annuler")).to_be_visible(); print("✓ annulation après préparation réservée au gérant")
    print("Erreurs JS :", errs or "aucune")
    b.close()

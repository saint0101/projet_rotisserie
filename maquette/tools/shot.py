"""Capture rapide : python tools/shot.py <url-relative> <largeur> <hauteur> <sortie.png> [--full]"""
import sys
from playwright.sync_api import sync_playwright
url, w, h, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
    errs = []
    pg.on("console", lambda m: m.type in ("error", "warning") and errs.append(f"{m.type}: {m.text}"))
    pg.on("response", lambda r: r.status >= 400 and errs.append(f"{r.status}: {r.url}"))
    pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
    pg.goto(f"http://localhost:8765/{url}", wait_until="networkidle")
    pg.wait_for_timeout(900)
    sw = pg.evaluate("document.documentElement.scrollWidth")
    print("scrollWidth", sw, "viewport", w, "DÉBORDEMENT" if sw > w else "ok")
    if sw > w:
        print(pg.evaluate("""() => [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1 && !e.parentElement.closest('.overflow-x-auto,.overflow-auto')).slice(0,8).map(e => e.tagName + '.' + e.className.toString().slice(0,60))"""))
    for e in errs[:10]: print(e)
    pg.screenshot(path=out, full_page="--full" in sys.argv)
    b.close()

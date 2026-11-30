#!/usr/bin/env python3
"""Source unique de la charte Tasty Roasty.

- Définit la palette (tirée du logo vectoriel imgs/LOGO TASTY ROASTY.pdf).
- Génère assets/css/tokens.css (variables CSS en canaux RGB pour Tailwind).
- Vérifie le contraste WCAG AA de chaque couple texte/fond déclaré.
  Sortie non nulle si un couple échoue → utilisable en CI.

Usage : python3 tools/build_tokens.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# 1. Couleurs relevées dans le logo (remplissages du PDF Illustrator)
# ---------------------------------------------------------------------------
LOGO = {
    "brun":   "#842719",  # « Tasty », cercle, « Saveurs du monde »   rgb(51.7%,15.3%,10.4%)
    "flamme": "#CA2824",  # rouge de la flamme                       rgb(79.4%,15.7%,14.1%)
    "ambre":  "#F8A520",  # haut du dégradé « Roasty »               rgb(97.4%,64.7%,12.5%)
    "orange": "#F68223",  # milieu du dégradé                        rgb(96.3%,51.0%,13.8%)
    "braise": "#F36321",  # bas du dégradé                           rgb(95.3%,38.8%,12.8%)
}

# ---------------------------------------------------------------------------
# 2. Palette (nuances 50 → 950). Les teintes de base sont celles du logo.
# ---------------------------------------------------------------------------
PALETTE: dict[str, dict[str, str]] = {
    # Brun torréfié : couleur principale (texte de marque, boutons principaux)
    "primary": {
        "50": "#FDF4F0", "100": "#FAE4DA", "200": "#F3C5B3", "300": "#E69C83",
        "400": "#D27056", "500": "#B44B32", "600": "#9A3623", "700": "#842719",
        "800": "#6A1F14", "900": "#4E1710", "950": "#2E0D09",
    },
    # Orange braise : appels à l'action, accents chauds
    "secondary": {
        "50": "#FFF6EC", "100": "#FFE9D1", "200": "#FDCFA0", "300": "#FBB067",
        "400": "#F8953A", "500": "#F68223", "600": "#DC6412", "700": "#B04B0E",
        "800": "#8C3C11", "900": "#713212", "950": "#3D1806",
    },
    # Ambre doré : surlignages, sélection, étoiles, éléments festifs
    "accent": {
        "50": "#FFFAEB", "100": "#FEF0C7", "200": "#FDDF8A", "300": "#FBC94D",
        "400": "#F8A520", "500": "#EA8C0B", "600": "#C96A06", "700": "#9F4C09",
        "800": "#813C0E", "900": "#6A3210", "950": "#3D1903",
    },
    # Sable / crème : neutres chauds (jamais de gris bleuté)
    "neutral": {
        "0": "#FFFFFF", "25": "#FFFBF5", "50": "#FFF8EC", "100": "#F6EDE1",
        "200": "#E9DCCB", "300": "#D5C3AE", "400": "#B19C86", "500": "#8A7562",
        "600": "#6C5A4A", "700": "#544439", "800": "#3B2F28", "900": "#261E1A",
        "950": "#17110E",
    },
    "success": {"50": "#EEF9F0", "100": "#D3F0D9", "500": "#2E9A4E", "600": "#1F7A3A", "700": "#176130", "900": "#0E3B1D"},
    "warning": {"50": "#FFF8E6", "100": "#FEEBB8", "500": "#E0A100", "600": "#B37A00", "700": "#8A5A00", "900": "#4D3200"},
    # Danger = rouge flamme du logo
    "danger":  {"50": "#FEF2F1", "100": "#FDDCDA", "500": "#E2403B", "600": "#CA2824", "700": "#A61F1C", "900": "#5E110F"},
    "info":    {"50": "#EEF5FD", "100": "#D6E7FA", "500": "#2F7BD1", "600": "#1D5FA8", "700": "#174C87", "900": "#0C2846"},
}

# ---------------------------------------------------------------------------
# 3. Canaux et statuts : couleur + icône Lucide + libellé (jamais la couleur seule)
#    solid = fond plein ; on = texte sur fond plein ; soft = fond pâle ; ink = texte sur fond pâle
# ---------------------------------------------------------------------------
CHANNELS = {
    "telephone": {"label": "Téléphone",  "icon": "phone",          "solid": "#1D5FA8", "on": "#FFFFFF", "soft": "#E6F0FB", "ink": "#174C87"},
    "whatsapp":  {"label": "WhatsApp",   "icon": "message-circle", "solid": "#14804A", "on": "#FFFFFF", "soft": "#E3F5EA", "ink": "#0F5E37"},
    "yango":     {"label": "Yango Food", "icon": "bike",           "solid": "#B3245F", "on": "#FFFFFF", "soft": "#FBE6EF", "ink": "#8E1C4B"},
    "glovo":     {"label": "Glovo",      "icon": "shopping-bag",   "solid": "#FFC83D", "on": "#3A2A00", "soft": "#FFF5D6", "ink": "#6B4E00"},
    "comptoir":  {"label": "Comptoir",   "icon": "store",          "solid": "#842719", "on": "#FFFFFF", "soft": "#FAE4DA", "ink": "#6A1F14"},
}

# 8 statuts internes → 3 libellés affichés au client (« En cours », « Prête », « Livrée ») + Échec / Annulée
STATUSES = {
    "brouillon":      {"label": "Brouillon",       "group": "En cours", "icon": "pencil-line",   "solid": "#6C5A4A", "on": "#FFFFFF", "soft": "#F6EDE1", "ink": "#544439"},
    "validee":        {"label": "Nouvelle",        "group": "En cours", "icon": "inbox",         "solid": "#1D5FA8", "on": "#FFFFFF", "soft": "#E6F0FB", "ink": "#174C87"},
    "en_preparation": {"label": "En préparation",  "group": "En cours", "icon": "flame",         "solid": "#B04B0E", "on": "#FFFFFF", "soft": "#FFE9D1", "ink": "#8C3C11"},
    "prete":          {"label": "Prête",           "group": "Prête",    "icon": "bell-ring",     "solid": "#1F7A3A", "on": "#FFFFFF", "soft": "#D3F0D9", "ink": "#176130"},
    "partie":         {"label": "Partie",          "group": "Prête",    "icon": "bike",          "solid": "#6A3FB5", "on": "#FFFFFF", "soft": "#EFE8FB", "ink": "#55309A"},
    "livree":         {"label": "Livrée",          "group": "Livrée",   "icon": "circle-check",  "solid": "#0E5A2B", "on": "#FFFFFF", "soft": "#D3F0D9", "ink": "#0E3B1D"},
    "echec":          {"label": "Échec",           "group": "Échec",    "icon": "triangle-alert","solid": "#CA2824", "on": "#FFFFFF", "soft": "#FDDCDA", "ink": "#A61F1C"},
    "annulee":        {"label": "Annulée",         "group": "Annulée",  "icon": "circle-x",      "solid": "#3B2F28", "on": "#FFFFFF", "soft": "#E9DCCB", "ink": "#3B2F28"},
}

# ---------------------------------------------------------------------------
# 4. Thèmes sémantiques
# ---------------------------------------------------------------------------
P = PALETTE
THEMES = {
    "light": {
        "bg": P["neutral"]["25"], "surface": P["neutral"]["0"], "surface-2": P["neutral"]["50"],
        "surface-3": P["neutral"]["100"], "border": P["neutral"]["200"], "border-strong": P["neutral"]["500"],
        "text": P["neutral"]["900"], "text-muted": P["neutral"]["600"], "text-brand": P["primary"]["700"],
        "btn-primary": P["primary"]["700"], "btn-primary-hover": P["primary"]["800"], "on-btn-primary": "#FFFFFF",
        "btn-cta": P["secondary"]["400"], "btn-cta-hover": P["secondary"]["500"], "on-btn-cta": P["primary"]["950"],
        "focus": P["accent"]["700"], "alert": P["danger"]["600"], "on-alert": "#FFFFFF",
    },
    # Écran cuisine : TV / tablette, lisible à 2 m
    "dark": {
        "bg": P["neutral"]["950"], "surface": P["neutral"]["900"], "surface-2": P["neutral"]["800"],
        "surface-3": P["neutral"]["700"], "border": P["neutral"]["700"], "border-strong": P["neutral"]["500"],
        "text": "#FFF3E2", "text-muted": P["neutral"]["300"], "text-brand": P["accent"]["300"],
        "btn-primary": P["accent"]["400"], "btn-primary-hover": P["accent"]["300"], "on-btn-primary": P["neutral"]["950"],
        "btn-cta": P["success"]["500"], "btn-cta-hover": "#37B25C", "on-btn-cta": P["neutral"]["950"],
        "focus": P["accent"]["300"], "alert": "#FF5A4F", "on-alert": P["neutral"]["950"],
    },
}

# ---------------------------------------------------------------------------
# 5. Couples à vérifier (texte, fond, usage, seuil)  — 4.5 texte normal, 3 grand texte/UI
# ---------------------------------------------------------------------------
def pairs() -> list[tuple[str, str, str, str, float]]:
    out = []
    for name, t in THEMES.items():
        for txt in ("text", "text-muted", "text-brand"):
            for bg in ("bg", "surface", "surface-2", "surface-3"):
                out.append((f"{name}:{txt} / {bg}", t[txt], t[bg], "texte", 4.5))
        out.append((f"{name}:on-btn-primary / btn-primary", t["on-btn-primary"], t["btn-primary"], "bouton", 4.5))
        out.append((f"{name}:on-btn-primary / btn-primary-hover", t["on-btn-primary"], t["btn-primary-hover"], "bouton", 4.5))
        out.append((f"{name}:on-btn-cta / btn-cta", t["on-btn-cta"], t["btn-cta"], "bouton", 4.5))
        out.append((f"{name}:on-btn-cta / btn-cta-hover", t["on-btn-cta"], t["btn-cta-hover"], "bouton", 4.5))
        out.append((f"{name}:on-alert / alert", t["on-alert"], t["alert"], "alerte", 4.5))
        out.append((f"{name}:focus / bg (anneau)", t["focus"], t["bg"], "UI", 3.0))
        out.append((f"{name}:border-strong / surface (champ)", t["border-strong"], t["surface"], "UI", 3.0))
    for group, items in (("canal", CHANNELS), ("statut", STATUSES)):
        for k, c in items.items():
            out.append((f"{group} {k}: on / solid", c["on"], c["solid"], "badge", 4.5))
            out.append((f"{group} {k}: ink / soft", c["ink"], c["soft"], "badge", 4.5))
    for s in ("success", "warning", "danger", "info"):
        out.append((f"{s}: 700 / 50", P[s]["700"], P[s]["50"], "message", 4.5))
        out.append((f"{s}: blanc / 600", "#FFFFFF", P[s]["600"], "bouton", 4.5 if s != "warning" else 3.0))
    # Cuisine (fond sombre) : les badges utilisent la variante « soft » pour ressortir
    for group, items in (("canal", CHANNELS), ("statut", STATUSES)):
        for k, c in items.items():
            out.append((f"cuisine {group} {k}: soft / surface (contour)", c["soft"], THEMES["dark"]["surface"], "UI", 3.0))
    return out


def lum(hex_: str) -> float:
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))

    def ch(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def ratio(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def rgb(hex_: str) -> str:
    h = hex_.lstrip("#")
    return " ".join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4))


# ---------------------------------------------------------------------------
# 6. Génération du CSS
# ---------------------------------------------------------------------------
STATIC_TOKENS = """
  /* Typographie : base 18 px (tactile), jamais moins de 16 px (ENF-19) */
  --font-display: "Baloo 2", "Arial Rounded MT Bold", system-ui, sans-serif;
  --font-body: "Atkinson Hyperlegible Next", "Segoe UI", system-ui, sans-serif;
  --text-xs: 0.875rem;   /* 14 px : mentions légales, horodatages secondaires uniquement */
  --text-sm: 1rem;       /* 16 px : minimum pour du texte courant */
  --text-base: 1.125rem; /* 18 px : texte par défaut */
  --text-lg: 1.25rem;    /* 20 px */
  --text-xl: 1.5rem;     /* 24 px */
  --text-2xl: 1.875rem;  /* 30 px */
  --text-3xl: 2.25rem;   /* 36 px */
  --text-4xl: 3rem;      /* 48 px : numéros de commande cuisine */
  --text-5xl: 4rem;      /* 64 px : chronomètre / numéro TV */

  /* Rayons */
  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --radius-xl: 24px;
  --radius-pill: 999px;

  /* Ombres (teintées brun, pas de noir pur) */
  --shadow-sm: 0 1px 2px rgb(78 23 16 / 0.08);
  --shadow-md: 0 4px 12px rgb(78 23 16 / 0.10), 0 1px 3px rgb(78 23 16 / 0.08);
  --shadow-lg: 0 12px 32px rgb(78 23 16 / 0.16), 0 2px 6px rgb(78 23 16 / 0.10);

  /* Espacements (grille de 4 px) */
  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-5: 20px; --space-6: 24px; --space-8: 32px; --space-10: 40px;
  --space-12: 48px; --space-16: 64px;

  /* Cibles tactiles */
  --tap-min: 48px;      /* minimum partout */
  --tap-primary: 56px;  /* boutons principaux */
  --tap-kitchen: 88px;  /* Commencer / Terminer en cuisine */

  /* Mouvement */
  --ease: cubic-bezier(.2, .8, .2, 1);
  --dur-fast: 120ms;
  --dur: 200ms;
"""


def build_css() -> str:
    lines = ["/* ==========================================================",
             "   Tasty Roasty · tokens de la charte (GÉNÉRÉ — ne pas éditer)",
             "   Source : tools/build_tokens.py",
             "   Couleurs en canaux RGB : rgb(var(--c-primary-700) / 50%)",
             "   Chemins des polices relatifs à dist/app.css (fichier compilé)",
             "   ========================================================== */",
             "",
             '@font-face { font-family: "Baloo 2"; font-style: normal; font-weight: 400 800; font-display: swap;',
             '  src: url("../assets/fonts/baloo2-latin-ext.woff2") format("woff2");',
             "  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF; }",
             '@font-face { font-family: "Baloo 2"; font-style: normal; font-weight: 400 800; font-display: swap;',
             '  src: url("../assets/fonts/baloo2-latin.woff2") format("woff2");',
             "  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }",
             '@font-face { font-family: "Atkinson Hyperlegible Next"; font-style: normal; font-weight: 200 800; font-display: swap;',
             '  src: url("../assets/fonts/atkinson-next-latin-ext.woff2") format("woff2");',
             "  unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF; }",
             '@font-face { font-family: "Atkinson Hyperlegible Next"; font-style: normal; font-weight: 200 800; font-display: swap;',
             '  src: url("../assets/fonts/atkinson-next-latin.woff2") format("woff2");',
             "  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }",
             "",
             ":root {"]
    lines.append("  /* Palette */")
    for fam, shades in PALETTE.items():
        for k, v in shades.items():
            lines.append(f"  --c-{fam}-{k}: {rgb(v)}; /* {v} */")
    lines.append("\n  /* Canaux */")
    for k, c in CHANNELS.items():
        for part in ("solid", "on", "soft", "ink"):
            lines.append(f"  --ch-{k}-{part}: {rgb(c[part])};")
    lines.append("\n  /* Statuts */")
    for k, c in STATUSES.items():
        for part in ("solid", "on", "soft", "ink"):
            lines.append(f"  --st-{k}-{part}: {rgb(c[part])};")
    lines.append(STATIC_TOKENS)
    lines.append("  /* Thème clair (par défaut) */")
    for k, v in THEMES["light"].items():
        lines.append(f"  --{k}: {rgb(v)};")
    lines.append("  color-scheme: light;")
    lines.append("}\n")
    lines.append("/* Thème sombre : écran cuisine (data-theme=\"cuisine\" sur <html> ou un conteneur) */")
    lines.append('[data-theme="cuisine"] {')
    for k, v in THEMES["dark"].items():
        lines.append(f"  --{k}: {rgb(v)};")
    lines.append("  --shadow-md: 0 4px 16px rgb(0 0 0 / 0.45);")
    lines.append("  --shadow-lg: 0 12px 32px rgb(0 0 0 / 0.55);")
    lines.append("  color-scheme: dark;")
    lines.append("}\n")
    return "\n".join(lines)


def main() -> int:
    css = build_css()
    (ROOT / "assets/css/tokens.css").write_text(css, encoding="utf-8")
    meta = {"logo": LOGO, "palette": PALETTE, "channels": CHANNELS, "statuses": STATUSES, "themes": THEMES}
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data/charte.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    fails = 0
    report = ["| Couple | Texte | Fond | Ratio | Seuil | Résultat |", "|---|---|---|---|---|---|"]
    for label, fg, bg, _use, need in pairs():
        r = ratio(fg, bg)
        ok = r >= need
        fails += not ok
        report.append(f"| {label} | {fg} | {bg} | {r:.2f} | {need} | {'OK' if ok else 'ÉCHEC'} |")
    (ROOT / "tools/contrast_report.md").write_text("# Rapport de contraste WCAG AA\n\n" + "\n".join(report) + "\n", encoding="utf-8")
    for line in report[2:]:
        if "ÉCHEC" in line:
            print(line)
    total = len(report) - 2
    print(f"{total - fails}/{total} couples conformes AA")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

"""Génère static/css/theme.css (charte Tasty Roasty pour Bootstrap 5.3).

Source unique de la charte : maquette/data/charte.json (maquette validée, T-01).
Le CSS produit surcharge les variables CSS de Bootstrap (bootstrap.min.css,
fichier statique non modifié) : couleurs, polices, tailles tactiles, badges des
canaux et des statuts, thème sombre de la cuisine.

Usage : uv run python scripts/build_theme.py   (ou make theme)
"""

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SRC = BASE_DIR / "maquette" / "data" / "charte.json"
OUT = BASE_DIR / "static" / "css" / "theme.css"

# HYPOTHESE Q-22 : le statut « partie » de la maquette s'appelle EN_LIVRAISON dans l'application.
STATUS_RENAMES = {"partie": "en_livraison"}

FONT_RANGES = {
    "latin-ext": "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, "
    "U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, "
    "U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF",
    "latin": "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, "
    "U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD",
}
FONTS = [
    ("Baloo 2", "baloo2", "400 800"),
    ("Atkinson Hyperlegible Next", "atkinson-next", "200 800"),
]


def rgb(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    return ", ".join(str(int(h[i : i + 2], 16)) for i in (0, 2, 4))


def block(selector: str, props: dict[str, str]) -> str:
    body = "\n".join(f"  {k}: {v};" for k, v in props.items())
    return f"{selector} {{\n{body}\n}}\n"


def button(name: str, bg: str, fg: str, hover: str, active: str) -> str:
    solid = block(
        f".btn-{name}",
        {
            "--bs-btn-color": fg,
            "--bs-btn-bg": bg,
            "--bs-btn-border-color": bg,
            "--bs-btn-hover-color": fg,
            "--bs-btn-hover-bg": hover,
            "--bs-btn-hover-border-color": hover,
            "--bs-btn-focus-shadow-rgb": rgb(bg),
            "--bs-btn-active-color": fg,
            "--bs-btn-active-bg": active,
            "--bs-btn-active-border-color": active,
            "--bs-btn-disabled-color": fg,
            "--bs-btn-disabled-bg": bg,
            "--bs-btn-disabled-border-color": bg,
        },
    )
    outline = block(
        f".btn-outline-{name}",
        {
            "--bs-btn-color": bg,
            "--bs-btn-border-color": bg,
            "--bs-btn-hover-color": fg,
            "--bs-btn-hover-bg": bg,
            "--bs-btn-hover-border-color": bg,
            "--bs-btn-focus-shadow-rgb": rgb(bg),
            "--bs-btn-active-color": fg,
            "--bs-btn-active-bg": active,
            "--bs-btn-active-border-color": active,
            "--bs-btn-disabled-color": bg,
            "--bs-btn-disabled-border-color": bg,
        },
    )
    return solid + outline


def build(charte: dict) -> str:
    p = charte["palette"]
    light = charte["themes"]["light"]
    dark = charte["themes"]["dark"]
    primary, cta = p["primary"]["700"], light["btn-cta"]
    colors = {
        "primary": primary,
        "secondary": p["neutral"]["600"],
        "success": p["success"]["600"],
        "info": p["info"]["600"],
        "warning": p["warning"]["500"],
        "danger": p["danger"]["600"],
        "cta": cta,
    }
    out = [
        "/* GÉNÉRÉ par scripts/build_theme.py depuis maquette/data/charte.json : ne pas éditer.\n"
        "   Chargé après static/css/bootstrap.min.css (voir templates/base.html). */\n"
    ]

    # Polices auto-hébergées (pas de CDN : réseau faible, ENF-04)
    for family, file, weights in FONTS:
        for subset, ranges in FONT_RANGES.items():
            out.append(
                block(
                    "@font-face",
                    {
                        "font-family": f'"{family}"',
                        "font-style": "normal",
                        "font-weight": weights,
                        "font-display": "swap",
                        "src": f'url("../fonts/{file}-{subset}.woff2") format("woff2")',
                        "unicode-range": ranges,
                    },
                )
            )

    # Variables globales de Bootstrap
    root = {
        "--bs-body-font-family": '"Atkinson Hyperlegible Next", "Segoe UI", system-ui, sans-serif',
        "--bs-body-font-size": "1.125rem",  # 18 px (ENF-19 : 16 px minimum)
        "--bs-body-bg": light["bg"],
        "--bs-body-bg-rgb": rgb(light["bg"]),
        "--bs-body-color": light["text"],
        "--bs-body-color-rgb": rgb(light["text"]),
        "--bs-secondary-color": light["text-muted"],
        "--bs-tertiary-bg": light["surface-2"],
        "--bs-border-color": light["border"],
        "--bs-heading-color": primary,
        "--bs-link-color": primary,
        "--bs-link-color-rgb": rgb(primary),
        "--bs-link-hover-color": p["primary"]["900"],
        "--bs-link-hover-color-rgb": rgb(p["primary"]["900"]),
        "--bs-focus-ring-color": f"rgba({rgb(light['focus'])}, .45)",
        "--bs-border-radius": "12px",
        "--bs-border-radius-sm": "8px",
        "--bs-border-radius-lg": "16px",
        "--bs-border-radius-xl": "24px",
        "--bs-primary-bg-subtle": p["primary"]["50"],
        "--bs-primary-border-subtle": p["primary"]["200"],
        "--bs-primary-text-emphasis": p["primary"]["800"],
        "--tr-font-display": '"Baloo 2", "Arial Rounded MT Bold", system-ui, sans-serif',
        "--tr-tap": "48px",
        "--tr-tap-primary": "56px",
        "--tr-tap-kitchen": "88px",
    }
    for name, value in colors.items():
        root[f"--bs-{name}"] = value
        root[f"--bs-{name}-rgb"] = rgb(value)
    out.append(block(":root, [data-bs-theme=light]", root))

    # Boutons
    out.append(button("primary", primary, "#FFFFFF", p["primary"]["800"], p["primary"]["900"]))
    out.append(
        button("cta", cta, light["on-btn-cta"], light["btn-cta-hover"], p["secondary"]["600"])
    )
    out.append(
        button(
            "secondary", colors["secondary"], "#FFFFFF", p["neutral"]["700"], p["neutral"]["800"]
        )
    )
    out.append(
        button("success", colors["success"], "#FFFFFF", p["success"]["700"], p["success"]["900"])
    )
    out.append(
        button("danger", colors["danger"], "#FFFFFF", p["danger"]["700"], p["danger"]["900"])
    )
    out.append(
        button(
            "warning",
            colors["warning"],
            p["neutral"]["950"],
            p["warning"]["600"],
            p["warning"]["700"],
        )
    )
    out.append(
        block(
            ".text-bg-cta",
            {"color": f"{light['on-btn-cta']} !important", "background-color": f"{cta} !important"},
        )
    )

    # Composants Bootstrap dont le bleu est codé en dur
    focus = f"0 0 0 .25rem rgba({rgb(light['focus'])}, .35)"
    out.append(
        block(
            ".form-control:focus, .form-select:focus, .form-check-input:focus",
            {"border-color": p["primary"]["300"], "box-shadow": focus},
        )
    )
    out.append(
        block(".form-check-input:checked", {"background-color": primary, "border-color": primary})
    )
    out.append(block(".form-range::-webkit-slider-thumb", {"background-color": primary}))
    out.append(block(".form-range::-moz-range-thumb", {"background-color": primary}))
    out.append(block(".nav-pills", {"--bs-nav-pills-link-active-bg": primary}))
    out.append(
        block(
            ".nav",
            {"--bs-nav-link-color": primary, "--bs-nav-link-hover-color": p["primary"]["900"]},
        )
    )
    out.append(block(".dropdown-menu", {"--bs-dropdown-link-active-bg": primary}))
    out.append(
        block(
            ".list-group",
            {"--bs-list-group-active-bg": primary, "--bs-list-group-active-border-color": primary},
        )
    )
    out.append(
        block(
            ".pagination",
            {
                "--bs-pagination-color": primary,
                "--bs-pagination-active-bg": primary,
                "--bs-pagination-active-border-color": primary,
                "--bs-pagination-focus-box-shadow": focus,
            },
        )
    )
    out.append(block(".progress, .progress-stacked", {"--bs-progress-bar-bg": primary}))
    out.append(
        block(
            ".accordion",
            {
                "--bs-accordion-active-color": p["primary"]["800"],
                "--bs-accordion-active-bg": p["primary"]["50"],
                "--bs-accordion-btn-focus-box-shadow": focus,
            },
        )
    )
    out.append(block(".card", {"--bs-card-border-color": light["border"]}))

    # Typographie et zones tactiles (ENF-01, ENF-19)
    out.append(
        block(
            "h1, h2, h3, h4, h5, h6, .h1, .h2, .h3, .h4, .h5, .h6, .display-6, .font-display",
            {"font-family": "var(--tr-font-display)", "font-weight": "800"},
        )
    )
    out.append(
        block(
            ".btn",
            {
                "display": "inline-flex",
                "align-items": "center",
                "justify-content": "center",
                "gap": ".5rem",
                "min-height": "var(--tr-tap)",
                "font-weight": "700",
            },
        )
    )
    out.append(block(".btn-lg", {"min-height": "var(--tr-tap-primary)"}))
    out.append(
        block(
            ".btn-xl",
            {
                "min-height": "var(--tr-tap-kitchen)",
                "padding": "1rem 2rem",
                "border-radius": "var(--bs-border-radius-xl)",
                "font-family": "var(--tr-font-display)",
                "font-size": "1.875rem",
                "font-weight": "800",
            },
        )
    )
    out.append(block(".btn:active:not(:disabled)", {"transform": "scale(.97)"}))
    out.append(
        block(
            ".form-control, .form-select",
            {"min-height": "var(--tr-tap)", "border-color": light["border-strong"]},
        )
    )
    out.append(block(".tabular", {"font-variant-numeric": "tabular-nums"}))
    out.append(
        block(
            ".icon",
            {
                "width": "1.25em",
                "height": "1.25em",
                "flex": "none",
                "stroke": "currentColor",
                "fill": "none",
                "stroke-width": "2",
                "stroke-linecap": "round",
                "stroke-linejoin": "round",
            },
        )
    )
    out.append(
        block(
            ".env-banner",
            {"background": p["warning"]["100"], "color": p["warning"]["900"], "font-weight": "700"},
        )
    )

    # Canaux et statuts : .badge-ch-<canal>, .badge-st-<statut> (+ -soft), .border-ch/st-<clé>
    out.append(
        block(
            ".badge",
            {
                "font-size": ".875rem",
                "font-weight": "700",
                "padding": ".4em .75em",
                "border-radius": "999px",
            },
        )
    )
    statuses = {STATUS_RENAMES.get(k, k): v for k, v in charte["statuses"].items()}
    for prefix, items in (("ch", charte["channels"]), ("st", statuses)):
        for key, c in items.items():
            out.append(
                block(f".badge-{prefix}-{key}", {"background-color": c["solid"], "color": c["on"]})
            )
            out.append(
                block(
                    f".badge-{prefix}-{key}-soft",
                    {"background-color": c["soft"], "color": c["ink"]},
                )
            )
            out.append(
                block(f".border-{prefix}-{key}", {"border-color": f"{c['solid']} !important"})
            )

    # Thème sombre de la cuisine (écran TV, lisible à 2 m) : <html data-bs-theme="dark">
    out.append(
        block(
            "[data-bs-theme=dark]",
            {
                "--bs-body-bg": dark["bg"],
                "--bs-body-bg-rgb": rgb(dark["bg"]),
                "--bs-body-color": dark["text"],
                "--bs-body-color-rgb": rgb(dark["text"]),
                "--bs-secondary-color": dark["text-muted"],
                "--bs-tertiary-bg": dark["surface-2"],
                "--bs-border-color": dark["border"],
                "--bs-heading-color": dark["text-brand"],
                "--bs-link-color": dark["text-brand"],
                "--bs-link-color-rgb": rgb(dark["text-brand"]),
            },
        )
    )
    out.append(
        block(
            "[data-bs-theme=dark] .card",
            {"--bs-card-bg": dark["surface"], "--bs-card-border-color": dark["border"]},
        )
    )
    for name, bg_key, hover_key, fg_key in (
        ("primary", "btn-primary", "btn-primary-hover", "on-btn-primary"),
        ("cta", "btn-cta", "btn-cta-hover", "on-btn-cta"),
    ):
        out.append(
            button(name, dark[bg_key], dark[fg_key], dark[hover_key], dark[hover_key]).replace(
                ".btn-", "[data-bs-theme=dark] .btn-"
            )
        )

    out.append(
        "@media (prefers-reduced-motion: reduce) {\n  *, *::before, *::after { animation-duration: .01ms !important; transition-duration: .01ms !important; }\n}\n"
    )
    return "\n".join(out)


def main() -> None:
    charte = json.loads(SRC.read_text(encoding="utf-8"))
    OUT.write_text(build(charte), encoding="utf-8")
    print(f"thème → {OUT.relative_to(BASE_DIR)}")


if __name__ == "__main__":
    main()

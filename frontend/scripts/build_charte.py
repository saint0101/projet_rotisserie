"""Génère frontend/scss/_charte.scss à partir de maquette/data/charte.json.

La maquette validée reste la source unique de la charte (couleurs, canaux,
statuts, thèmes). Lancer via `make charte` après toute modification de
maquette/tools/build_tokens.py.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "maquette" / "data" / "charte.json"
OUT = ROOT / "frontend" / "scss" / "_charte.scss"

# Q-22 : le statut interne « partie » de la maquette s'appelle EN_LIVRAISON dans l'application.
STATUS_RENAMES = {"partie": "en_livraison"}


def sass_map(name: str, data: dict[str, str]) -> str:
    rows = ",\n".join(f'  "{k}": {v}' for k, v in data.items())
    return f"${name}: (\n{rows}\n);\n"


def nested_map(name: str, data: dict[str, dict[str, str]], keys: tuple[str, ...]) -> str:
    rows = []
    for item, values in data.items():
        inner = ", ".join(f'"{k}": {values[k]}' for k in keys)
        rows.append(f'  "{item}": ({inner})')
    return f"${name}: (\n" + ",\n".join(rows) + "\n);\n"


def main() -> None:
    charte = json.loads(SRC.read_text(encoding="utf-8"))
    statuses = {STATUS_RENAMES.get(k, k): v for k, v in charte["statuses"].items()}
    parts = [
        "// GÉNÉRÉ par frontend/scripts/build_charte.py"
        " depuis maquette/data/charte.json : ne pas éditer.\n"
    ]
    for family, shades in charte["palette"].items():
        parts.append(sass_map(f"tr-{family}", shades))
    parts.append(nested_map("tr-channels", charte["channels"], ("solid", "on", "soft", "ink")))
    parts.append(nested_map("tr-statuses", statuses, ("solid", "on", "soft", "ink")))
    for theme, values in charte["themes"].items():
        parts.append(sass_map(f"tr-theme-{theme}", values))
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(f"charte → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Construit assets/icons/sprite.svg à partir de lucide-static (liste ICONS).
Usage HTML : <svg class="icon" aria-hidden="true"><use href="/assets/icons/sprite.svg#phone"/></svg>"""
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "node_modules/lucide-static/icons"
ICONS = """phone message-circle bike shopping-bag store pencil-line inbox flame bell-ring circle-check
triangle-alert circle-x wifi-off wifi delete check x plus minus search user user-plus lock lock-keyhole
chef-hat clock timer receipt wallet map-pin navigation send printer settings chart-column chart-line users
shield shield-check file-down tag percent package arrow-left arrow-right arrow-up arrow-down info circle-alert
banknote smartphone credit-card utensils copy repeat rotate-ccw log-out house list-filter calendar
volume-2 eye eye-off pencil trash-2 menu chevron-right chevron-down star history bell cloud-off
file-text download qr-code ban hand-coins truck landmark circle-help
phone-off map-pin-off user-x undo-2 thumbs-down package-check coins power""".split()
out = ['<svg xmlns="http://www.w3.org/2000/svg" style="display:none">']
for name in ICONS:
    svg = (SRC / f"{name}.svg").read_text()
    body = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S).group(1)
    body = re.sub(r"\s+", " ", body).strip()
    out.append(f'<symbol id="{name}" viewBox="0 0 24 24">{body}</symbol>')
out.append("</svg>")
(ROOT / "assets/icons/sprite.svg").write_text("\n".join(out))
print(len(ICONS), "icônes")

#!/usr/bin/env sh
# Recopie la charte de la maquette validée vers l'application :
# _charte.scss (couleurs, canaux, statuts, thèmes) + polices, logos, icônes, son.
# À relancer après toute modification de maquette/tools/build_tokens.py.
set -eu
cd "$(dirname "$0")/.."
python3 frontend/scripts/build_charte.py
cp maquette/assets/fonts/*.woff2 src/static/fonts/
cp maquette/assets/img/* src/static/img/
cp maquette/assets/icons/sprite.svg src/static/icons/
cp maquette/assets/sounds/* src/static/sounds/
echo "charte synchronisée depuis maquette/"

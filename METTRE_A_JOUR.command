#!/bin/bash
# Mise a jour sur Mac : depose le zip CUTREEL_vX.Y.Z.zip dans ce dossier, puis double-clic.
# DATA, models et _env ne sont jamais touches.
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"
pause_exit() { echo; read -r -p "Appuie sur Entree pour fermer." _; exit "${1:-1}"; }

ZIP="$(ls -t "$ROOT"/CUTREEL*.zip 2>/dev/null | head -n 1)"
if [ -z "$ZIP" ]; then
  echo "Aucun zip CUTREEL*.zip trouve dans ce dossier."
  pause_exit
fi

TMP="$ROOT/_env/update_tmp"
rm -rf "$TMP"; mkdir -p "$TMP"
unzip -q "$ZIP" -d "$TMP" || { echo "Zip illisible."; pause_exit; }
VF="$(find "$TMP" -name VERSION.txt | head -n 1)"
if [ -z "$VF" ]; then echo "VERSION.txt absent : ce n'est pas une version CUTREEL."; rm -rf "$TMP"; pause_exit; fi
SRC="$(dirname "$VF")"

NEW="$(tr -d '[:space:]' < "$VF")"
CURV="$(tr -d '[:space:]' < "$ROOT/VERSION.txt")"
NEWER="$(printf '%s\n%s\n' "$CURV" "$NEW" | sort -V | tail -n 1)"
if [ "$NEW" = "$CURV" ] || [ "$NEWER" != "$NEW" ]; then
  read -r -p "La version $NEW n'est pas plus recente que $CURV. Continuer ? (o/N) " A
  if [ "$A" != "o" ]; then rm -rf "$TMP"; exit 1; fi
fi

mkdir -p "$ROOT/_env/versions"
cp -f "$ZIP" "$ROOT/_env/versions/" || { echo "Echec de l'archivage du zip."; pause_exit; }
for d in src tools assets; do
  if [ -d "$SRC/$d" ]; then
    rm -rf "$ROOT/$d" && cp -R "$SRC/$d" "$ROOT/$d" || { echo "Echec de la copie de $d."; pause_exit; }
    find "$ROOT/$d" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null
  fi
done
for f in "$SRC"/*; do
  [ -f "$f" ] && cp -f "$f" "$ROOT/"
done
chmod +x "$ROOT"/*.command 2>/dev/null
rm -f "$ZIP"
rm -rf "$TMP"
echo "Mise a jour vers la version $NEW terminee. Relance LANCER.command."
pause_exit 0

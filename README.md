[English version](README.en.md)

# CUTREEL

Montage photo « sujet détouré puis fond qui se révèle », avec interface web locale et export MP4.

## Fonctionnalités

- Principe du montage : la photo 1 est affichée, le sujet détouré de la photo 2 apparaît par-dessus, reste un instant, puis le fond de la photo 2 se révèle. Le sujet de la photo 3 se pose ensuite sur la photo 2, et ainsi de suite.
- Détourage automatique avec BiRefNet lite (ONNX), avec un secours GrabCut (OpenCV).
- Éditeur de masque au pinceau (Ajouter / Gommer, zoom, déplacement, annulation).
- 6 effets d'entrée et 7 effets de révélation du fond.
- Durées réglables globalement et photo par photo (sujet affiché, révélation du fond, pause photo).
- Rampe globale d'accélération ou de décélération (progressive ou linéaire) et durée cible qui met les durées à l'échelle.
- Option de boucle : le sujet de la photo 1 revient en fin de montage, la dernière image est identique à la première.
- Audio : MP3, WAV, M4A, AAC, OGG, FLAC, avec début d'extrait, fondus et volume. L'audio est coupé à la fin de la vidéo.
- Formats 9:16, 1:1, 4:5 et 16:9.
- Aperçu image par image à n'importe quel instant, et mini rendu vidéo rapide.
- Export MP4 H.264.
- Fonctionnement local : le serveur écoute sur `127.0.0.1` et aucune photo n'est envoyée en ligne. Seul le modèle de détourage est téléchargé au premier lancement.
- Sauvegarde automatique du projet.

## Installation

Aucune installation préalable n'est nécessaire. Python et les dépendances sont installés dans le dossier `_env` du projet, rien n'est écrit en dehors du dossier.

### Windows

1. Dézipper `CUTREEL_vX.Y.Z.zip` à l'emplacement voulu (le dossier devient le dossier du projet).
2. Double-clic sur `LANCER.bat`. Au premier lancement, un Python 3.12 portable (paquet NuGet) et les dépendances sont installés dans `_env\`.
3. Si SmartScreen affiche un avertissement : Informations complémentaires, puis Exécuter quand même (une seule fois).

### Mac

1. Dézipper l'archive.
2. Clic droit puis Ouvrir sur `LANCER.command` (première fois seulement, à cause de Gatekeeper).
3. Si Python 3.12 ou plus récent est absent, un Python portable est installé dans `_env/uvpython` (via uv). En cas d'échec du téléchargement : https://www.python.org/downloads/macos/. L'environnement est créé dans `_env/venv`.
4. Option d'accélération Apple Silicon : lancer avec `CUTREEL_COREML=1` (à tester, CPU par défaut).

Au premier lancement, le modèle de détourage (BiRefNet lite, 224 Mo) est téléchargé dans `models/`. Compter 5 à 10 minutes pour l'ensemble.

### Mise à jour

- Windows : glisser le nouveau zip sur `DEPOSER_LE_ZIP_ICI.bat`.
- Mac : déposer le zip dans le dossier du projet, puis double-clic sur `METTRE_A_JOUR.command`.
- La mise à jour ne touche jamais `DATA`, `models` ni `_env`. Ne pas écraser le dossier à la main : cela supprimerait `DATA`.

### Déplacer le dossier

Si le dossier du projet est déplacé, supprimer `_env` : il sera recréé au prochain lancement.

## Utilisation

1. Lancer `LANCER.bat` (Windows) ou `LANCER.command` (Mac). Le navigateur s'ouvre sur `http://127.0.0.1:8765` (un autre port est choisi s'il est occupé).
2. Ajouter les photos avec « + Photos » ou par glisser-déposer. L'ordre de la liste est l'ordre du montage, on le modifie en glissant les éléments.
3. Le détourage démarre automatiquement. Le bouton « Masque » permet de retoucher au pinceau (molette : zoom, Alt + glisser : déplacer, Ctrl+Z : annuler, X : changer d'outil).
4. Régler à droite les durées, la rampe globale, les effets, le contour et l'audio.
5. Utiliser le curseur sous l'aperçu pour voir l'image exacte à un instant donné, ou « Aperçu vidéo » pour un mini rendu rapide.
6. « Exporter MP4 » : le fichier final est écrit dans `DATA/output`.

Ligne de commande (depuis `src/`) : `python main.py [--port 8765] [--no-browser]`.

Un autre modèle ONNX (BEN2, BiRefNet complet, etc.) peut être copié dans `models/`, puis choisi dans « Détourage IA » après rechargement de la page. Le modèle doit prendre en entrée une image RGB normalisée ImageNet et produire un masque (logits ou probabilités).

Test rapide : `python tools/selftest.py` avec le Python de `_env` génère des photos synthétiques et produit un aperçu MP4 dans `_env/selftest`.

## Structure du projet

```
src/main.py            point d'entrée (serveur local)
src/cutreel/           détourage, timeline, rendu, projet, serveur
src/cutreel/web/       interface (index.html, app.js, style.css)
tools/                 scripts de lancement, mise à jour et test
LANCER.bat / .command  lancement Windows / Mac
DATA/                  projet, vidéos exportées, journaux (créé à l'usage)
models/                modèles ONNX de détourage
_env/                  Python et dépendances (créé au premier lancement)
```

## Licence

MIT.

## Auteur

Yann PHILIPPE - FLOWIM

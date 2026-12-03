# Installation CUTREEL

## Windows
1. Dézipper `CUTREEL_vX.Y.Z.zip` où tu veux (le dossier devient le dossier du projet).
2. Double-clic sur `LANCER.bat`. Au premier lancement : Python 3.12 portable (paquet NuGet) et dépendances installés dans `_env\`. Rien n'est écrit hors du dossier du projet.
3. Le modèle de détourage (BiRefNet lite, 224 Mo) se télécharge tout seul dans `models\` au premier lancement.
4. Windows peut afficher un avertissement SmartScreen sur `LANCER.bat` : Informations complémentaires, puis Exécuter quand même (une seule fois).

## Mac
1. Rien à installer : si Python 3.12+ est absent, `LANCER.command` installe un Python portable dans `_env/uvpython` (via uv) (si le téléchargement échoue : https://www.python.org/downloads/macos/).
2. Dézipper, puis clic droit > Ouvrir sur `LANCER.command` (Gatekeeper, 1re fois seulement).
3. L'environnement est créé dans `_env/venv`. Rien n'est écrit hors du dossier du projet.
4. Le modèle de détourage se télécharge tout seul dans `models/` au premier lancement.
5. Option accélération Apple Silicon : lancer avec `CUTREEL_COREML=1` (à tester, CPU par défaut).

## Mise à jour
- Windows : glisser le nouveau zip sur `DEPOSER_LE_ZIP_ICI.bat`.
- Mac : déposer le zip dans le dossier du projet, double-clic sur `METTRE_A_JOUR.command`.
- Ne jamais écraser le dossier à la main avec le Finder : cela supprimerait `DATA`.

## Déplacer le dossier
Si tu déplaces le dossier du projet, supprime `_env` : il sera recréé au prochain lancement (`DATA` et `models` sont conservés).

## Fichiers à ne jamais toucher / supprimer
`DATA\` (projet, vidéos), `models\` (modèles IA), `_env\` (Python, dépendances).

## Autre modèle de détourage (BEN2, BiRefNet complet...)
Copier le fichier `.onnx` dans `models\`, recharger la page, le choisir dans « Détourage IA ».
Convention attendue : entrée image RGB normalisée ImageNet (taille lue dans le modèle), sortie masque (logits ou probabilités).

## Test rapide
`_env\...\python tools\selftest.py` : génère des photos synthétiques et produit un aperçu MP4 (écrit dans `_env\selftest`).

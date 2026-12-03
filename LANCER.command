#!/bin/bash
# CUTREEL - lancement sur Mac. Tout reste dans le dossier du projet (_env).
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"
ENVDIR="$ROOT/_env"
mkdir -p "$ENVDIR/tmp" "$ENVDIR/pipcache" "$ENVDIR/pycache"
export TMPDIR="$ENVDIR/tmp"
export PIP_CACHE_DIR="$ENVDIR/pipcache"
export PYTHONPYCACHEPREFIX="$ENVDIR/pycache"
export PYTHONNOUSERSITE=1
export PYTHONUTF8=1
export PIP_DISABLE_PIP_VERSION_CHECK=1

pause_exit() { echo; read -r -p "Appuie sur Entree pour fermer." _; exit 1; }
alt_msg() {
  echo
  echo "Alternative : installe Python 3.12 ou plus recent depuis"
  echo "https://www.python.org/downloads/macos/ puis relance ce fichier."
}
is_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1; }

# 1) Python deja present (Python portable du projet, puis Python du systeme)
PY=""
if [ -f "$ENVDIR/python.path" ]; then
  c="$(cat "$ENVDIR/python.path")"
  if [ -x "$c" ] && is_ok "$c"; then PY="$c"; fi
fi
if [ -z "$PY" ]; then
  for c in python3.12 python3.13 python3 python3.14; do
    P="$(command -v "$c" 2>/dev/null)" || continue
    # /usr/bin/python3 = installateur Apple (3.9) : on l'ignore, il ouvre une fenetre d'installation
    [ "$P" = "/usr/bin/python3" ] && continue
    if is_ok "$P"; then PY="$P"; break; fi
  done
fi

# 2) Sinon : Python portable installe dans _env avec uv (aucune installation systeme)
if [ -z "$PY" ]; then
  echo "Python 3.12+ introuvable : installation automatique d'un Python portable (dans _env)..."
  case "$(uname -m)" in
    arm64) TRIPLE="aarch64-apple-darwin" ;;
    *)     TRIPLE="x86_64-apple-darwin" ;;
  esac
  UV="$ENVDIR/bin/uv"
  if [ ! -x "$UV" ]; then
    mkdir -p "$ENVDIR/bin" "$ENVDIR/uvdl"
    URL="https://github.com/astral-sh/uv/releases/latest/download/uv-$TRIPLE.tar.gz"
    echo "Telechargement de l'installeur Python : $URL"
    curl -fL --progress-bar "$URL" -o "$ENVDIR/uvdl/uv.tar.gz"
    RC=$?
    if [ $RC -ne 0 ]; then
      echo "Echec du telechargement (code curl $RC). Verifie ta connexion internet / VPN."
      alt_msg; pause_exit
    fi
    tar -xzf "$ENVDIR/uvdl/uv.tar.gz" -C "$ENVDIR/uvdl" || { echo "Echec de l'extraction."; alt_msg; pause_exit; }
    UVBIN="$(find "$ENVDIR/uvdl" -type f -name uv | head -n 1)"
    if [ -z "$UVBIN" ]; then echo "Fichier uv introuvable dans l'archive."; alt_msg; pause_exit; fi
    cp "$UVBIN" "$UV" && chmod +x "$UV"
    rm -rf "$ENVDIR/uvdl"
  fi
  export UV_PYTHON_INSTALL_DIR="$ENVDIR/uvpython"
  export UV_CACHE_DIR="$ENVDIR/uvcache"
  export UV_PYTHON_PREFERENCE=only-managed
  export UV_NO_CONFIG=1
  "$UV" python install 3.12 || { echo "Echec de l'installation de Python."; alt_msg; pause_exit; }
  PY="$("$UV" python find 3.12)"
  if [ -z "$PY" ] || [ ! -x "$PY" ]; then echo "Python portable introuvable apres installation."; alt_msg; pause_exit; fi
  echo "$PY" > "$ENVDIR/python.path"
fi

# 3) Environnement virtuel + dependances
VENV="$ENVDIR/venv"
if [ ! -x "$VENV/bin/python" ]; then
  echo "Premier lancement : creation de l'environnement (dans _env)..."
  "$PY" -m venv "$VENV" || { echo "Echec de la creation du venv."; pause_exit; }
fi

STAMP="$ENVDIR/req.sha"
CUR="$(shasum -a 256 requirements.txt | cut -d' ' -f1)"
if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$CUR" ]; then
  echo "Installation des dependances (une seule fois, quelques minutes)..."
  "$VENV/bin/python" -m pip install --only-binary=:all: --no-cache-dir -r requirements.txt || { echo "Echec de pip."; pause_exit; }
  echo "$CUR" > "$STAMP"
fi

"$VENV/bin/python" src/main.py
STATUS=$?
if [ $STATUS -ne 0 ]; then pause_exit; fi

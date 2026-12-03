import os
from pathlib import Path

ROOT = Path(os.environ.get("CUTREEL_ROOT") or Path(__file__).resolve().parents[2])
DATA = Path(os.environ.get("CUTREEL_DATA") or (ROOT / "DATA"))
MODELS = Path(os.environ.get("CUTREEL_MODELS") or (ROOT / "models"))
WEB = Path(__file__).resolve().parent / "web"

PROJECT = DATA / "project"
PHOTOS = PROJECT / "photos"
THUMBS = PROJECT / "thumbs"
MASKS = PROJECT / "masks"
AUDIO_DIR = PROJECT / "audio"
OUTPUT = DATA / "output"
LOGS = DATA / "LOGS"


def ensure():
    for p in (PHOTOS, THUMBS, MASKS, AUDIO_DIR, OUTPUT, LOGS, MODELS):
        p.mkdir(parents=True, exist_ok=True)

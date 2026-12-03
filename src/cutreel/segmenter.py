"""Détourage automatique : modèles ONNX (BiRefNet, BEN2...) + secours GrabCut."""
import os
import ssl
import threading
import urllib.request

import cv2
import numpy as np

from . import paths

GRABCUT = "grabcut"

CATALOG = [
    {
        "id": "birefnet_lite",
        "file": "BiRefNet_lite.onnx",
        "label": "BiRefNet lite (224 Mo)",
        "url": "https://huggingface.co/onnx-community/BiRefNet_lite/resolve/main/onnx/model.onnx",
        "size_mb": 224,
    }
]

MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)

_lock = threading.Lock()
_run_lock = threading.Lock()
_sessions = {}
_dl = {"state": "idle", "file": None, "done": 0, "total": 0, "error": None}


def download_status():
    return dict(_dl)


def available_models():
    paths.MODELS.mkdir(parents=True, exist_ok=True)
    return sorted(p.name for p in paths.MODELS.glob("*.onnx"))


def _ssl_context():
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def start_download(entry_id):
    entry = next((e for e in CATALOG if e["id"] == entry_id), None)
    if entry is None:
        raise ValueError("Modele inconnu")
    if _dl["state"] == "running":
        return
    _dl.update(state="running", file=entry["file"], done=0, total=0, error=None)
    threading.Thread(target=_download, args=(entry,), daemon=True).start()


def ensure_default_model():
    """Au lancement : si aucun modele n'est present, demarre le telechargement du modele par defaut."""
    if not available_models():
        try:
            start_download(CATALOG[0]["id"])
        except Exception:  # noqa: BLE001
            pass


def _download(entry):
    dest = paths.MODELS / entry["file"]
    part = dest.with_name(dest.name + ".part")
    try:
        paths.MODELS.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(entry["url"], headers={"User-Agent": "CUTREEL/1.0"})
        with urllib.request.urlopen(req, timeout=60, context=_ssl_context()) as r, open(part, "wb") as f:
            _dl["total"] = int(r.headers.get("Content-Length") or 0)
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
                _dl["done"] += len(b)
        if _dl["total"] and _dl["done"] != _dl["total"]:
            raise IOError("Telechargement incomplet")
        os.replace(part, dest)
        _dl["state"] = "done"
    except Exception as e:  # noqa: BLE001
        _dl.update(state="error", error=str(e))
        try:
            part.unlink()
        except OSError:
            pass


def _providers():
    import onnxruntime as ort

    av = ort.get_available_providers()
    order = []
    if "CUDAExecutionProvider" in av:
        order.append("CUDAExecutionProvider")
    if os.environ.get("CUTREEL_COREML") == "1" and "CoreMLExecutionProvider" in av:
        order.append("CoreMLExecutionProvider")
    order.append("CPUExecutionProvider")
    return order


def _session(file):
    with _lock:
        s = _sessions.get(file)
        if s is None:
            import onnxruntime as ort

            p = paths.MODELS / file
            if not p.exists():
                raise FileNotFoundError(file)
            so = ort.SessionOptions()
            so.log_severity_level = 3
            s = ort.InferenceSession(str(p), sess_options=so, providers=_providers())
            _sessions[file] = s
        return s


def _grabcut(rgb):
    h, w = rgb.shape[:2]
    sc = 640.0 / max(h, w)
    sw, sh = max(8, int(w * sc)), max(8, int(h * sc))
    small = cv2.resize(rgb, (sw, sh), interpolation=cv2.INTER_AREA)
    bgr = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)
    mask = np.zeros((sh, sw), np.uint8)
    rect = (int(sw * 0.06), int(sh * 0.06), int(sw * 0.88), int(sh * 0.88))
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(bgr, mask, rect, bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
    m = np.where((mask == 1) | (mask == 3), 255, 0).astype(np.uint8)
    m = cv2.GaussianBlur(m, (0, 0), 1.5)
    return cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)


def segment(rgb, model):
    """rgb : uint8 (H, W, 3). Retourne un masque uint8 (H, W), 255 = sujet."""
    if not model or model == GRABCUT:
        return _grabcut(rgb)
    sess = _session(model)
    inp = sess.get_inputs()[0]
    shp = inp.shape
    th = shp[2] if len(shp) == 4 and isinstance(shp[2], int) else 1024
    tw = shp[3] if len(shp) == 4 and isinstance(shp[3], int) else 1024
    h, w = rgb.shape[:2]
    x = cv2.resize(rgb, (tw, th), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
    x = ((x - MEAN) / STD).transpose(2, 0, 1)[None]
    dtype = np.float16 if "float16" in inp.type else np.float32
    x = np.ascontiguousarray(x, dtype=dtype)
    with _run_lock:
        out = sess.run(None, {inp.name: x})[0]
    out = np.squeeze(np.asarray(out)).astype(np.float32)
    if out.ndim == 3:
        out = out[0]
    if out.min() < 0.0 or out.max() > 1.0:
        out = 1.0 / (1.0 + np.exp(-out))
    out = cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)

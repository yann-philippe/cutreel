"""Projet unique, auto-sauvegardé dans DATA/project."""
import copy
import io
import json
import os
import threading
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

from . import VERSION, media, paths, segmenter, timeline

ENTRIES = ["pop", "zoom", "slide", "fade", "flash", "cut"]
DIRS = ["bottom", "top", "left", "right"]
REVEALS = ["fade", "up", "down", "left", "right", "iris", "cut"]

DEFAULT_SETTINGS = {
    "format": "9:16",
    "fps": 30,
    "fit": "cover",
    "cut_dur": 0.6,
    "reveal_dur": 0.4,
    "hold_dur": 0.0,
    "intro_dur": 0.8,
    "end_hold": 1.0,
    "entry": "pop",
    "entry_dir": "bottom",
    "reveal": "iris",
    "shadow": 0.4,
    "grow": 0.0,
    "feather": 1.5,
    "ramp_mode": "none",
    "ramp_factor": 3.0,
    "ramp_curve": "expo",
    "target_duration": 0.0,
    "loop": False,
    "model": "BiRefNet_lite.onnx",
}

SPECS = {
    "format": ("choice", ["9:16", "1:1", "4:5", "16:9"]),
    "fps": ("intchoice", [24, 30, 60]),
    "fit": ("choice", ["cover", "contain"]),
    "cut_dur": ("float", 0.05, 10.0),
    "reveal_dur": ("float", 0.0, 10.0),
    "hold_dur": ("float", 0.0, 10.0),
    "intro_dur": ("float", 0.0, 10.0),
    "end_hold": ("float", 0.0, 20.0),
    "entry": ("choice", ENTRIES),
    "entry_dir": ("choice", DIRS),
    "reveal": ("choice", REVEALS),
    "shadow": ("float", 0.0, 1.0),
    "grow": ("float", -30.0, 30.0),
    "feather": ("float", 0.0, 30.0),
    "ramp_mode": ("choice", ["none", "accel", "decel"]),
    "ramp_factor": ("float", 1.0, 10.0),
    "ramp_curve": ("choice", ["linear", "expo"]),
    "target_duration": ("float", 0.0, 600.0),
    "loop": ("bool",),
    "model": ("str",),
}

PHOTO_SPECS = {
    "cut_dur": ("optfloat", 0.05, 10.0),
    "reveal_dur": ("optfloat", 0.0, 10.0),
    "hold_dur": ("optfloat", 0.0, 10.0),
    "entry": ("optchoice", ENTRIES),
    "entry_dir": ("optchoice", DIRS),
    "reveal": ("optchoice", REVEALS),
}

AUDIO_SPECS = {
    "start": ("float", 0.0, 3600.0),
    "fade_in": ("float", 0.0, 30.0),
    "fade_out": ("float", 0.0, 30.0),
    "volume": ("float", 0.0, 2.0),
}

AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


def _coerce(spec, v):
    kind = spec[0]
    if kind in ("optfloat", "optchoice") and v in (None, ""):
        return None
    if kind in ("float", "optfloat"):
        x = float(v)
        return min(max(x, spec[1]), spec[2])
    if kind in ("choice", "optchoice"):
        if v not in spec[1]:
            raise ValueError(f"valeur invalide : {v}")
        return v
    if kind == "intchoice":
        x = int(v)
        if x not in spec[1]:
            raise ValueError(f"valeur invalide : {v}")
        return x
    if kind == "bool":
        return bool(v)
    return str(v)


class Project:
    def __init__(self):
        paths.ensure()
        self.lock = threading.RLock()
        self.state = self._fresh()
        self.load()

    @staticmethod
    def _fresh():
        return {"version": 1, "photos": [], "settings": copy.deepcopy(DEFAULT_SETTINGS), "audio": None}

    @staticmethod
    def _file():
        return paths.PROJECT / "project.json"

    def load(self):
        f = self._file()
        if not f.exists():
            return
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            st = self._fresh()
            st["settings"].update({k: v for k, v in d.get("settings", {}).items() if k in DEFAULT_SETTINGS})
            st["photos"] = [p for p in d.get("photos", []) if (paths.PHOTOS / f"{p['id']}.jpg").exists()]
            for p in st["photos"]:
                for k in PHOTO_SPECS:
                    p.setdefault(k, None)
                p.setdefault("mask_v", 0)
            st["audio"] = d.get("audio")
            self.state = st
        except Exception:  # noqa: BLE001
            try:
                f.replace(f.with_suffix(".corrompu.json"))
            except OSError:
                pass

    def save(self):
        with self.lock:
            paths.PROJECT.mkdir(parents=True, exist_ok=True)
            tmp = self._file().with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self._file())

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.state)

    def public_state(self):
        st = self.snapshot()
        for p in st["photos"]:
            p["has_mask"] = p.get("mask_v", 0) > 0
        segs, total = timeline.build(st)
        st["timeline"] = {
            "total": round(total, 3),
            "segs": [{"kind": s.kind, "k": s.k, "t0": round(s.t0, 3), "dur": round(s.dur, 3)} for s in segs],
        }
        st["models"] = {
            "files": segmenter.available_models(),
            "catalog": segmenter.CATALOG,
            "download": segmenter.download_status(),
        }
        st["app_version"] = VERSION
        return st

    # ---- photos
    def get_photo(self, pid):
        with self.lock:
            return next((p for p in self.state["photos"] if p["id"] == pid), None)

    def add_photo(self, name, data):
        img = Image.open(io.BytesIO(data))
        img.load()
        icc = img.info.get("icc_profile")
        img = ImageOps.exif_transpose(img)
        if icc:
            try:
                src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
                dst = ImageCms.createProfile("sRGB")
                img = ImageCms.profileToProfile(img, src, dst, outputMode="RGB")
            except Exception:  # noqa: BLE001
                pass
        img = img.convert("RGB")
        img.thumbnail((2560, 2560), Image.LANCZOS)
        pid = uuid.uuid4().hex[:10]
        img.save(paths.PHOTOS / f"{pid}.jpg", quality=95, subsampling=0)
        th = img.copy()
        th.thumbnail((480, 480), Image.LANCZOS)
        th.save(paths.THUMBS / f"{pid}.jpg", quality=85)
        photo = {
            "id": pid,
            "name": Path(name or "photo").name,
            "w": img.width,
            "h": img.height,
            "mask_v": 0,
        }
        for k in PHOTO_SPECS:
            photo[k] = None
        with self.lock:
            self.state["photos"].append(photo)
            self.save()
        return photo

    def remove_photo(self, pid):
        with self.lock:
            self.state["photos"] = [p for p in self.state["photos"] if p["id"] != pid]
            self.save()
        for d, ext in ((paths.PHOTOS, "jpg"), (paths.THUMBS, "jpg"), (paths.MASKS, "png")):
            try:
                (d / f"{pid}.{ext}").unlink()
            except OSError:
                pass

    def reorder(self, order):
        with self.lock:
            by_id = {p["id"]: p for p in self.state["photos"]}
            new = [by_id[i] for i in order if i in by_id]
            new += [p for p in self.state["photos"] if p["id"] not in order]
            self.state["photos"] = new
            self.save()

    def patch_photo(self, pid, d):
        with self.lock:
            p = self.get_photo(pid)
            if p is None:
                raise KeyError(pid)
            for k, v in d.items():
                if k in PHOTO_SPECS:
                    p[k] = _coerce(PHOTO_SPECS[k], v)
            self.save()

    # ---- masques
    def run_segmentation(self, pid, model):
        if self.get_photo(pid) is None:
            raise KeyError(pid)
        img = np.asarray(Image.open(paths.PHOTOS / f"{pid}.jpg").convert("RGB"))
        m = segmenter.segment(img, model)
        Image.fromarray(m).save(paths.MASKS / f"{pid}.png")
        with self.lock:
            p = self.get_photo(pid)
            if p is not None:
                p["mask_v"] = p.get("mask_v", 0) + 1
                self.save()

    def save_mask(self, pid, png_bytes):
        p = self.get_photo(pid)
        if p is None:
            raise KeyError(pid)
        m = Image.open(io.BytesIO(png_bytes)).convert("L")
        if m.size != (p["w"], p["h"]):
            m = m.resize((p["w"], p["h"]), Image.BILINEAR)
        m.save(paths.MASKS / f"{pid}.png")
        with self.lock:
            p["mask_v"] = p.get("mask_v", 0) + 1
            self.save()

    # ---- réglages
    def patch_settings(self, d):
        with self.lock:
            for k, v in d.items():
                if k in SPECS:
                    self.state["settings"][k] = _coerce(SPECS[k], v)
            self.save()

    # ---- audio
    def set_audio(self, name, data):
        ext = Path(name or "").suffix.lower()
        if ext not in AUDIO_EXT:
            ext = ".mp3"
        self.clear_audio()
        dest = paths.AUDIO_DIR / f"audio{ext}"
        dest.write_bytes(data)
        dur = media.probe_duration(dest)
        with self.lock:
            self.state["audio"] = {
                "name": Path(name or "audio").name,
                "file": dest.name,
                "duration": dur,
                "start": 0.0,
                "fade_in": 0.0,
                "fade_out": 1.0,
                "volume": 1.0,
            }
            self.save()

    def clear_audio(self):
        with self.lock:
            a = self.state.get("audio")
            self.state["audio"] = None
            self.save()
        for f in paths.AUDIO_DIR.glob("audio.*"):
            try:
                f.unlink()
            except OSError:
                pass
        return a

    def patch_audio(self, d):
        with self.lock:
            a = self.state.get("audio")
            if a is None:
                raise KeyError("audio")
            for k, v in d.items():
                if k in AUDIO_SPECS:
                    a[k] = _coerce(AUDIO_SPECS[k], v)
            self.save()

    def reset(self):
        with self.lock:
            for p in list(self.state["photos"]):
                self.remove_photo(p["id"])
            self.clear_audio()
            keep_model = self.state["settings"].get("model")
            self.state = self._fresh()
            if keep_model:
                self.state["settings"]["model"] = keep_model
            self.save()


PROJECT = Project()

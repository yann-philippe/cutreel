"""Rendu des frames (numpy/OpenCV) et encodage vidéo (ffmpeg)."""
import collections
import io
import math
import subprocess
import threading

import cv2
import numpy as np
from PIL import Image

from . import imaging, media, paths, timeline

PREVIEW_MAX = 640


class Cancelled(Exception):
    pass


def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def ease_out_cubic(p):
    return 1.0 - (1.0 - p) ** 3


def ease_out_back(p, c=1.70158):
    p -= 1.0
    return 1.0 + (c + 1.0) * p ** 3 + c * p ** 2


def ease_in_out(p):
    return p * p * (3.0 - 2.0 * p)


class Asset:
    """Éléments pré-calculés d'une photo à la taille du canevas."""

    def __init__(self, full, alpha, shadow):
        self.full = full
        self.alpha = alpha
        self.shadow = shadow
        h, w = alpha.shape
        self.W, self.H = w, h
        ys, xs = np.nonzero(alpha > 0.5)
        if len(xs) == 0:
            self.bbox = (0, 0, w, h)
            self.centroid = (w / 2.0, h / 2.0)
        else:
            self.bbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
            self.centroid = (float(xs.mean()), float(ys.mean()))
        a_total = alpha + shadow * (1.0 - alpha)
        self.layer4 = np.empty((h, w, 4), np.float32)
        self.layer4[..., :3] = full.astype(np.float32) * alpha[..., None]
        self.layer4[..., 3] = a_total
        self._dist = None

    def dist(self):
        if self._dist is None:
            ys = np.arange(self.H, dtype=np.float32)[:, None]
            xs = np.arange(self.W, dtype=np.float32)[None, :]
            cx, cy = self.centroid
            d = np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2)
            rmax = max(
                math.hypot(cx, cy),
                math.hypot(self.W - cx, cy),
                math.hypot(cx, self.H - cy),
                math.hypot(self.W - cx, self.H - cy),
            )
            self._dist = (d / max(rmax, 1.0)).astype(np.float32)
        return self._dist


def build_asset(photo, settings, W, H):
    img = np.asarray(Image.open(paths.PHOTOS / f"{photo['id']}.jpg").convert("RGB"))
    full = imaging.fit_rgb(img, W, H, settings["fit"])
    mp = paths.MASKS / f"{photo['id']}.png"
    if mp.exists():
        m = np.asarray(Image.open(mp).convert("L"))
        m = imaging.fit_mask(m, W, H, settings["fit"])
    else:
        m = np.full((H, W), 255, np.uint8)
    ref = min(W, H) / 1080.0
    alpha = imaging.refine_mask(m, settings["grow"] * ref, settings["feather"] * ref)
    shadow = imaging.make_shadow(alpha, settings["shadow"], W, H)
    return Asset(full, alpha, shadow)


class AssetCache:
    def __init__(self, cap=6):
        self.cap = cap
        self._d = collections.OrderedDict()
        self._lock = threading.Lock()

    def get(self, key, builder):
        with self._lock:
            if key in self._d:
                self._d.move_to_end(key)
                return self._d[key]
        val = builder()
        with self._lock:
            self._d[key] = val
            self._d.move_to_end(key)
            while len(self._d) > self.cap:
                self._d.popitem(last=False)
        return val


SHARED_CACHE = AssetCache(cap=6)


class Renderer:
    def __init__(self, state, scale=1.0, fps=None, cache=None):
        self.s = state["settings"]
        self.photos = state["photos"]
        self.W, self.H = imaging.canvas_size(self.s["format"], scale)
        self.fps = int(fps or self.s["fps"])
        self.segs, self.total = timeline.build(state)
        self.starts = timeline.starts_of(self.segs)
        self.cache = cache or SHARED_CACHE
        self._static_key = None
        self._static_frame = None

    def n_frames(self):
        return max(1, int(math.ceil(self.total * self.fps - 1e-9)))

    def asset(self, k):
        p = self.photos[k]
        s = self.s
        key = (p["id"], p.get("mask_v", 0), self.W, self.H, s["fit"], s["grow"], s["feather"], s["shadow"])
        return self.cache.get(key, lambda: build_asset(p, s, self.W, self.H))

    # ---- frames
    def frame(self, t):
        if not self.segs:
            return np.zeros((self.H, self.W, 3), np.uint8)
        sg = self.segs[timeline.seg_index(self.starts, t)]
        lt = max(0.0, t - sg.t0)
        if sg.kind in ("intro", "hold", "end"):
            return self.asset(sg.k).full
        if sg.kind == "cut":
            return self._cut(sg, lt)
        return self._reveal(sg, lt)

    def _entry(self, sg, A, p):
        """Retourne (matrice 2x3 ou None, gain alpha, flash)."""
        cx, cy = A.centroid
        x0, y0, x1, y1 = A.bbox
        W, H = self.W, self.H
        e = sg.entry
        if p >= 1.0 or e == "cut":
            return None, 1.0, 0.0
        if e == "pop":
            s = 0.55 + 0.45 * ease_out_back(p)
            return np.float32([[s, 0, cx - s * cx], [0, s, cy - s * cy]]), clamp01(p / 0.35), 0.0
        if e == "zoom":
            s = 1.0 + 0.6 * (1.0 - ease_out_cubic(p))
            return np.float32([[s, 0, cx - s * cx], [0, s, cy - s * cy]]), clamp01(p / 0.5), 0.0
        if e == "slide":
            k = 1.0 - ease_out_cubic(p)
            dx = dy = 0.0
            if sg.entry_dir == "bottom":
                dy = (H - y0) * k
            elif sg.entry_dir == "top":
                dy = -y1 * k
            elif sg.entry_dir == "left":
                dx = -x1 * k
            else:
                dx = (W - x0) * k
            return np.float32([[1, 0, dx], [0, 1, dy]]), 1.0, 0.0
        if e == "fade":
            return None, ease_out_cubic(p), 0.0
        if e == "flash":
            s = 1.0 + 0.08 * (1.0 - ease_out_cubic(p))
            m = np.float32([[s, 0, cx - s * cx], [0, s, cy - s * cy]])
            return m, 1.0, 0.85 * (1.0 - p) ** 2
        return None, 1.0, 0.0

    def _cut(self, sg, lt):
        ed = 0.0 if sg.entry == "cut" else min(0.35, 0.7 * sg.dur)
        p = 1.0 if ed <= 0 else clamp01(lt / ed)
        key = ("cut", sg.idx) if p >= 1.0 else None
        if key is not None and key == self._static_key:
            return self._static_frame
        A = self.asset(sg.k)
        base = self.asset(sg.prev).full
        M, g, flash = self._entry(sg, A, p)
        layer = A.layer4
        if M is not None:
            layer = cv2.warpAffine(
                layer, M, (self.W, self.H), flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0),
            )
        if g < 1.0:
            layer = layer * np.float32(g)
        out = layer[..., :3] + base.astype(np.float32) * (1.0 - layer[..., 3:4])
        if flash > 0.0:
            out = out * (1.0 - flash) + 255.0 * flash
        fr = np.clip(out, 0, 255).astype(np.uint8)
        if key is not None:
            self._static_key, self._static_frame = key, fr
        return fr

    def _reveal_weight(self, style, e, A):
        """Poids du nouveau fond : scalaire ou tableau broadcastable (H, W, 1)."""
        f = 0.12
        if style == "cut":
            return np.float32(1.0)
        if style == "fade":
            return np.float32(e)
        if style in ("up", "down"):
            idx = np.arange(self.H, dtype=np.float32) / max(1, self.H - 1)
            c = 1.0 - idx if style == "up" else idx
            m = np.clip((e * (1 + f) - c) / f, 0.0, 1.0)
            return m[:, None, None].astype(np.float32)
        if style in ("left", "right"):
            idx = np.arange(self.W, dtype=np.float32) / max(1, self.W - 1)
            c = 1.0 - idx if style == "left" else idx
            m = np.clip((e * (1 + f) - c) / f, 0.0, 1.0)
            return m[None, :, None].astype(np.float32)
        d = A.dist()
        m = np.clip((e * (1 + f) - d) / f, 0.0, 1.0)
        return m[..., None].astype(np.float32)

    def _reveal(self, sg, lt):
        p = clamp01(lt / sg.dur) if sg.dur > 0 else 1.0
        A = self.asset(sg.k)
        if p >= 1.0:
            return A.full
        base = self.asset(sg.prev).full.astype(np.float32)
        new = A.full.astype(np.float32)
        e = p if sg.reveal == "fade" else ease_in_out(p)
        w = self._reveal_weight(sg.reveal, e, A)
        mix = base + (new - base) * w
        sh = A.shadow * (1.0 - p)
        a_total = A.alpha + sh * (1.0 - A.alpha)
        out = A.layer4[..., :3] + mix * (1.0 - a_total)[..., None]
        return np.clip(out, 0, 255).astype(np.uint8)


def preview_scale(state):
    W, H = imaging.canvas_size(state["settings"]["format"])
    return PREVIEW_MAX / float(max(W, H))


def frame_jpeg(state, t):
    r = Renderer(state, preview_scale(state), int(state["settings"]["fps"]), SHARED_CACHE)
    if not r.photos:
        return None
    t = max(0.0, min(float(t), max(r.total - 1e-6, 0.0)))
    fr = r.frame(t)
    buf = io.BytesIO()
    Image.fromarray(fr).save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _tail(path, n=600):
    try:
        return path.read_bytes()[-n:].decode("utf-8", "ignore").strip()
    except OSError:
        return ""


def render_video(state, out_path, mode="final", progress=None, cancelled=None):
    s = state["settings"]
    if mode == "preview":
        scale = preview_scale(state)
        fps = min(int(s["fps"]), 20)
        cache = SHARED_CACHE
        preset, crf = "ultrafast", "30"
    else:
        scale = 1.0
        fps = int(s["fps"])
        cache = AssetCache(4)
        preset, crf = "veryfast", "18"

    r = Renderer(state, scale, fps, cache)
    if not r.photos:
        raise ValueError("Aucune photo dans le projet.")
    n = r.n_frames()
    total = r.total

    cmd = [
        media.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{r.W}x{r.H}", "-r", str(fps), "-i", "-",
    ]
    audio = state.get("audio")
    apath = paths.AUDIO_DIR / audio["file"] if audio else None
    if apath is not None and apath.exists():
        cmd += ["-ss", f"{float(audio['start']):.3f}", "-i", str(apath)]
        af = ["apad"]
        fi, fo, vol = float(audio["fade_in"]), float(audio["fade_out"]), float(audio["volume"])
        if fi > 0:
            af.append(f"afade=t=in:st=0:d={fi:.3f}")
        if fo > 0:
            af.append(f"afade=t=out:st={max(0.0, total - fo):.3f}:d={fo:.3f}")
        if abs(vol - 1.0) > 1e-3:
            af.append(f"volume={vol:.3f}")
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-af", ",".join(af)]
    else:
        cmd += ["-an"]
    cmd += [
        "-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "-t", f"{total:.3f}", str(out_path),
    ]

    log_path = paths.LOGS / "ffmpeg.log"
    paths.LOGS.mkdir(parents=True, exist_ok=True)
    log = open(log_path, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log,
                            creationflags=media.NOWIN)
    ok = False
    try:
        last, last_bytes = None, b""
        for i in range(n):
            if cancelled and cancelled():
                raise Cancelled()
            t = min(i / float(fps), max(total - 1e-6, 0.0))
            fr = r.frame(t)
            if fr is not last:
                last_bytes = np.ascontiguousarray(fr).tobytes()
                last = fr
            try:
                proc.stdin.write(last_bytes)
            except (BrokenPipeError, OSError):
                raise RuntimeError("ffmpeg s'est arrete : " + _tail(log_path))
            if progress and i % 3 == 0:
                progress((i + 1) / n)
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg a echoue : " + _tail(log_path))
        ok = True
    finally:
        if not ok:
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass
            try:
                out_path.unlink()
            except OSError:
                pass
        log.close()
    if progress:
        progress(1.0)
    return out_path

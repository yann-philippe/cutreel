"""Construction de la timeline : segments intro / cut / reveal / hold / end."""
import bisect
from dataclasses import dataclass


@dataclass
class Seg:
    kind: str
    k: int
    t0: float
    dur: float
    entry: str = "cut"
    entry_dir: str = "bottom"
    reveal: str = "fade"
    idx: int = 0
    prev: int = 0


def _eff(photo, settings, key):
    v = photo.get(key)
    return settings[key] if v is None else v


def ramp_scale(i, m, s):
    """Facteur de durée de l'élément i parmi m (rampe globale)."""
    mode = s["ramp_mode"]
    if mode == "none" or m <= 1:
        return 1.0
    f = max(1.0, float(s["ramp_factor"]))
    u = i / (m - 1)
    if s["ramp_curve"] == "expo":
        return f ** (-u) if mode == "accel" else f ** u
    end = 1.0 / f if mode == "accel" else f
    return 1.0 + u * (end - 1.0)


def build(state):
    s = state["settings"]
    photos = state["photos"]
    n = len(photos)
    if n == 0:
        return [], 0.0
    frame = 1.0 / float(s["fps"])
    intro = float(s["intro_dur"])
    end = float(s["end_hold"])

    loop = bool(s.get("loop")) and n > 1
    order = list(range(1, n)) + ([0] if loop else [])
    items = []
    for i, k in enumerate(order):
        p = photos[k]
        sc = ramp_scale(i, len(order), s)
        items.append([
            k,
            _eff(p, s, "cut_dur") * sc,
            _eff(p, s, "reveal_dur") * sc,
            _eff(p, s, "hold_dur") * sc,
        ])

    tgt = float(s.get("target_duration") or 0)
    if tgt > 0 and items:
        cur = sum(a + b + c for _, a, b, c in items)
        avail = tgt - intro - (0.0 if loop else end)
        if cur > 0 and avail > 0:
            f = avail / cur
            for it in items:
                it[1] *= f
                it[2] *= f
                it[3] *= f

    segs = []
    t = 0.0

    def add(kind, k, dur, minimum=0.0, photo=None, prev=None):
        nonlocal t
        if dur <= 1e-6:
            return
        dur = max(dur, minimum)
        sg = Seg(kind, k, t, dur, idx=len(segs), prev=(k - 1 if prev is None else prev))
        if photo is not None:
            sg.entry = _eff(photo, s, "entry")
            sg.entry_dir = _eff(photo, s, "entry_dir")
            sg.reveal = _eff(photo, s, "reveal")
        segs.append(sg)
        t += dur

    add("intro", 0, intro, frame)
    for k, cut, rev, hold in items:
        p = photos[k]
        pv = n - 1 if k == 0 else k - 1
        add("cut", k, cut, 2 * frame, p, pv)
        add("reveal", k, rev, frame, p, pv)
        add("hold", k, hold, frame, p, pv)
    if not loop:
        add("end", n - 1, end, frame)
    if not segs:
        add("intro", 0, frame, frame)
    return segs, t


def starts_of(segs):
    return [sg.t0 for sg in segs]


def seg_index(starts, t):
    i = bisect.bisect_right(starts, t) - 1
    return max(0, min(i, len(starts) - 1))

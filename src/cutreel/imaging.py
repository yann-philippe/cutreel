"""Opérations image : cadrage, affinage du masque, ombre portée."""
import cv2
import numpy as np

FORMATS = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "16:9": (1920, 1080),
}


def canvas_size(fmt, scale=1.0):
    w, h = FORMATS.get(fmt, FORMATS["9:16"])
    if scale != 1.0:
        w = max(2, int(round(w * scale / 2)) * 2)
        h = max(2, int(round(h * scale / 2)) * 2)
    return w, h


def _geom(w, h, W, H, mode):
    if mode == "contain":
        s = min(W / w, H / h)
        nw = max(1, min(W, round(w * s)))
        nh = max(1, min(H, round(h * s)))
        return nw, nh, (W - nw) // 2, (H - nh) // 2
    s = max(W / w, H / h)
    nw = max(W, round(w * s))
    nh = max(H, round(h * s))
    return nw, nh, (nw - W) // 2, (nh - H) // 2


def _resize(a, nw, nh):
    h, w = a.shape[:2]
    interp = cv2.INTER_AREA if (nw < w or nh < h) else cv2.INTER_CUBIC
    return cv2.resize(a, (nw, nh), interpolation=interp)


def fit_rgb(arr, W, H, mode):
    h, w = arr.shape[:2]
    if mode == "contain":
        cnw, cnh, cx0, cy0 = _geom(w, h, W, H, "cover")
        bg = _resize(arr, cnw, cnh)[cy0:cy0 + H, cx0:cx0 + W]
        bg = cv2.GaussianBlur(bg, (0, 0), max(W, H) / 45.0)
        bg = (bg.astype(np.float32) * 0.55).astype(np.uint8)
        nw, nh, x0, y0 = _geom(w, h, W, H, "contain")
        bg = np.ascontiguousarray(bg)
        bg[y0:y0 + nh, x0:x0 + nw] = _resize(arr, nw, nh)
        return bg
    nw, nh, x0, y0 = _geom(w, h, W, H, "cover")
    return np.ascontiguousarray(_resize(arr, nw, nh)[y0:y0 + H, x0:x0 + W])


def fit_mask(mask, W, H, mode):
    h, w = mask.shape[:2]
    if mode == "contain":
        nw, nh, x0, y0 = _geom(w, h, W, H, "contain")
        out = np.zeros((H, W), np.uint8)
        out[y0:y0 + nh, x0:x0 + nw] = _resize(mask, nw, nh)
        return out
    nw, nh, x0, y0 = _geom(w, h, W, H, "cover")
    return np.ascontiguousarray(_resize(mask, nw, nh)[y0:y0 + H, x0:x0 + W])


def refine_mask(mask_u8, grow, feather):
    """grow > 0 : agrandit, < 0 : rétrécit (px). feather : adoucissement (px)."""
    m = mask_u8.astype(np.float32) / 255.0
    g = int(round(abs(grow)))
    if g > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1))
        m = cv2.dilate(m, k) if grow > 0 else cv2.erode(m, k)
    if feather > 0.05:
        m = cv2.GaussianBlur(m, (0, 0), float(feather))
    return np.clip(m, 0.0, 1.0)


def make_shadow(alpha, opacity, W, H):
    if opacity <= 0.001:
        return np.zeros((H, W), np.float32)
    big = max(W, H)
    sh = cv2.GaussianBlur(alpha, (0, 0), 0.008 * big)
    m = np.float32([[1, 0, 0], [0, 1, 0.006 * big]])
    sh = cv2.warpAffine(sh, m, (W, H))
    return np.clip(sh * float(opacity), 0.0, 1.0)

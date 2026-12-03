"""Auto-test : photos synthetiques -> rendu apercu (et final avec --final).
Usage : python tools/selftest.py [--final]
N'ecrit que dans un dossier temporaire du projet (_env/selftest)."""
import io
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / "_env" / "selftest"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
os.environ["CUTREEL_DATA"] = str(TMP / "DATA")
os.environ["CUTREEL_MODELS"] = str(TMP / "models")
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from cutreel import media, paths, renderer, timeline  # noqa: E402
from cutreel.project import PROJECT  # noqa: E402


def synth(i, w=1600, h=1200):
    rng = np.random.default_rng(i)
    c1, c2 = rng.integers(30, 220, 3), rng.integers(30, 220, 3)
    yy = np.linspace(0, 1, h)[:, None, None]
    img = (c1 * (1 - yy) + c2 * yy).astype(np.uint8)
    img = np.broadcast_to(img, (h, w, 3)).copy()
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    cx, cy, r = int(w * (0.3 + 0.4 * rng.random())), int(h * (0.4 + 0.2 * rng.random())), int(h * 0.22)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(250, 240, 80))
    d.rectangle([cx - r // 3, cy + r // 2, cx + r // 3, cy + r * 2], fill=(200, 60, 60))
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    md.rectangle([cx - r // 3, cy + r // 2, cx + r // 3, cy + r * 2], fill=255)
    return im, mask


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        sys.exit(1)


def main():
    final = "--final" in sys.argv
    ids = []
    for i in range(4):
        im, mask = synth(i)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=92)
        ph = PROJECT.add_photo(f"synth{i}.jpg", b.getvalue())
        mb = io.BytesIO()
        mask.save(mb, "PNG")
        PROJECT.save_mask(ph["id"], mb.getvalue())
        ids.append(ph["id"])
    check(len(PROJECT.snapshot()["photos"]) == 4, "import de 4 photos + masques")

    # GrabCut de secours (sans modele)
    PROJECT.run_segmentation(ids[0], "grabcut")
    check((paths.MASKS / f"{ids[0]}.png").exists(), "detourage GrabCut de secours")

    # Rampe
    PROJECT.patch_settings({"ramp_mode": "accel", "ramp_factor": 3, "ramp_curve": "expo"})
    segs, total = timeline.build(PROJECT.snapshot())
    cuts = [s.dur for s in segs if s.kind == "cut"]
    check(cuts[0] > cuts[-1], f"acceleration globale : {[round(c, 2) for c in cuts]}")
    PROJECT.patch_settings({"ramp_mode": "decel"})
    segs, total = timeline.build(PROJECT.snapshot())
    cuts = [s.dur for s in segs if s.kind == "cut"]
    check(cuts[0] < cuts[-1], f"deceleration globale : {[round(c, 2) for c in cuts]}")
    PROJECT.patch_settings({"ramp_mode": "none", "target_duration": 10})
    segs, total = timeline.build(PROJECT.snapshot())
    check(abs(total - 10) < 0.15, f"duree cible 10 s -> {total:.2f} s")
    PROJECT.patch_settings({"target_duration": 0})

    # Boucle : la derniere image doit egaler la premiere
    PROJECT.patch_settings({"loop": True})
    st = PROJECT.snapshot()
    r = renderer.Renderer(st, 0.2, 20, renderer.AssetCache(4))
    last = r.segs[-1]
    check(last.kind == "reveal" and last.k == 0 and last.prev == 3, "boucle : dernier element = retour photo 1")
    d = np.abs(r.frame(r.total - 1e-6).astype(int) - r.frame(0).astype(int)).mean()
    check(d < 1.0, f"boucle : derniere image = premiere (ecart {d:.2f})")
    PROJECT.patch_settings({"loop": False})

    # Tous les effets d'entree / revelations / cadrages
    st = PROJECT.snapshot()
    for fit in ("cover", "contain"):
        for fmt in ("9:16", "16:9"):
            for entry in ("pop", "zoom", "slide", "fade", "flash", "cut"):
                for rev in ("fade", "up", "down", "left", "right", "iris", "cut"):
                    st["settings"].update(entry=entry, reveal=rev, fit=fit, format=fmt)
                    r = renderer.Renderer(st, 0.2, 20, renderer.AssetCache(4))
                    n = r.n_frames()
                    for i in range(0, n, max(1, n // 12)):
                        fr = r.frame(i / r.fps)
                        assert fr.shape == (r.H, r.W, 3) and fr.dtype == np.uint8
    check(True, "6 entrees x 7 revelations x 2 cadrages x 2 formats")

    # Continuite : derniere frame de reveal == photo complete
    st["settings"].update(entry="pop", reveal="iris", fit="cover", format="9:16", shadow=0.5)
    r = renderer.Renderer(st, 0.2, 20, renderer.AssetCache(4))
    sg = [s for s in r.segs if s.kind == "reveal"][0]
    a = r._reveal(sg, sg.dur * 0.999).astype(int)
    b = r.asset(sg.k).full.astype(int)
    check(np.abs(a - b).mean() < 1.0, f"continuite fin de revelation (ecart moyen {np.abs(a - b).mean():.2f})")

    # Audio
    ff = media.ffmpeg_path()
    wav = TMP / "tone.wav"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", str(wav)], check=True)
    PROJECT.set_audio("tone.wav", wav.read_bytes())
    a = PROJECT.snapshot()["audio"]
    check(a and a["duration"] and abs(a["duration"] - 3) < 0.2, f"audio importe (duree {a['duration']})")

    # Rendu apercu avec audio
    out = paths.OUTPUT / "preview.mp4"
    t0 = time.time()
    renderer.render_video(PROJECT.snapshot(), out, "preview")
    check(out.exists() and out.stat().st_size > 2000, f"apercu mp4 ({out.stat().st_size // 1024} Ko, {time.time() - t0:.1f} s)")
    info = subprocess.run([ff, "-hide_banner", "-i", str(out)], capture_output=True).stderr.decode()
    check("Video: h264" in info and "Audio: aac" in info, "flux h264 + aac")

    if final:
        PROJECT.patch_settings({"intro_dur": 0.5, "cut_dur": 0.5, "reveal_dur": 0.3, "end_hold": 0.5})
        out2 = paths.OUTPUT / "final.mp4"
        t0 = time.time()
        renderer.render_video(PROJECT.snapshot(), out2, "final")
        info = subprocess.run([ff, "-hide_banner", "-i", str(out2)], capture_output=True).stderr.decode()
        check("1080x1920" in info, f"export final 1080x1920 ({time.time() - t0:.1f} s)")

    print("\nTOUT EST OK")


if __name__ == "__main__":
    main()

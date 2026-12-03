import os
import re
import shutil
import subprocess

NOWIN = 0x08000000 if os.name == "nt" else 0


def ffmpeg_path():
    try:
        import imageio_ffmpeg

        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.exists(p):
            return p
    except Exception:
        pass
    p = shutil.which("ffmpeg")
    if p:
        return p
    raise RuntimeError("ffmpeg introuvable (paquet imageio-ffmpeg manquant ?)")


def probe_duration(path):
    try:
        r = subprocess.run(
            [ffmpeg_path(), "-hide_banner", "-i", str(path)],
            capture_output=True,
            creationflags=NOWIN,
        )
        txt = r.stderr.decode("utf-8", "ignore")
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", txt)
        if not m:
            return None
        return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    except Exception:
        return None

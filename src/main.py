import argparse
import socket
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cutreel import APP_NAME, VERSION, paths  # noqa: E402


def free_port(start):
    for p in range(start, start + 30):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise SystemExit("Aucun port libre trouve.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    paths.ensure()
    port = free_port(a.port)

    import uvicorn
    from cutreel import segmenter
    from cutreel.server import app

    segmenter.ensure_default_model()

    url = f"http://127.0.0.1:{port}"
    print(f"{APP_NAME} v{VERSION} - {url}   (Ctrl+C pour arreter)")
    if not a.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()

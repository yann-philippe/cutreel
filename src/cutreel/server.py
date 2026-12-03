"""Serveur local (Starlette). Écoute uniquement sur 127.0.0.1."""
import logging
import re
import threading
import time
import uuid
from datetime import datetime

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import paths, renderer, segmenter
from .project import PROJECT

paths.ensure()
logging.basicConfig(
    filename=str(paths.LOGS / "erreurs.log"),
    level=logging.WARNING,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("cutreel")

PID_RE = re.compile(r"^[0-9a-f]{10}$")
OUT_RE = re.compile(r"^[A-Za-z0-9_.-]+\.mp4$")
JOBS = {}
JOBS_LOCK = threading.Lock()


def err(msg, status=400):
    return JSONResponse({"error": msg}, status_code=status)


def photo_or_404(request):
    pid = request.path_params["pid"]
    if not PID_RE.match(pid) or PROJECT.get_photo(pid) is None:
        return None, err("Photo introuvable", 404)
    return pid, None


async def body_json(request):
    try:
        return await request.json()
    except Exception:  # noqa: BLE001
        return {}


# ---------------------------------------------------------------- pages
async def index(request):
    return FileResponse(paths.WEB / "index.html", headers={"Cache-Control": "no-store"})


async def api_state(request):
    return JSONResponse(PROJECT.public_state())


# ---------------------------------------------------------------- photos
async def api_add_photos(request):
    form = await request.form()
    added, errors = [], []
    for f in form.getlist("files"):
        try:
            data = await f.read()
            ph = await run_in_threadpool(PROJECT.add_photo, f.filename, data)
            added.append(ph["id"])
        except Exception as e:  # noqa: BLE001
            log.warning("import photo %s : %s", getattr(f, "filename", "?"), e)
            errors.append(f"{getattr(f, 'filename', '?')} : {e}")
    return JSONResponse({"added": added, "errors": errors, "state": PROJECT.public_state()})


async def api_delete_photo(request):
    pid, bad = photo_or_404(request)
    if bad:
        return bad
    PROJECT.remove_photo(pid)
    return JSONResponse(PROJECT.public_state())


async def api_reorder(request):
    d = await body_json(request)
    PROJECT.reorder([i for i in d.get("order", []) if isinstance(i, str)])
    return JSONResponse(PROJECT.public_state())


async def api_patch_photo(request):
    pid, bad = photo_or_404(request)
    if bad:
        return bad
    try:
        PROJECT.patch_photo(pid, await body_json(request))
    except ValueError as e:
        return err(str(e))
    return JSONResponse(PROJECT.public_state())


async def api_segment(request):
    pid, bad = photo_or_404(request)
    if bad:
        return bad
    model = PROJECT.snapshot()["settings"]["model"]
    try:
        await run_in_threadpool(PROJECT.run_segmentation, pid, model)
    except FileNotFoundError:
        return err("model_missing", 409)
    except Exception as e:  # noqa: BLE001
        log.exception("segmentation %s", pid)
        return err(str(e), 500)
    return JSONResponse({"ok": True, "state": PROJECT.public_state()})


async def api_save_mask(request):
    pid, bad = photo_or_404(request)
    if bad:
        return bad
    try:
        await run_in_threadpool(PROJECT.save_mask, pid, await request.body())
    except Exception as e:  # noqa: BLE001
        log.exception("save mask %s", pid)
        return err(str(e), 500)
    return JSONResponse(PROJECT.public_state())


def _file(directory, pid, ext, mime):
    f = directory / f"{pid}.{ext}"
    if not f.exists():
        return err("Fichier introuvable", 404)
    return FileResponse(f, media_type=mime, headers={"Cache-Control": "no-store"})


async def api_image(request):
    pid, bad = photo_or_404(request)
    return bad or _file(paths.PHOTOS, pid, "jpg", "image/jpeg")


async def api_thumb(request):
    pid, bad = photo_or_404(request)
    return bad or _file(paths.THUMBS, pid, "jpg", "image/jpeg")


async def api_mask(request):
    pid, bad = photo_or_404(request)
    return bad or _file(paths.MASKS, pid, "png", "image/png")


# ---------------------------------------------------------------- réglages / audio / modèles
async def api_patch_settings(request):
    try:
        PROJECT.patch_settings(await body_json(request))
    except (ValueError, TypeError) as e:
        return err(str(e))
    return JSONResponse(PROJECT.public_state())


async def api_set_audio(request):
    form = await request.form()
    f = form.get("file")
    if f is None or not hasattr(f, "read"):
        return err("Aucun fichier")
    data = await f.read()
    try:
        await run_in_threadpool(PROJECT.set_audio, f.filename, data)
    except Exception as e:  # noqa: BLE001
        log.exception("audio")
        return err(str(e), 500)
    return JSONResponse(PROJECT.public_state())


async def api_patch_audio(request):
    try:
        PROJECT.patch_audio(await body_json(request))
    except KeyError:
        return err("Pas d'audio", 404)
    except (ValueError, TypeError) as e:
        return err(str(e))
    return JSONResponse(PROJECT.public_state())


async def api_delete_audio(request):
    PROJECT.clear_audio()
    return JSONResponse(PROJECT.public_state())


async def api_model_download(request):
    d = await body_json(request)
    try:
        segmenter.start_download(d.get("id", "birefnet_lite"))
    except ValueError as e:
        return err(str(e))
    return JSONResponse(PROJECT.public_state())


async def api_reset(request):
    PROJECT.reset()
    return JSONResponse(PROJECT.public_state())


# ---------------------------------------------------------------- rendu
async def api_frame(request):
    try:
        t = float(request.query_params.get("t", "0"))
    except ValueError:
        t = 0.0
    state = PROJECT.snapshot()
    try:
        data = await run_in_threadpool(renderer.frame_jpeg, state, t)
    except Exception as e:  # noqa: BLE001
        log.exception("frame")
        return err(str(e), 500)
    if data is None:
        return Response(status_code=204)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


def _run_job(job, state, mode):
    try:
        job["state"] = "running"
        if mode == "preview":
            name = "preview.mp4"
        else:
            name = "CUTREEL_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".mp4"
        out = paths.OUTPUT / name
        renderer.render_video(
            state, out, mode,
            progress=lambda p: job.update(progress=round(p, 3)),
            cancelled=lambda: job["cancel"],
        )
        job.update(state="done", result=name, progress=1.0)
    except renderer.Cancelled:
        job["state"] = "cancelled"
    except Exception as e:  # noqa: BLE001
        log.exception("rendu")
        job.update(state="error", message=str(e))


async def api_render(request):
    d = await body_json(request)
    mode = "preview" if d.get("mode") == "preview" else "final"
    state = PROJECT.snapshot()
    if not state["photos"]:
        return err("Ajoute au moins une photo.")
    with JOBS_LOCK:
        if any(j["state"] in ("queued", "running") for j in JOBS.values()):
            return err("Un rendu est deja en cours.", 409)
        jid = uuid.uuid4().hex[:8]
        job = {"id": jid, "mode": mode, "state": "queued", "progress": 0.0, "result": None,
               "message": "", "cancel": False, "t": time.time()}
        JOBS[jid] = job
    threading.Thread(target=_run_job, args=(job, state, mode), daemon=True).start()
    return JSONResponse({"job": jid})


async def api_job(request):
    j = JOBS.get(request.path_params["jid"])
    if j is None:
        return err("Job introuvable", 404)
    return JSONResponse({k: v for k, v in j.items() if k != "cancel"})


async def api_job_cancel(request):
    j = JOBS.get(request.path_params["jid"])
    if j is None:
        return err("Job introuvable", 404)
    j["cancel"] = True
    return JSONResponse({"ok": True})


async def api_output(request):
    name = request.path_params["name"]
    f = paths.OUTPUT / name
    if not OUT_RE.match(name) or not f.exists():
        return err("Fichier introuvable", 404)
    return FileResponse(f, media_type="video/mp4", headers={"Cache-Control": "no-store"})


routes = [
    Route("/", index),
    Route("/api/state", api_state),
    Route("/api/photos", api_add_photos, methods=["POST"]),
    Route("/api/photos/reorder", api_reorder, methods=["POST"]),
    Route("/api/photos/{pid}", api_delete_photo, methods=["DELETE"]),
    Route("/api/photos/{pid}", api_patch_photo, methods=["PATCH"]),
    Route("/api/photos/{pid}/segment", api_segment, methods=["POST"]),
    Route("/api/photos/{pid}/mask", api_save_mask, methods=["POST"]),
    Route("/api/photos/{pid}/mask", api_mask, methods=["GET"]),
    Route("/api/photos/{pid}/image", api_image),
    Route("/api/photos/{pid}/thumb", api_thumb),
    Route("/api/settings", api_patch_settings, methods=["PATCH"]),
    Route("/api/audio", api_set_audio, methods=["POST"]),
    Route("/api/audio", api_patch_audio, methods=["PATCH"]),
    Route("/api/audio", api_delete_audio, methods=["DELETE"]),
    Route("/api/models/download", api_model_download, methods=["POST"]),
    Route("/api/project/reset", api_reset, methods=["POST"]),
    Route("/api/frame", api_frame),
    Route("/api/render", api_render, methods=["POST"]),
    Route("/api/jobs/{jid}", api_job),
    Route("/api/jobs/{jid}/cancel", api_job_cancel, methods=["POST"]),
    Route("/api/output/{name}", api_output),
    Mount("/static", StaticFiles(directory=str(paths.WEB)), name="static"),
]

app = Starlette(routes=routes)

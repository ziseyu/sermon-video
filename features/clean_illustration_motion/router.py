"""HTTP routing adapter for the clean illustration feature."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

from .imagegen import generate_images
from .jobs import JOBS
from .planner import (
    PALETTES,
    STYLE_PRESETS,
    PlanError,
    build_plan,
    now_iso,
    recommended_scene_count,
)
from .render import render_preview, render_story
from .store import (
    PREVIEW_DIR,
    VIDEO_DIR,
    StoryError,
    assets_for,
    list_stories,
    list_videos,
    load_story,
    runtime_story,
    safe_asset_name,
    safe_slug,
    save_story,
    story_path,
    sync_images,
    unique_slug,
)

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"


def _json(handler, payload: dict, status: int = 200) -> bool:
    handler._json(payload, status)
    return True


def _error(handler, message: str, status: int = 400) -> bool:
    return _json(handler, {"error": str(message)}, status)


def _file(handler, path: Path) -> bool:
    if not path.is_file():
        return _error(handler, "文件不存在。", 404)
    content_type = {
        ".html": "text/html; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
    }.get(path.suffix.lower(), "application/octet-stream")
    data = path.read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(data)
    return True


def _safe_static(relative: str) -> Path:
    relative = unquote(relative)
    if not relative or ".." in relative or relative.startswith(("/", "\\")):
        raise StoryError("静态文件路径不合法。")
    path = (STATIC / relative).resolve()
    try:
        path.relative_to(STATIC.resolve())
    except ValueError as exc:
        raise StoryError("静态文件路径不合法。") from exc
    return path


def _api_path(path: str) -> str | None:
    if not path.startswith("/api/illustrated"):
        return None
    suffix = path[len("/api/illustrated") :]
    return suffix or "/"


def handle_get(handler, path: str, query: dict | None = None) -> bool:
    try:
        if path in {"/illustrated", "/illustrated/"}:
            return _file(handler, STATIC / "index.html")
        if path.startswith("/illustrated/static/"):
            return _file(handler, _safe_static(path[len("/illustrated/static/") :]))
        if path.startswith("/illustrated/media/"):
            parts = path[len("/illustrated/media/") :].split("/", 1)
            if len(parts) != 2:
                return _error(handler, "图片地址不完整。", 404)
            return _file(
                handler,
                assets_for(safe_slug(parts[0])) / safe_asset_name(parts[1]),
            )
        if path.startswith("/illustrated/videos/"):
            name = safe_slug(Path(path).stem) + ".mp4"
            return _file(handler, VIDEO_DIR / name)
        if path.startswith("/illustrated/previews/"):
            name = safe_slug(Path(path).stem) + ".png"
            return _file(handler, PREVIEW_DIR / name)

        api = _api_path(path)
        if api is None:
            return False
        if api == "/list":
            return _json(handler, {"stories": list_stories(), "videos": list_videos()})
        if api == "/videos":
            return _json(handler, {"videos": list_videos()})
        if api == "/meta":
            return _json(
                handler,
                {
                    "styles": [
                        {"id": key, "label": value["label"]}
                        for key, value in STYLE_PRESETS.items()
                    ],
                    "palettes": [
                        {
                            "id": key,
                            "label": value["label"],
                            "accent": value["accent"],
                            "secondary": value["secondary"],
                        }
                        for key, value in PALETTES.items()
                    ],
                    "serverTime": now_iso(),
                },
            )
        if api.startswith("/job/"):
            job = JOBS.get(api[len("/job/") :].strip())
            if not job:
                return _error(handler, "任务不存在。", 404)
            return _json(handler, job)

        slug = api.strip("/")
        if "/" in slug:
            return _error(handler, "未知接口。", 404)
        return _json(handler, runtime_story(load_story(slug)))
    except (StoryError, PlanError) as exc:
        return _error(handler, str(exc), 400)
    except Exception as exc:  # noqa: BLE001
        return _error(handler, f"读取失败：{exc}", 500)


def handle_put(handler, path: str, body: dict) -> bool:
    try:
        api = _api_path(path)
        if api is None:
            return False
        slug = api.strip("/")
        if not slug or "/" in slug:
            return _error(handler, "未知接口。", 404)
        incoming = dict(body or {})
        incoming["slug"] = safe_slug(slug)
        story = save_story(incoming, slug)
        return _json(handler, {"ok": True, "story": runtime_story(story)})
    except StoryError as exc:
        return _error(handler, str(exc), 400)
    except Exception as exc:  # noqa: BLE001
        return _error(handler, f"保存失败：{exc}", 500)


def _start_job(handler, slug: str, action: str) -> bool:
    load_story(slug)
    if action == "generate":
        job_id = JOBS.start(action, slug, lambda log: generate_images(slug, log))
    elif action == "render":
        job_id = JOBS.start(action, slug, lambda log: render_story(slug, log))
    elif action == "preview":
        job_id = JOBS.start(action, slug, lambda log: render_preview(slug, log))
    elif action == "sync":
        def worker(log):
            story = load_story(slug)
            sync_images(story)
            log("已按文件名顺序重新连接插画。")

        job_id = JOBS.start(action, slug, worker)
    else:
        return _error(handler, "未知操作。", 400)
    return _json(handler, {"job": job_id, "action": action})


def handle_post(handler, path: str, body: dict) -> bool:
    try:
        api = _api_path(path)
        if api is None:
            return False
        body = body or {}
        if api == "/plan":
            slug_hint = str(body.get("slug") or "").strip()
            slug = (
                safe_slug(slug_hint)
                if slug_hint and not story_path(slug_hint).exists()
                else unique_slug(slug_hint)
            )
            plan = build_plan(
                title=str(body.get("title") or ""),
                text=str(body.get("text") or ""),
                slug=slug,
                scene_count=int(body.get("sceneCount") or 0),
                style=str(body.get("style") or "editorial"),
                palette=str(body.get("palette") or "dawn"),
            )
            story = save_story(plan, slug)
            return _json(handler, {"ok": True, "story": runtime_story(story)})
        if api == "/meta":
            return _json(
                handler,
                {
                    "recommendedSceneCount": recommended_scene_count(
                        str(body.get("text") or "")
                    )
                },
            )
        parts = api.strip("/").split("/")
        if len(parts) != 2:
            return _error(handler, "未知接口。", 404)
        return _start_job(handler, safe_slug(parts[0]), parts[1])
    except (StoryError, PlanError, ValueError) as exc:
        return _error(handler, str(exc), 400)
    except Exception as exc:  # noqa: BLE001
        return _error(handler, f"提交失败：{exc}", 500)

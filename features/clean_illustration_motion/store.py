"""Filesystem storage for clean illustration stories."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import unquote

from .planner import MOTIONS, PALETTES, STYLE_PRESETS, now_iso, scene_seconds

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"
STORY_DIR = ROOT / "illustrated_stories"
ASSET_DIR = PUBLIC / "assets" / "illustrated"
OUT_DIR = ROOT / "out" / "illustrated"
VIDEO_DIR = OUT_DIR / "videos"
PREVIEW_DIR = OUT_DIR / "previews"
RESOLVED_DIR = OUT_DIR / "resolved"

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


class StoryError(ValueError):
    pass


def ensure_dirs() -> None:
    for path in (STORY_DIR, ASSET_DIR, VIDEO_DIR, PREVIEW_DIR, RESOLVED_DIR):
        path.mkdir(parents=True, exist_ok=True)


def safe_slug(value: str) -> str:
    value = unquote(str(value or "")).strip()
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z_-]{0,63}", value):
        raise StoryError("故事标识只能使用英文字母、数字、下划线和短横线。")
    return value


def safe_asset_name(value: str) -> str:
    name = Path(unquote(str(value or ""))).name
    if not name or name in {".", ".."} or Path(name).suffix.lower() not in IMAGE_SUFFIXES:
        raise StoryError("图片文件名不合法。")
    return name


def story_path(slug: str) -> Path:
    return STORY_DIR / f"{safe_slug(slug)}.json"


def assets_for(slug: str) -> Path:
    return ASSET_DIR / safe_slug(slug)


def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def unique_slug(preferred: str = "") -> str:
    base = re.sub(r"[^0-9A-Za-z_-]+", "-", preferred).strip("-_")[:48]
    if not base:
        base = "illustrated-" + time.strftime("%Y%m%d-%H%M%S")
    candidate = base
    counter = 2
    while story_path(candidate).exists():
        candidate = f"{base}-{counter}"
        counter += 1
    return candidate


def _image_path(slug: str, value: str | None) -> str | None:
    if not value:
        return None
    normalized = str(value).replace("\\", "/").lstrip("/")
    prefix = f"assets/illustrated/{safe_slug(slug)}/"
    if not normalized.startswith(prefix):
        return None
    candidate = (PUBLIC / normalized).resolve()
    try:
        candidate.relative_to(PUBLIC.resolve())
    except ValueError:
        return None
    if candidate.is_file() and candidate.suffix.lower() in IMAGE_SUFFIXES:
        return normalized
    return None


def _normalize_scene(scene: dict, slug: str, index: int) -> dict:
    headline = re.sub(r"\s+", " ", str(scene.get("headline") or "")).strip()
    body = re.sub(r"\s+", " ", str(scene.get("body") or "")).strip()
    if not headline:
        headline = f"第 {index + 1} 幕"
    if not body:
        body = headline
    duration = max(45, min(900, int(scene.get("durationInFrames") or 180)))
    motion = str(scene.get("motion") or MOTIONS[index % len(MOTIONS)])
    if motion not in MOTIONS:
        motion = MOTIONS[index % len(MOTIONS)]
    return {
        "id": f"scene_{index + 1:03d}",
        "kicker": f"SCENE {index + 1:02d}",
        "headline": headline[:120],
        "body": body[:600],
        "narration": str(scene.get("narration") or body)[:2000],
        "visualPrompt": str(scene.get("visualPrompt") or "")[:2400],
        "durationInFrames": duration,
        "motion": motion,
        "accent": str(scene.get("accent") or "#C96F52")[:32],
        "image": _image_path(slug, scene.get("image")),
    }


def normalize_story(story: dict, slug: str) -> dict:
    scenes = story.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise StoryError("至少需要一个分镜。")
    if len(scenes) > 40:
        raise StoryError("分镜数量不能超过 40 个。")
    style = str(story.get("style") or "editorial")
    if style not in STYLE_PRESETS:
        style = "editorial"
    palette = str(story.get("palette") or "dawn")
    if palette not in PALETTES:
        palette = "dawn"
    normalized_scenes = [
        _normalize_scene(scene, safe_slug(slug), index)
        for index, scene in enumerate(scenes)
    ]
    return {
        "version": 1,
        "slug": safe_slug(slug),
        "title": str(story.get("title") or "未命名插画故事").strip()[:80],
        "subtitle": str(story.get("subtitle") or "").strip()[:120],
        "style": style,
        "palette": palette,
        "sourceText": str(story.get("sourceText") or "")[:20000],
        "scenes": normalized_scenes,
        "createdAt": str(story.get("createdAt") or now_iso()),
        "updatedAt": now_iso(),
    }


def save_story(story: dict, slug: str | None = None) -> dict:
    ensure_dirs()
    resolved_slug = safe_slug(slug or story.get("slug") or "")
    normalized = normalize_story(story, resolved_slug)
    atomic_write_json(story_path(resolved_slug), normalized)
    return normalized


def load_story(slug: str) -> dict:
    path = story_path(slug)
    if not path.is_file():
        raise StoryError("这个插画故事还不存在。")
    try:
        return normalize_story(
            json.loads(path.read_text(encoding="utf-8")),
            safe_slug(slug),
        )
    except (OSError, json.JSONDecodeError) as exc:
        raise StoryError(f"故事文件损坏：{exc}") from exc


def runtime_story(story: dict) -> dict:
    payload = json.loads(json.dumps(story, ensure_ascii=False))
    slug = safe_slug(payload["slug"])
    for scene in payload["scenes"]:
        image = scene.get("image")
        scene["imageExists"] = bool(image)
        scene["imageUrl"] = (
            f"/illustrated/media/{slug}/{Path(image).name}" if image else None
        )
    payload["sceneCount"] = len(payload["scenes"])
    payload["withImages"] = sum(
        1 for scene in payload["scenes"] if scene["imageExists"]
    )
    payload["totalSeconds"] = scene_seconds(payload)
    if (PREVIEW_DIR / f"{slug}.png").is_file():
        payload["previewUrl"] = f"/illustrated/previews/{slug}.png"
    if (VIDEO_DIR / f"{slug}.mp4").is_file():
        payload["videoUrl"] = f"/illustrated/videos/{slug}.mp4"
    return payload


def list_stories() -> list[dict]:
    ensure_dirs()
    items = []
    for path in STORY_DIR.glob("*.json"):
        try:
            story = load_story(path.stem)
        except Exception:
            continue
        items.append(
            {
                "slug": story["slug"],
                "title": story["title"],
                "style": story["style"],
                "palette": story["palette"],
                "sceneCount": len(story["scenes"]),
                "withImages": sum(1 for scene in story["scenes"] if scene.get("image")),
                "seconds": scene_seconds(story),
                "updatedAt": story["updatedAt"],
            }
        )
    items.sort(key=lambda item: item["updatedAt"], reverse=True)
    return items


def image_files(slug: str) -> list[Path]:
    directory = assets_for(slug)
    if not directory.is_dir():
        return []
    scene_files = sorted(directory.glob("scene_*"), key=lambda path: path.name.lower())
    candidates = scene_files or sorted(directory.iterdir(), key=lambda path: path.name.lower())
    return [
        path
        for path in candidates
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    ]


def attach_generated_images(story: dict, paths: Iterable[Path]) -> dict:
    slug = safe_slug(story["slug"])
    directory = assets_for(slug)
    directory.mkdir(parents=True, exist_ok=True)
    paths = list(paths)
    for index, source in enumerate(paths[: len(story["scenes"])]):
        destination = directory / f"scene_{index + 1:03d}{source.suffix.lower()}"
        if source.resolve() != destination.resolve():
            destination.write_bytes(source.read_bytes())
        for old in directory.glob(f"scene_{index + 1:03d}.*"):
            if old != destination and old.is_file():
                old.unlink()
        story["scenes"][index]["image"] = (
            f"assets/illustrated/{slug}/{destination.name}"
        )
    for scene in story["scenes"][len(paths) :]:
        scene["image"] = None
    return save_story(story, slug)


def sync_images(story: dict) -> dict:
    slug = safe_slug(story["slug"])
    files = image_files(slug)
    if not files:
        raise StoryError("图片目录还是空的，请先生成插画。")
    for index, scene in enumerate(story["scenes"]):
        scene["image"] = (
            f"assets/illustrated/{slug}/{files[index].name}"
            if index < len(files)
            else None
        )
    return save_story(story, slug)


def resolved_story(story: dict) -> dict:
    return {
        "title": story["title"],
        "subtitle": story.get("subtitle") or "",
        "style": story.get("style") or "editorial",
        "palette": story.get("palette") or "dawn",
        "scenes": [
            {
                "id": scene["id"],
                "kicker": scene["kicker"],
                "headline": scene["headline"],
                "body": scene["body"],
                "durationInFrames": scene["durationInFrames"],
                "motion": scene["motion"],
                "accent": scene["accent"],
                "image": scene.get("image") or None,
            }
            for scene in story["scenes"]
        ],
    }


def write_resolved(story: dict) -> Path:
    ensure_dirs()
    path = RESOLVED_DIR / f"{safe_slug(story['slug'])}.json"
    atomic_write_json(path, resolved_story(story))
    return path


def video_path(slug: str) -> Path:
    return VIDEO_DIR / f"{safe_slug(slug)}.mp4"


def preview_path(slug: str) -> Path:
    return PREVIEW_DIR / f"{safe_slug(slug)}.png"


def list_videos() -> list[dict]:
    ensure_dirs()
    videos = []
    for path in VIDEO_DIR.glob("*.mp4"):
        stat = path.stat()
        videos.append(
            {
                "slug": path.stem,
                "name": path.name,
                "sizeMb": round(stat.st_size / 1e6, 1),
                "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(stat.st_mtime)),
                "url": f"/illustrated/videos/{path.name}",
            }
        )
    videos.sort(key=lambda item: item["mtime"], reverse=True)
    return videos

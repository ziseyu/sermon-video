"""Filesystem storage for story plans and hand-drawn scene images."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote

from .planner import PAPER_TONES, STYLE_PRESETS, now_iso, renumber_scenes

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "public"
STORY_DIR = ROOT / "stories"
STORY_ASSETS = PUBLIC / "assets" / "story"
STORY_OUT = ROOT / "out" / "story"
STORY_VIDEOS = STORY_OUT / "videos"
STORY_PREVIEWS = STORY_OUT / "previews"
STORY_RESOLVED = STORY_OUT / "resolved"

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


class StoryError(ValueError):
    pass


def ensure_dirs() -> None:
    for path in (
        STORY_DIR,
        STORY_ASSETS,
        STORY_VIDEOS,
        STORY_PREVIEWS,
        STORY_RESOLVED,
    ):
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


def asset_dir(slug: str) -> Path:
    return STORY_ASSETS / safe_slug(slug)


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
        base = "story-" + time.strftime("%Y%m%d-%H%M%S")
    candidate = base
    counter = 2
    while story_path(candidate).exists():
        candidate = f"{base}-{counter}"
        counter += 1
    return candidate


def _public_image_path(slug: str, value: str | None) -> str | None:
    if not value:
        return None
    value = str(value).replace("\\", "/").lstrip("/")
    expected_prefix = f"assets/story/{safe_slug(slug)}/"
    if not value.startswith(expected_prefix):
        return None
    candidate = (PUBLIC / value).resolve()
    public_root = PUBLIC.resolve()
    try:
        candidate.relative_to(public_root)
    except ValueError:
        return None
    if candidate.is_file() and candidate.suffix.lower() in IMAGE_SUFFIXES:
        return value
    return None


def _normalize_scene(scene: dict, slug: str, index: int) -> dict:
    caption = re.sub(r"\s+", " ", str(scene.get("caption") or "")).strip()
    if not caption:
        caption = f"第 {index + 1} 幕"
    prompt = str(scene.get("visualPrompt") or "").strip()
    duration = int(scene.get("durationInFrames") or 150)
    duration = max(30, min(900, duration))
    image = _public_image_path(slug, scene.get("image"))
    return {
        "id": f"scene_{index + 1:03d}",
        "caption": caption[:500],
        "narration": str(scene.get("narration") or caption)[:2000],
        "visualPrompt": prompt[:2000],
        "durationInFrames": duration,
        "image": image,
    }


def normalize_story(story: dict, slug: str) -> dict:
    scenes_raw = story.get("scenes")
    if not isinstance(scenes_raw, list) or not scenes_raw:
        raise StoryError("故事至少需要一个分镜。")
    if len(scenes_raw) > 40:
        raise StoryError("分镜数量不能超过 40 个。")

    style = str(story.get("style") or "inkwash")
    if style not in STYLE_PRESETS:
        style = "inkwash"
    paper_tone = str(story.get("paperTone") or STYLE_PRESETS[style]["paper"])
    if paper_tone not in PAPER_TONES:
        paper_tone = STYLE_PRESETS[style]["paper"]

    scenes = [_normalize_scene(scene, slug, i) for i, scene in enumerate(scenes_raw)]
    renumber_scenes(scenes)
    return {
        "version": 1,
        "slug": safe_slug(slug),
        "title": str(story.get("title") or "未命名故事").strip()[:80],
        "subtitle": str(story.get("subtitle") or "").strip()[:120],
        "style": style,
        "paperTone": paper_tone,
        "text": str(story.get("text") or "")[:20000],
        "scenes": scenes,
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
        raise StoryError("这个故事还不存在。")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise StoryError(f"故事文件损坏：{exc}") from exc
    return normalize_story(data, safe_slug(slug))


def delete_story(slug: str) -> None:
    path = story_path(slug)
    if path.is_file():
        path.unlink()


def _uri_for(slug: str, image: str | None) -> str | None:
    if not image:
        return None
    name = Path(image).name
    return f"/story/media/{slug}/{name}"


def runtime_story(story: dict) -> dict:
    payload = json.loads(json.dumps(story, ensure_ascii=False))
    slug = safe_slug(payload["slug"])
    for scene in payload.get("scenes", []):
        image = scene.get("image")
        scene["imageExists"] = bool(image)
        scene["imageUrl"] = _uri_for(slug, image)
    payload["sceneCount"] = len(payload.get("scenes", []))
    payload["withImages"] = sum(1 for scene in payload["scenes"] if scene["imageExists"])
    payload["totalSeconds"] = round(
        (75 + sum(int(s.get("durationInFrames") or 0) for s in payload["scenes"])) / 30,
        1,
    )
    if preview_path(slug).is_file():
        payload["previewUrl"] = f"/story/previews/{slug}.png"
    if video_path(slug).is_file():
        payload["videoUrl"] = f"/story/videos/{slug}.mp4"
    return payload


def list_stories() -> list[dict]:
    ensure_dirs()
    stories: list[dict] = []
    for path in STORY_DIR.glob("*.json"):
        try:
            story = load_story(path.stem)
        except Exception:
            continue
        stories.append(
            {
                "slug": story["slug"],
                "title": story["title"],
                "style": story["style"],
                "sceneCount": len(story["scenes"]),
                "withImages": sum(1 for scene in story["scenes"] if scene.get("image")),
                "seconds": runtime_story(story)["totalSeconds"],
                "updatedAt": story["updatedAt"],
            }
        )
    stories.sort(key=lambda item: item.get("updatedAt", ""), reverse=True)
    return stories


def image_files(slug: str) -> list[Path]:
    directory = asset_dir(slug)
    if not directory.is_dir():
        return []
    return sorted(
        (
            path
            for path in directory.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
        ),
        key=lambda path: path.name.lower(),
    )


def sync_images(story: dict) -> dict:
    """Attach generated files in filename order to consecutive scenes."""
    slug = safe_slug(story["slug"])
    files = image_files(slug)
    if not files:
        raise StoryError("图片目录还是空的，请先生成图片。")

    for index, scene in enumerate(story.get("scenes", [])):
        if index >= len(files):
            scene["image"] = None
            continue
        scene["image"] = f"assets/story/{slug}/{files[index].name}"
    return save_story(story, slug)


def attach_generated_images(story: dict, paths: Iterable[Path]) -> dict:
    """Copy generated images into the story folder using stable scene names."""
    slug = safe_slug(story["slug"])
    directory = asset_dir(slug)
    directory.mkdir(parents=True, exist_ok=True)
    paths = list(paths)
    scenes = story.get("scenes", [])

    for index, source in enumerate(paths[: len(scenes)]):
        destination = directory / f"scene_{index + 1:03d}{source.suffix.lower()}"
        if source.resolve() != destination.resolve():
            destination.write_bytes(source.read_bytes())
        scenes[index]["image"] = f"assets/story/{slug}/{destination.name}"

    for scene in scenes[len(paths) :]:
        scene["image"] = None
    return save_story(story, slug)


def resolved_story(story: dict) -> dict:
    """Create the JSON passed to Remotion, with only existing images."""
    return {
        "title": story["title"],
        "subtitle": story.get("subtitle") or "",
        "style": story.get("style") or "inkwash",
        "paperTone": story.get("paperTone") or "cream",
        "scenes": [
            {
                "id": scene["id"],
                "caption": scene["caption"],
                "durationInFrames": scene["durationInFrames"],
                "image": scene.get("image") if scene.get("image") else None,
            }
            for scene in story["scenes"]
        ],
    }


def write_resolved(story: dict) -> Path:
    ensure_dirs()
    path = STORY_RESOLVED / f"{safe_slug(story['slug'])}.json"
    atomic_write_json(path, resolved_story(story))
    return path


def video_path(slug: str) -> Path:
    return STORY_VIDEOS / f"{safe_slug(slug)}.mp4"


def preview_path(slug: str) -> Path:
    return STORY_PREVIEWS / f"{safe_slug(slug)}.png"


def list_videos() -> list[dict]:
    ensure_dirs()
    videos = []
    for path in STORY_VIDEOS.glob("*.mp4"):
        if not path.is_file():
            continue
        stat = path.stat()
        videos.append(
            {
                "slug": path.stem,
                "name": path.name,
                "sizeMb": round(stat.st_size / 1e6, 1),
                "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(stat.st_mtime)),
                "url": f"/story/videos/{path.name}",
            }
        )
    videos.sort(key=lambda item: item["mtime"], reverse=True)
    return videos

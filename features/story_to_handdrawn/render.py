"""Remotion render helpers for the StoryVideo composition."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from .store import (
    ROOT,
    load_story,
    preview_path,
    video_path,
    write_resolved,
)


class RenderError(RuntimeError):
    pass


def _npx() -> str:
    for name in ("npx.cmd", "npx"):
        found = shutil.which(name)
        if found:
            return found
    raise RenderError("找不到 npx，请先运行 npm install。")


def _run_remotion(arguments: list[str], log: Callable[[str], None]) -> None:
    command = [_npx(), "remotion", *arguments]
    log("$ " + " ".join(command))
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    process = subprocess.Popen(
        command,
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=1,
        env=env,
    )
    assert process.stdout is not None
    for line in process.stdout:
        log(line)
    process.wait()
    if process.returncode != 0:
        raise RenderError(f"Remotion 失败（退出码 {process.returncode}）")


def render_story(slug: str, log: Callable[[str], None]) -> Path:
    story = load_story(slug)
    missing = [scene["id"] for scene in story["scenes"] if not scene.get("image")]
    if missing:
        log(f"有 {len(missing)} 个分镜没有图片，将使用纸上占位画面：{', '.join(missing)}")

    props = write_resolved(story)
    destination = video_path(slug)
    destination.parent.mkdir(parents=True, exist_ok=True)
    log("开始 Remotion 渲染（首版使用 concurrency=1，避免和另一个 AI 抢内存）")
    _run_remotion(
        [
            "render",
            "StoryVideo",
            str(destination),
            f"--props={props}",
            "--concurrency=1",
            "--timeout=120000",
        ],
        log,
    )
    if not destination.is_file():
        raise RenderError("Remotion 返回成功，但没有找到成片文件。")
    log(f"成片：{destination}")
    return destination


def render_preview(slug: str, log: Callable[[str], None]) -> Path:
    story = load_story(slug)
    props = write_resolved(story)
    destination = preview_path(slug)
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame = 75 + 30
    log("渲染首幕静帧，用于故事板预览")
    _run_remotion(
        [
            "still",
            "StoryVideo",
            str(destination),
            f"--props={props}",
            f"--frame={frame}",
            "--scale=0.5",
            "--timeout=120000",
        ],
        log,
    )
    if not destination.is_file():
        raise RenderError("静帧渲染完成，但没有找到图片。")
    log(f"预览：{destination}")
    return destination

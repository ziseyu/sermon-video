"""Reuse the project's Kaggle SDXL kernel to create hand-drawn scene images."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from typing import Callable

from .store import ROOT, STORY_OUT, attach_generated_images, save_story

KAGGLE_KERNEL = os.environ.get("STORY_KAGGLE_KERNEL", "selieyi/sermon-imagegen")
KAGGLE_DIR = ROOT / "kaggle" / "imagegen"
KAGGLE_TIMEOUT_MIN = int(os.environ.get("STORY_KAGGLE_TIMEOUT_MIN", "75"))


class ImageGenerationError(RuntimeError):
    pass


def _tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise ImageGenerationError(
            f"找不到 {name}。请先安装并登录 Kaggle CLI，确认 `kaggle` 命令可用。"
        )
    return found


def _capture(command: list[str], log: Callable[[str], None], *, check: bool = True) -> str:
    log("$ " + " ".join(command))
    proc = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"},
    )
    output = (proc.stdout or "").strip()
    if output:
        for line in output.splitlines():
            log("  " + line)
    if check and proc.returncode != 0:
        raise ImageGenerationError(f"命令失败（退出码 {proc.returncode}）")
    return output


def _wait_for_kernel(kaggle: str, log: Callable[[str], None]) -> None:
    deadline = time.time() + KAGGLE_TIMEOUT_MIN * 60
    last_status = ""
    while time.time() < deadline:
        time.sleep(20)
        output = _capture([kaggle, "kernels", "status", KAGGLE_KERNEL], log, check=False)
        status = output.splitlines()[-1].strip() if output else ""
        if status and status != last_status:
            log(f"  Kaggle：{status}")
            last_status = status
        if "COMPLETE" in status:
            return
        if "ERROR" in status or "CANCEL" in status:
            raise ImageGenerationError(
                "Kaggle 出图失败。请打开 https://www.kaggle.com/code/"
                + KAGGLE_KERNEL
                + " 查看日志。"
            )
    raise ImageGenerationError(
        f"等待 Kaggle 超时（{KAGGLE_TIMEOUT_MIN} 分钟）。可设置 STORY_KAGGLE_TIMEOUT_MIN 调大。"
    )


def _extract_pngs(download_dir: Path, extracted_dir: Path) -> list[Path]:
    extracted_dir.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()

    def collect(source: Path, archive: zipfile.ZipFile | None = None, member: str = "") -> None:
        name = Path(member or source.name).name
        suffix = Path(name).suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp"} or name in seen:
            return
        seen.add(name)
        destination = extracted_dir / name
        if archive is None:
            shutil.copy2(source, destination)
        else:
            with archive.open(member) as handle, destination.open("wb") as target:
                shutil.copyfileobj(handle, target)

    for path in download_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            collect(path)
        elif path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for member in archive.namelist():
                    if member.endswith("/"):
                        continue
                    collect(path, archive, member)
    return sorted(extracted_dir.iterdir(), key=lambda item: item.name.lower())


def generate_images(slug: str, log: Callable[[str], None]) -> None:
    from .store import load_story

    story = load_story(slug)
    prompts = [str(scene.get("visualPrompt") or "").strip() for scene in story["scenes"]]
    if not prompts or any(not prompt for prompt in prompts):
        raise ImageGenerationError("有分镜缺少画面提示词，请先补全后再生成。")
    if len(prompts) > 20:
        raise ImageGenerationError("一次最多生成 20 张图片，请减少分镜。")

    kaggle = _tool("kaggle")
    KAGGLE_DIR.mkdir(parents=True, exist_ok=True)
    prompts_path = KAGGLE_DIR / "prompts.json"
    prompts_path.write_text(
        json.dumps(prompts, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    log(f"已写入 {len(prompts)} 条手绘提示词：{prompts_path.relative_to(ROOT)}")
    log("提示：共享 Kaggle kernel 同时只适合跑一个出图任务。")

    log(f"[1/4] 推送 Kaggle kernel：{KAGGLE_KERNEL}")
    _capture([kaggle, "kernels", "push", "-p", str(KAGGLE_DIR)], log)

    log(f"[2/4] 等待 GPU 出图（最多 {KAGGLE_TIMEOUT_MIN} 分钟）")
    _wait_for_kernel(kaggle, log)

    log("[3/4] 下载结果")
    download_dir = STORY_OUT / "_kaggle" / slug
    if download_dir.exists():
        shutil.rmtree(download_dir)
    download_dir.mkdir(parents=True, exist_ok=True)
    _capture(
        [kaggle, "kernels", "output", KAGGLE_KERNEL, "-p", str(download_dir)],
        log,
    )

    extracted_dir = download_dir / "flat"
    images = _extract_pngs(download_dir, extracted_dir)
    if not images:
        raise ImageGenerationError("Kaggle 任务完成，但没有找到任何图片。")
    if len(images) < len(prompts):
        log(f"只收到 {len(images)} / {len(prompts)} 张图片，其余场景会使用纸上占位画面。")

    log(f"[4/4] 归档 {len(images)} 张图片到 public/assets/story/{slug}/")
    story = attach_generated_images(story, images)
    save_story(story, slug)
    log(f"完成：{len(images)} 张手绘图已接入故事。")

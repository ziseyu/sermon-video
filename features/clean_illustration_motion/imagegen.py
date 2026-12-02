"""Generate consistent clean illustrations through a dedicated Kaggle kernel."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from typing import Callable

from .planner import PALETTES, STYLE_PRESETS
from .store import OUT_DIR, ROOT, attach_generated_images, load_story, save_story

HERE = Path(__file__).resolve().parent
KERNEL_DIR = HERE / "kaggle"
KAGGLE_KERNEL = os.environ.get(
    "ILLUSTRATED_KAGGLE_KERNEL",
    "selieyi/sermon-clean-illustration",
)
KAGGLE_TIMEOUT_MIN = int(os.environ.get("ILLUSTRATED_KAGGLE_TIMEOUT_MIN", "75"))


class ImageGenerationError(RuntimeError):
    pass


def _tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise ImageGenerationError(
            f"找不到 {name}。请先安装并登录 Kaggle CLI。"
        )
    return found


def _capture(
    command: list[str],
    log: Callable[[str], None],
    *,
    check: bool = True,
) -> str:
    log("$ " + " ".join(command))
    process = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"},
    )
    output = (process.stdout or "").strip()
    for line in output.splitlines():
        log("  " + line)
    if check and process.returncode != 0:
        raise ImageGenerationError(f"命令失败（退出码 {process.returncode}）")
    return output


def _wait_for_kernel(kaggle: str, log: Callable[[str], None]) -> None:
    deadline = time.time() + KAGGLE_TIMEOUT_MIN * 60
    last_status = ""
    while time.time() < deadline:
        time.sleep(20)
        output = _capture(
            [kaggle, "kernels", "status", KAGGLE_KERNEL],
            log,
            check=False,
        )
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
        f"等待 Kaggle 超时（{KAGGLE_TIMEOUT_MIN} 分钟）。"
    )


def _extract_images(download_dir: Path, flat_dir: Path) -> list[Path]:
    flat_dir.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()

    def copy_member(source: Path, archive: zipfile.ZipFile | None = None, member: str = "") -> None:
        name = Path(member or source.name).name
        suffix = Path(name).suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp"} or name in seen:
            return
        seen.add(name)
        destination = flat_dir / name
        if archive is None:
            shutil.copy2(source, destination)
        else:
            with archive.open(member) as reader, destination.open("wb") as writer:
                shutil.copyfileobj(reader, writer)

    for path in download_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            copy_member(path)
        elif path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for member in archive.namelist():
                    if not member.endswith("/"):
                        copy_member(path, archive, member)
    return sorted(
        (
            path
            for path in flat_dir.iterdir()
            if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        ),
        key=lambda item: item.name.lower(),
    )


def generate_images(slug: str, log: Callable[[str], None]) -> None:
    story = load_story(slug)
    prompts = [
        str(scene.get("visualPrompt") or "").strip()
        for scene in story["scenes"]
    ]
    if not prompts or any(not prompt for prompt in prompts):
        raise ImageGenerationError("有分镜缺少画面提示词，请先补全。")
    if len(prompts) > 20:
        raise ImageGenerationError("一次最多生成 20 张插画。")

    palette = PALETTES.get(story["palette"], PALETTES["dawn"])
    style = STYLE_PRESETS.get(story["style"], STYLE_PRESETS["editorial"])
    negative = (
        "text, typography, letters, watermark, logo, signature, frame, border, "
        "blurry, low quality, jpeg artifacts, oversaturated, photorealistic, "
        "3d render, cluttered, deformed, inconsistent style"
    )
    job = {
        "prompts": prompts,
        "negative": negative,
        "width": 1216,
        "height": 704,
        "steps": 30,
        "guidance": 6.2,
        "seed": 20261202,
        "style": style["label"],
        "palette": palette["label"],
    }
    KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    (KERNEL_DIR / "job.json").write_text(
        json.dumps(job, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    log(f"已准备 {len(prompts)} 张统一风格插画任务。")
    log("该功能使用独立 Kaggle kernel，不会覆盖讲道页的 prompts.json。")

    kaggle = _tool("kaggle")
    log(f"[1/4] 推送 Kaggle kernel：{KAGGLE_KERNEL}")
    _capture([kaggle, "kernels", "push", "-p", str(KERNEL_DIR)], log)

    log(f"[2/4] 等待 GPU 出图（最多 {KAGGLE_TIMEOUT_MIN} 分钟）")
    _wait_for_kernel(kaggle, log)

    log("[3/4] 下载结果")
    download_dir = OUT_DIR / "_kaggle" / slug
    if download_dir.exists():
        shutil.rmtree(download_dir)
    download_dir.mkdir(parents=True, exist_ok=True)
    _capture(
        [kaggle, "kernels", "output", KAGGLE_KERNEL, "-p", str(download_dir)],
        log,
    )

    images = _extract_images(download_dir, download_dir / "flat")
    if not images:
        raise ImageGenerationError("Kaggle 完成，但没有找到插画文件。")
    if len(images) < len(prompts):
        log(f"收到 {len(images)} / {len(prompts)} 张，其余场景会使用占位画面。")

    log(f"[4/4] 归档到 public/assets/illustrated/{slug}/")
    story = attach_generated_images(story, images)
    save_story(story, slug)
    log(f"完成：{len(images)} 张插画已接入。")

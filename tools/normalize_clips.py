#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 Pixabay / Coverr / Pexels 下载的素材统一成 1920x1080 / 30fps / 无音轨 / faststart。

为什么要做：4K 素材在 Remotion 里解码又慢又吃内存（本机容易 OOM），
统一到 1080p 后体积小一半以上，渲染稳得多。

用法：
    python tools/normalize_clips.py
    python tools/normalize_clips.py --provider coverr
    python tools/normalize_clips.py --provider pexels
    python tools/normalize_clips.py --crf 22 --force
    python tools/normalize_clips.py --ffmpeg "C:/path/to/ffmpeg.exe"
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "public" / "assets"
PROVIDERS = {
    "pixabay": ASSETS / "pixabay",
    "coverr": ASSETS / "coverr",
    "pexels": ASSETS / "pexels",
}


def probe(path: Path, ffprobe: str) -> dict:
    out = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    try:
        return json.loads(out.stdout)["streams"][0]
    except (json.JSONDecodeError, KeyError, IndexError):
        return {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--ffprobe", default="ffprobe")
    ap.add_argument("--crf", type=int, default=20, help="画质，越小越好（默认 20）")
    ap.add_argument("--force", action="store_true", help="已存在也重转")
    ap.add_argument(
        "--provider",
        choices=["all", "pixabay", "coverr", "pexels"],
        default="all",
        help="只处理某个素材源（默认全部）",
    )
    args = ap.parse_args()

    if not shutil.which(args.ffmpeg):
        sys.exit(f"找不到 ffmpeg：{args.ffmpeg}")

    done = skipped = failed = 0
    found = False
    selected = (
        list(PROVIDERS.items())
        if args.provider == "all"
        else [(args.provider, PROVIDERS[args.provider])]
    )

    for provider, src_dir in selected:
        clips = sorted(src_dir.glob("*.mp4"))
        if not clips:
            print(f"\n[{provider}] 没有素材：{src_dir}")
            continue
        found = True
        dst_dir = src_dir / "1080"
        dst_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n[{provider}] {len(clips)} 条")

        for src in clips:
            dest = dst_dir / src.name
            if dest.exists() and not args.force:
                print(f"skip  {src.name}")
                skipped += 1
                continue

            info = probe(src, args.ffprobe)
            w, h = info.get("width", 0), info.get("height", 0)
            print(f"transcode  {src.name}  ({w}x{h}) -> 1920x1080")

            cmd = [
                args.ffmpeg, "-y", "-loglevel", "error", "-i", str(src),
                "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30",
                "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf),
                "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart",
                str(dest),
            ]
            if subprocess.run(cmd).returncode != 0:
                print("  失败")
                failed += 1
                continue
            done += 1

    if not found:
        sys.exit("没有素材，请先运行 fetch_pixabay.py / fetch_coverr.py / fetch_pexels.py")

    print(f"\n完成 {done} / 跳过 {skipped} / 失败 {failed}")
    print("episode JSON 里用相对 public/ 的路径，例如：")
    print('  "src": "assets/pixabay/1080/clouds_sky__169951.mp4"')
    print('  "src": "assets/coverr/1080/clouds_sky__abc123.mp4"')
    print('  "src": "assets/pexels/1080/clouds_sky__34321791.mp4"')


if __name__ == "__main__":
    main()

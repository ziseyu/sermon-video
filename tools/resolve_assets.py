#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 episode JSON 里的 background.query 解析成实际存在的素材文件。

为什么需要：素材不进仓库（Pixabay 许可不允许原样再分发），
CI 每次现场下载，文件名虽然按查询稳定，但不该把 ID 写死在 JSON 里。
这里按 manifest 记录的顺序（= 下载时的打分顺序）取每个查询的第一条可用素材。

用法：
    python tools/resolve_assets.py episodes/sermon_matthew5.json
    # -> out/resolved/sermon_matthew5.json

渲染时用解析后的文件：
    npx remotion render SermonVideo out/x.mp4 --props=out/resolved/sermon_matthew5.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
PIXABAY = PUBLIC / "assets" / "pixabay"
PIXABAY_1080 = PIXABAY / "1080"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("episode", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "out" / "resolved")
    ap.add_argument(
        "--renderer",
        choices=["video", "offthread"],
        help="写入 videoRenderer：CI 用 offthread（渲染稳定），本地用 video（省内存）",
    )
    args = ap.parse_args()

    if not args.episode.exists():
        sys.exit(f"找不到 episode：{args.episode}")

    data = json.loads(args.episode.read_text(encoding="utf-8"))

    if args.renderer:
        data["videoRenderer"] = args.renderer
        print(f"videoRenderer = {args.renderer}")

    # query -> [文件名]（manifest 顺序即打分顺序）
    by_query: dict[str, list[str]] = {}
    manifest_path = PIXABAY / "manifest.json"
    if manifest_path.exists():
        for item in json.loads(manifest_path.read_text(encoding="utf-8")):
            q = item.get("query") or ""
            f = item.get("file") or ""
            if q and f:
                by_query.setdefault(q, []).append(f)

    # 同一个 query 命中多个场景时轮换取素材，避免整期重复同一个镜头
    cursor: dict[str, int] = {}

    missing = 0
    for i, scene in enumerate(data.get("scenes", [])):
        bg = scene.get("background")
        if not bg or bg.get("kind") == "ambient":
            continue

        query = bg.get("query")
        src = bg.get("src")

        resolved = None
        if query:
            usable = [n for n in by_query.get(query, []) if (PIXABAY_1080 / n).exists()]
            if usable:
                k = cursor.get(query, 0)
                resolved = f"assets/pixabay/1080/{usable[k % len(usable)]}"
                cursor[query] = k + 1

        if resolved is None and src and (PUBLIC / src).exists():
            resolved = src

        if resolved is None:
            missing += 1
            print(f"  [scene {i}] 找不到素材（query={query!r}, src={src!r}）", file=sys.stderr)
            continue

        if resolved != src:
            print(f"  [scene {i}] {query or src} -> {resolved}")
        bg["src"] = resolved

    args.out.mkdir(parents=True, exist_ok=True)
    dest = args.out / args.episode.name
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n已写出：{dest}")
    if missing:
        print(f"警告：{missing} 个场景没有可用素材（会渲染失败，先跑 fetch + normalize）")


if __name__ == "__main__":
    main()

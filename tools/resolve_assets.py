#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 episode JSON 里的 background.query 解析成实际存在的素材文件。

为什么需要：素材不进仓库，CI 每次现场下载，文件名虽然按查询稳定，
但不该把 ID 写死在 JSON 里。这里按 manifest 记录的顺序
（= 下载时的打分顺序）取每个查询的可用素材。

Pixabay 和 Coverr 的清单会合并；如果场景写了 background.provider，
则只从该素材源取，避免串源。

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
ASSETS = PUBLIC / "assets"

# dict 顺序就是无 provider 时的优先顺序：保持老 episode 的 Pixabay 行为不变。
PROVIDER_DIRS = {
    "pixabay": ASSETS / "pixabay",
    "coverr": ASSETS / "coverr",
    "pexels": ASSETS / "pexels",
}


def build_index(
    provider_dirs: dict[str, Path] | None = None,
) -> dict[str, list[tuple[str, str]]]:
    """query -> [(provider, 1080p 文件名)]，保留各 manifest 原有顺序。"""
    provider_dirs = provider_dirs or PROVIDER_DIRS
    by_query: dict[str, list[tuple[str, str]]] = {}
    for provider, src_dir in provider_dirs.items():
        manifest = src_dir / "manifest.json"
        if not manifest.exists():
            continue
        try:
            items = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"警告：{manifest} 不是合法 JSON，跳过", file=sys.stderr)
            continue

        for item in items:
            query = str(item.get("query") or "")
            name = str(item.get("file") or "")
            if not query or not name or Path(name).name != name:
                continue
            if not (src_dir / "1080" / name).is_file():
                continue
            pair = (provider, name)
            bucket = by_query.setdefault(query, [])
            if pair not in bucket:
                bucket.append(pair)
    return by_query


def resolve_backgrounds(
    data: dict,
    by_query: dict[str, list[tuple[str, str]]],
) -> int:
    """原地改写 background.src，返回找不到素材的场景数。"""
    cursor: dict[str, int] = {}
    missing = 0

    for i, scene in enumerate(data.get("scenes", [])):
        bg = scene.get("background")
        if not bg or bg.get("kind") == "ambient":
            continue

        query = str(bg.get("query") or "").strip()
        src = bg.get("src")
        provider = str(bg.get("provider") or "").strip().lower()
        if provider and provider not in PROVIDER_DIRS:
            missing += 1
            print(
                f"  [scene {i}] 未知素材源 provider={provider!r}",
                file=sys.stderr,
            )
            continue

        resolved = None
        if query:
            cursor_key = f"{query}|{provider or 'any'}"
            usable = [
                (p, name)
                for p, name in by_query.get(query, [])
                if not provider or p == provider
            ]
            if usable:
                k = cursor.get(cursor_key, 0)
                found_provider, found_name = usable[k % len(usable)]
                resolved = f"assets/{found_provider}/1080/{found_name}"
                cursor[cursor_key] = k + 1

        if resolved is None and src and (PUBLIC / src).exists():
            resolved = src

        if resolved is None:
            missing += 1
            print(
                f"  [scene {i}] 找不到素材"
                f"（query={query!r}, provider={provider or 'any'!r}, src={src!r}）",
                file=sys.stderr,
            )
            continue

        if resolved != src:
            label = f"{provider}:" if provider else ""
            print(f"  [scene {i}] {label}{query or src} -> {resolved}")
        bg["src"] = resolved

    return missing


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

    missing = resolve_backgrounds(data, build_index())

    args.out.mkdir(parents=True, exist_ok=True)
    dest = args.out / args.episode.name
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n已写出：{dest}")
    if missing:
        print(
            f"警告：{missing} 个场景没有可用素材（会渲染失败，先跑 fetch + normalize）"
        )


if __name__ == "__main__":
    main()

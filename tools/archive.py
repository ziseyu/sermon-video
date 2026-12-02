#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
素材档案：给每个下载过的视频/图片留一份可检索的记录。

为什么要有它：
    · 同一素材可能已经下过，或者传进一刻相册又下回来；光看文件名认不出，
      容易被重复下载。档案里有 MD5，可以按内容认领。
    · 以后想让 AI 帮你找素材，需要「关键词 / 标签 / 标题 / 来源」这些语义信息，
      而视频文件本身带不了。档案就是给 AI 看的索引。

产物：
    public/assets/archive.json   机器可读（AI 检索用）
    out/ARCHIVE.md               人看/给 AI 读的表格

用法：
    python tools/archive.py                  # 重建档案并打印摘要
    python tools/archive.py --find candle    # 按关键词/标签/标题/作者搜
    python tools/archive.py --print          # 只打印 ARCHIVE.md，不写文件
    python tools/archive.py --json 某路径    # 指定 archive.json 输出位置
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import credits

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "public" / "assets"
ARCHIVE = ASSETS / "archive.json"
MARKDOWN = ROOT / "out" / "ARCHIVE.md"


def _tags_of(text: str) -> str:
    return ", ".join(t.strip() for t in str(text or "").split(",") if t.strip())


def _load_prior() -> list[dict]:
    """读上一版 archive.json；读不懂就当没有。"""
    if not ARCHIVE.exists():
        return []
    try:
        data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    items = data.get("items") if isinstance(data, dict) else data
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _id_from_file(name: str) -> str:
    """老档案没有 id 时，从文件名 candle__1652305.jpg 里把 id 捡回来。"""
    match = re.search(r"__([0-9A-Za-z_-]+)$", Path(str(name or "")).stem)
    return match.group(1) if match else ""


def _key(item: dict) -> str:
    """认一条素材用的身份：优先 MD5，其次 来源+文件名。"""
    md5 = str(item.get("md5") or "")
    if md5:
        return f"md5:{md5}"
    return f"src:{item.get('provider') or ''}:{item.get('file') or ''}"


def build() -> list[dict]:
    """从磁盘重建档案，并与旧档案合并：文件删了/传网盘了，记录也不丢。"""
    records = credits.collect()
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    present: dict[str, dict] = {}
    for rec in records:
        if int(rec.get("size") or 0) < 1024:   # 48 字节的残包不是素材
            continue
        meta = credits.SOURCES.get(rec.get("provider"), credits.SOURCES["unknown"])
        item = {
            "file": rec.get("file"),
            "rel": rec.get("rel"),
            "kind": rec.get("kind"),
            "provider": rec.get("provider"),
            "source": meta.get("label"),
            "id": rec.get("id") or _id_from_file(rec.get("file")),
            "title": rec.get("title") or "",
            "tags": _tags_of(rec.get("tags")),
            "query": rec.get("query") or "",
            "author": rec.get("author") or "",
            "page": rec.get("page") or "",
            "license": rec.get("license") or "",
            "width": rec.get("width") or 0,
            "height": rec.get("height") or 0,
            "duration": rec.get("duration"),
            "size": rec.get("size") or 0,
            "md5": rec.get("md5") or "",
            "present": True,
            "archived_at": now,
        }
        present[_key(item)] = item

    items: list[dict] = []
    seen: set[str] = set()
    for old in _load_prior():
        if int(old.get("size") or 0) < 1024 or _key(old) in seen:
            continue
        key = _key(old)
        seen.add(key)
        if key in present:
            cur = present.pop(key)
            cur["archived_at"] = old.get("archived_at") or cur["archived_at"]
            # 旧记录里的语义信息（如手工补的标签）不能丢
            if not cur["tags"]:
                cur["tags"] = _tags_of(old.get("tags"))
            items.append(cur)
        else:
            old["present"] = False
            if not old.get("id"):
                old["id"] = _id_from_file(old.get("file"))
            items.append(old)
    items.extend(present.values())
    items.sort(key=lambda x: (x["kind"] or "", x["provider"] or "", x["file"] or ""))
    return items


def write(items: list[dict], json_path: Path = ARCHIVE) -> Path:
    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "note": "按文件 MD5 存档的素材索引；AI 可读 json，人看 ARCHIVE.md。",
        "count": len(items),
        "items": items,
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return json_path


def render_markdown(items: list[dict]) -> str:
    lines = [
        "# 素材档案",
        "",
        f"生成时间：{time.strftime('%Y-%m-%d %H:%M')}　共 {len(items)} 条",
        "",
        "供人查阅，也供 AI 检索。按 MD5 记录，文件改名后仍可认领。",
        "",
        "| 文件 | 类型 | 状态 | 来源 | 标题 | 标签 | 关键词 | 分辨率 | 时长 | MD5 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for it in items:
        dims = f"{it['width']}×{it['height']}" if it.get("width") else "—"
        dur = f"{it['duration']}s" if it.get("duration") else "—"
        lines.append(
            "| {file} | {kind} | {state} | {source} | {title} | {tags} | {query} | {dims} | {dur} | {md5} |".format(
                file=it.get("file") or "",
                kind="视频" if it.get("kind") == "video" else "图片",
                state="本地" if it.get("present") else "已归档/云盘",
                source=it.get("source") or "",
                title=(it.get("title") or "").replace("|", "\\|")[:60],
                tags=(it.get("tags") or "").replace("|", "\\|")[:80],
                query=it.get("query") or "",
                dims=dims,
                dur=dur,
                md5=(it.get("md5") or "")[:12],
            )
        )
    lines.append("")
    return "\n".join(lines)


def find(term: str) -> list[dict]:
    term = term.lower().strip()
    if not term:
        return []
    fields = ("file", "title", "tags", "query", "author", "provider", "md5", "id")
    return [
        it for it in build()
        if any(term in str(it.get(f) or "").lower() for f in fields)
    ]


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    ap = argparse.ArgumentParser(description="重建素材档案 / 按关键词检索")
    ap.add_argument("--find", help="关键词：匹配文件名/标题/标签/作者/来源")
    ap.add_argument("--json", default=str(ARCHIVE), help="archive.json 输出路径")
    ap.add_argument("--print", action="store_true", help="只打印 Markdown，不写文件")
    args = ap.parse_args()

    if args.find:
        hits = find(args.find)
        print(f"匹配 “{args.find}”：{len(hits)} 条")
        for it in hits:
            print(f"  [{it['source']}] {it['file']}  {it['width']}×{it['height']}")
            if it["title"]:
                print(f"    标题：{it['title'][:70]}")
            if it["tags"]:
                print(f"    标签：{it['tags'][:100]}")
        return

    items = build()
    if args.print:
        print(render_markdown(items))
        return
    dest = write(items, Path(args.json))
    md = render_markdown(items)
    MARKDOWN.parent.mkdir(parents=True, exist_ok=True)
    MARKDOWN.write_text(md, encoding="utf-8")
    videos = sum(1 for i in items if i["kind"] == "video")
    images = sum(1 for i in items if i["kind"] == "image")
    here = sum(1 for i in items if i.get("present"))
    print(f"档案：{len(items)} 条（视频 {videos} / 图片 {images}；本地 {here} / 已归档 {len(items) - here}）")
    print(f"  {dest}")
    print(f"  {MARKDOWN}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
素材档案：给每个下载过的视频/图片留一份可检索的记录。

为什么要有它：
    · 同一素材可能已经下过，或者传进一刻相册又下回来；光看文件名认不出，
      容易被重复下载。档案里有 MD5，可以按内容认领。
    · 以后想让 AI 帮你找素材，需要「关键词 / 标签 / 标题 / 来源」这些语义信息，
      而视频文件本身带不了。档案就是给 AI 看的索引。
    · 和一刻相册联动后，每条还记录云端 fsid，云盘里删了也能看出来。

产物：
    public/assets/archive.json   机器可读（AI 检索 + 云端状态）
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
import threading
import time
from pathlib import Path

import credits

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "public" / "assets"
ARCHIVE = ASSETS / "archive.json"
MARKDOWN = ROOT / "out" / "ARCHIVE.md"

_LOCK = threading.RLock()
# 云盘按 provider 分开存：yike 一刻相册，以后加 123 直接加一个 key。
# 老档案的 cloud_fsid/cloud_present 会迁移到 clouds.yike。
LEGACY_CLOUD_FIELDS = (
    "cloud_fsid", "cloud_name", "cloud_size", "cloud_mtime",
    "cloud_present", "cloud_seen_at", "uploaded_at",
)
SEMANTIC_FIELDS = (
    "provider", "source", "title", "tags", "query", "author", "page",
    "license", "id", "width", "height", "duration",
)


def _tags_of(text: str) -> str:
    return ", ".join(t.strip() for t in str(text or "").split(",") if t.strip())


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _clouds_of(item: dict) -> dict:
    clouds = item.get("clouds")
    if not isinstance(clouds, dict):
        clouds = {}
        item["clouds"] = clouds
    return clouds


def _cloud_of(item: dict, provider: str, create: bool = False) -> dict | None:
    clouds = item.get("clouds")
    if not isinstance(clouds, dict):
        if not create:
            return None
        clouds = {}
        item["clouds"] = clouds
    entry = clouds.get(provider)
    if not isinstance(entry, dict):
        if not create:
            return None
        entry = {}
        clouds[provider] = entry
    return entry


def _cloud_entries(item: dict) -> list[dict]:
    clouds = item.get("clouds")
    if not isinstance(clouds, dict):
        return []
    return [entry for entry in clouds.values() if isinstance(entry, dict)]


def _migrate_clouds(item: dict) -> dict:
    """把老的扁平 cloud_* 字段搬进 clouds.yike，之后只认 provider 分桶。"""
    if not any(field in item for field in LEGACY_CLOUD_FIELDS):
        return item
    entry = _cloud_of(item, "yike", create=True)
    if item.get("cloud_fsid"):
        entry["fsid"] = str(item["cloud_fsid"])
    if item.get("cloud_name"):
        entry["name"] = item["cloud_name"]
    if item.get("cloud_size") is not None:
        entry["size"] = int(item.get("cloud_size") or 0)
    if item.get("cloud_mtime") is not None:
        entry["mtime"] = int(item.get("cloud_mtime") or 0)
    if item.get("cloud_present") is not None:
        entry["present"] = item["cloud_present"]
    if item.get("cloud_seen_at"):
        entry["seen_at"] = item["cloud_seen_at"]
    if item.get("uploaded_at"):
        entry["uploaded_at"] = item["uploaded_at"]
    for field in LEGACY_CLOUD_FIELDS:
        item.pop(field, None)
    return item


def load() -> dict:
    """读现有档案；读不懂就当空档案。"""
    if not ARCHIVE.exists():
        return {"generated_at": "", "items": []}
    try:
        data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"generated_at": "", "items": []}
    if isinstance(data, list):
        return {"generated_at": "", "items": [_migrate_clouds(i) for i in data if isinstance(i, dict)]}
    items = data.get("items")
    return {
        "generated_at": data.get("generated_at") or "",
        "note": data.get("note") or "",
        "items": [_migrate_clouds(i) for i in items if isinstance(i, dict)]
        if isinstance(items, list) else [],
    }


def save_items(items: list[dict], json_path: Path = ARCHIVE, note: str = "") -> Path:
    """原子写入：先写 .tmp 再替换，避免断电/并发留下半个 json。"""
    items = [_migrate_clouds(i) for i in items]
    payload = {
        "generated_at": _now(),
        "note": note or "按文件 MD5 存档的素材索引；AI 可读 json，人看 ARCHIVE.md。",
        "count": len(items),
        "items": items,
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = json_path.with_name(json_path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(json_path)
    return json_path


def _id_from_file(name: str) -> str:
    """老档案没有 id 时，从文件名 candle__1652305.jpg 里把 id 捡回来。"""
    match = re.search(r"__([0-9A-Za-z_-]+)$", Path(str(name or "")).stem)
    return match.group(1) if match else ""


def _key(item: dict) -> str:
    """认一条素材用的身份：优先 MD5，其次 来源+文件名。"""
    md5 = str(item.get("md5") or "").lower()
    if md5:
        return f"md5:{md5}"
    return f"src:{item.get('provider') or ''}:{item.get('file') or ''}"


def _cloud_hit(items: list[dict], md5: str = "", name: str = "",
               fsid: str = "", provider: str | None = None) -> dict | None:
    """按 fsid → MD5 → 文件名找档案里的一条。provider 给了就只看那个云盘。"""
    fsid = str(fsid or "")
    md5 = str(md5 or "").lower()
    name = str(name or "")
    if fsid:
        for item in items:
            clouds = item.get("clouds") if isinstance(item.get("clouds"), dict) else {}
            entries = [clouds.get(provider)] if provider else list(clouds.values())
            if any(isinstance(e, dict) and str(e.get("fsid") or "") == fsid
                   for e in entries):
                return item
    if md5:
        for item in items:
            if str(item.get("md5") or "").lower() == md5:
                return item
    if name:
        for item in items:
            if str(item.get("file") or "") == name:
                return item
    return None


def build() -> list[dict]:
    """从磁盘重建档案，并与旧档案合并：文件删了/传网盘了，记录也不丢。"""
    records = credits.collect()
    now = _now()
    prior = load().get("items") or []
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
    for old in prior:
        if int(old.get("size") or 0) < 1024 or _key(old) in seen:
            continue
        key = _key(old)
        seen.add(key)
        if key in present:
            cur = present.pop(key)
            cur["archived_at"] = old.get("archived_at") or cur["archived_at"]
            # 云端状态是档案独有的，磁盘扫描补不出来
            if isinstance(old.get("clouds"), dict) and not cur.get("clouds"):
                cur["clouds"] = old["clouds"]
            # 旧记录里的语义信息（如手工补的标签）不能丢
            if not cur["tags"]:
                cur["tags"] = _tags_of(old.get("tags"))
            if str(cur.get("provider") or "") in ("", "unknown", "yike") and \
                    str(old.get("provider") or "") not in ("", "unknown", "yike"):
                for field in SEMANTIC_FIELDS:
                    if old.get(field) not in (None, "", 0):
                        cur[field] = old[field]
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
    with _LOCK:
        return save_items(items, json_path)


# ---------------------------------------------------------------- 一刻相册联动


def mark_cloud(fsid: str, name: str = "", md5: str = "", size: int = 0,
               mtime: int = 0, uploaded: bool = False,
               provider: str = "yike", album: str = "", tid: str = "") -> dict | None:
    """上传成功 / 云盘事件：把某条素材标成「在这个云盘」。"""
    with _LOCK:
        payload = load()
        items = payload.get("items") or []
        hit = _cloud_hit(items, md5=md5, name=name, fsid=fsid, provider=provider)
        if hit is None:
            return None
        entry = _cloud_of(hit, provider, create=True)
        entry["fsid"] = str(fsid)
        entry["name"] = name or hit.get("file") or ""
        entry["size"] = int(size or hit.get("size") or 0)
        entry["mtime"] = int(mtime or 0)
        entry["present"] = True
        entry["seen_at"] = _now()
        if album:
            entry["album"] = str(album)
            entry["tid"] = str(tid or "")
        if uploaded:
            entry["uploaded_at"] = _now()
        if not hit.get("md5") and md5:
            hit["md5"] = str(md5).lower()
        save_items(items)
        return hit


def mark_cloud_deleted(fsid: str, provider: str = "yike") -> dict | None:
    """云盘里删除了：标这个 provider 的 present=False（本地记录仍保留）。"""
    with _LOCK:
        payload = load()
        items = payload.get("items") or []
        hit = _cloud_hit(items, fsid=fsid, provider=provider)
        if hit is None:
            return None
        entry = _cloud_of(hit, provider, create=True)
        entry["present"] = False
        entry["seen_at"] = _now()
        save_items(items)
        return hit


def sync_cloud(files: list[dict], provider: str = "yike") -> dict:
    """用某个云盘的文件列表刷新档案：命中标在云盘，之前有 fsid 但这回没出现的标删除。

    匹配顺序：MD5 → 文件名。云盘列表通常带 md5，所以改名也能认。
    """
    with _LOCK:
        payload = load()
        items = payload.get("items") or []
        now = _now()
        seen_fsids: set[str] = set()
        matched = 0
        for cloud in files:
            fsid = str(cloud.get("fsid") or "")
            if not fsid:
                continue
            seen_fsids.add(fsid)
            hit = _cloud_hit(
                items,
                md5=cloud.get("md5") or "",
                name=cloud.get("name") or "",
                fsid=fsid,
                provider=provider,
            )
            if hit is None:
                continue
            entry = _cloud_of(hit, provider, create=True)
            entry["fsid"] = fsid
            entry["name"] = cloud.get("name") or hit.get("file") or ""
            entry["size"] = int(cloud.get("size") or hit.get("size") or 0)
            entry["mtime"] = int(cloud.get("mtime") or 0)
            entry["present"] = True
            entry["seen_at"] = now
            matched += 1
        deleted = 0
        for hit in items:
            entry = _cloud_of(hit, provider)
            fsid = str((entry or {}).get("fsid") or "")
            if fsid and fsid not in seen_fsids:
                if entry.get("present") is not False:
                    deleted += 1
                entry["present"] = False
                entry["seen_at"] = now
        save_items(items)
        local_only = sum(1 for h in items if h.get("present") and not any(
            e.get("present") for e in _cloud_entries(h)))
        cloud_only = sum(1 for h in items if not h.get("present") and any(
            e.get("present") for e in _cloud_entries(h)))
        missing = sum(1 for h in items if not h.get("present")
                      and _cloud_entries(h)
                      and all(e.get("present") is False for e in _cloud_entries(h)))
        return {
            "cloud_files": len(files),
            "matched": matched,
            "deleted": deleted,
            "local_only": local_only,
            "cloud_only": cloud_only,
            "missing": missing,
            "total": len(items),
        }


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
        clouds = _cloud_entries(it)
        if it.get("present"):
            state = "本地"
        elif any(c.get("present") for c in clouds):
            state = "仅云盘"
        elif clouds and all(c.get("present") is False for c in clouds):
            state = "两处都没有"
        else:
            state = "已归档（未同步）"
        lines.append(
            "| {file} | {kind} | {state} | {source} | {title} | {tags} | {query} | {dims} | {dur} | {md5} |".format(
                file=it.get("file") or "",
                kind="视频" if it.get("kind") == "video" else "图片",
                state=state,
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
    fields = ("file", "title", "tags", "query", "author", "provider", "md5", "id", "clouds")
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
            cloud = "☁" if any(c.get("present") for c in _cloud_entries(it)) else ""
            print(f"  [{it['source']}]{cloud} {it['file']}  {it['width']}×{it['height']}")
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
    cloud = sum(1 for i in items if any(c.get("present") for c in _cloud_entries(i)))
    print(f"档案：{len(items)} 条（视频 {videos} / 图片 {images}；本地 {here} / 云盘 {cloud}）")
    print(f"  {dest}")
    print(f"  {MARKDOWN}")


if __name__ == "__main__":
    main()

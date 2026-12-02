#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
素材署名清单：把 public/assets 里的视频/图片，对照各源 manifest，生成一份可声明的来源清单。

为什么要有它：素材是从 Pixabay / Coverr / Pexels 下载的，文件拷来拷去之后，
光看名字（clouds_sky__169951.mp4）根本不知道是哪来的。这份清单把
「文件 → 网站 → 作者 → 原始页面 → 授权」固定下来，发视频时好声明。

用法：
    python tools/credits.py                 # 生成 out/CREDITS.md，并刷新登记簿
    python tools/credits.py --print         # 只打印，不写文件
    python tools/credits.py --update        # 只刷新 public/assets/credits.json
    python tools/credits.py --scan D:/下载   # 认领一堆外部文件（比如从一刻相册下回来的）
    python tools/credits.py --out 某路径.md

两个层面：
  · CREDITS.md —— 给人看/抄声明的表格
  · credits.json —— 机器登记簿，按 MD5 记录每个文件来自哪个站、作者是谁

为什么要 MD5：素材传进一刻相册这类网盘后，网站/作者信息会丢，文件也可能被改名。
但文件内容不变，所以用 MD5 指纹认领：把从网盘下回来的文件交给 --scan，
它会告诉你每一条原本来自哪里。

清单从各源的 manifest.json 拼出来，不联网。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "public" / "assets"
OUT = ROOT / "out"
REGISTRY = ASSETS / "credits.json"


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

# 源 → 网站、授权名、授权页、是否要求署名
SOURCES: dict[str, dict] = {
    "pixabay": {
        "label": "Pixabay",
        "site": "https://pixabay.com",
        "license": "Pixabay Content License",
        "license_url": "https://pixabay.com/service/license-summary/",
        "attribution_required": False,
        "note": "可免费商用、可修改；不强制署名，但注明来源更稳妥。不得把素材原样再分发。",
    },
    "coverr": {
        "label": "Coverr",
        "site": "https://coverr.co",
        "license": "Coverr License",
        "license_url": "https://coverr.co/license",
        "attribution_required": False,
        "note": "可免费商用；不强制署名。",
    },
    "pexels": {
        "label": "Pexels",
        "site": "https://www.pexels.com",
        "license": "Pexels License",
        "license_url": "https://www.pexels.com/license/",
        "attribution_required": False,
        "note": "可免费商用、可修改；不强制署名。",
    },
    "yike": {
        "label": "一刻相册回传",
        "site": "https://photo.baidu.com",
        "license": "来源见档案",
        "license_url": "",
        "attribution_required": False,
        "note": "从一刻相册拉回的文件；若档案里有同 MD5 记录，会沿用原来源。",
    },
    "ai": {
        "label": "AI 生成（Kaggle SDXL）",
        "site": "https://www.kaggle.com",
        "license": "本机生成，归项目所有",
        "license_url": "",
        "attribution_required": False,
        "note": "本项目用 Kaggle 免费 GPU 跑 SDXL 生成的图片。",
    },
    "unknown": {
        "label": "来源未知",
        "site": "",
        "license": "未知",
        "license_url": "",
        "attribution_required": True,
        "note": "没有找到对应的 manifest 记录，多半是手动拷进来的。请自行补充来源。",
    },
}

VIDEO_DIRS = ["pixabay", "coverr", "pexels", "backgrounds"]


def _read_manifest(provider: str) -> list[dict]:
    path = ASSETS / provider / "manifest.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def _manifest_index() -> dict[str, dict]:
    """文件名 → manifest 记录（三源合并，先到先得）。"""
    index: dict[str, dict] = {}
    for provider in ("pixabay", "coverr", "pexels"):
        for item in _read_manifest(provider):
            name = str(item.get("file") or "")
            if not name or name in index:
                continue
            index[name] = {"provider": provider, **item}
    return index


def _file_dir(provider: str, name: str) -> str:
    """返回相对 public/ 的路径前缀，例如 assets/pexels/1080/。"""
    if provider in ("pixabay", "coverr", "pexels"):
        return f"assets/{provider}/1080/"
    if provider == "backgrounds":
        return "assets/backgrounds/"
    return f"assets/{provider}/"


def collect() -> list[dict]:
    """扫描磁盘上的素材文件，逐条附上来源信息。"""
    index = _manifest_index()
    records: list[dict] = []

    for provider in VIDEO_DIRS:
        base = ASSETS / provider / ("1080" if provider in ("pixabay", "coverr", "pexels") else "")
        if not base.exists():
            continue
        sub = "1080" if provider in ("pixabay", "coverr", "pexels") else ""
        for path in sorted(base.glob("*.mp4")):
            hit = index.get(path.name)
            rel = f"assets/{provider}/{sub + '/' if sub else ''}{path.name}"
            stamp = {"file": path.name, "kind": "video", "rel": rel,
                     "size": path.stat().st_size, "md5": md5_of(path)}
            if hit:
                src = hit["provider"]
                records.append({
                    **stamp,
                    "provider": src,
                    "title": hit.get("title") or hit.get("tags") or "",
                    "author": hit.get("user") or hit.get("photographer") or "",
                    "page": hit.get("pageURL") or hit.get("page") or "",
                    "license": hit.get("license") or SOURCES.get(src, {}).get("license", ""),
                    "query": hit.get("query") or "",
                    "tags": hit.get("tags") or "",
                    "width": hit.get("width") or 0,
                    "height": hit.get("height") or 0,
                    "duration": hit.get("duration"),
                    "id": hit.get("id"),
                })
            else:
                records.append({
                    **stamp,
                    "provider": "unknown",
                    "title": "", "author": "", "page": "", "license": "", "query": "",
                    "tags": "", "width": 0, "height": 0, "duration": None,
                })

    # 一刻相册拉回、且档案里认不出原来源的文件
    yike_video = ASSETS / "yike" / "1080"
    if yike_video.exists():
        for path in sorted(yike_video.glob("*.mp4")):
            if path.stat().st_size < 1024:
                continue
            records.append({
                "file": path.name, "kind": "video", "provider": "yike",
                "rel": f"assets/yike/1080/{path.name}",
                "size": path.stat().st_size, "md5": md5_of(path),
                "title": "", "author": "", "page": "",
                "license": SOURCES["yike"]["license"], "query": "",
                "tags": "", "width": 0, "height": 0, "duration": None, "id": None,
            })

    ai_dir = ASSETS / "ai"
    if ai_dir.exists():
        for path in sorted(ai_dir.rglob("*.png")):
            if path.stat().st_size < 1024:
                continue
            records.append({
                "file": path.name, "kind": "image", "provider": "ai",
                "rel": path.relative_to(ROOT / "public").as_posix(),
                "size": path.stat().st_size, "md5": md5_of(path),
                "title": "AI 生成插画", "author": "本项目", "page": "",
                "license": SOURCES["ai"]["license"], "query": "",
                "tags": "", "width": 0, "height": 0, "duration": None,
            })

    # Pixabay / Pexels 搜到的图片
    for provider in ("pixabay", "pexels"):
        base = ASSETS / provider / "images"
        if not base.exists():
            continue
        index: dict[str, dict] = {}
        manifest = base / "manifest.json"
        if manifest.exists():
            try:
                for item in json.loads(manifest.read_text(encoding="utf-8")):
                    name = str(item.get("file") or "")
                    if name:
                        index[name] = item
            except json.JSONDecodeError:
                pass
        for path in sorted(base.iterdir()):
            if path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                continue
            if path.stat().st_size < 1024:
                continue
            hit = index.get(path.name, {})
            records.append({
                "file": path.name, "kind": "image", "provider": provider,
                "rel": f"assets/{provider}/images/{path.name}",
                "size": path.stat().st_size, "md5": md5_of(path),
                "title": hit.get("title") or hit.get("tags") or "",
                "author": hit.get("user") or "",
                "page": hit.get("pageURL") or "",
                "license": SOURCES.get(provider, {}).get("license", ""),
                "query": hit.get("query") or "",
                "tags": hit.get("tags") or "",
                "width": hit.get("width") or 0,
                "height": hit.get("height") or 0,
                "duration": None,
                "id": hit.get("id"),
            })

    yike_images = ASSETS / "yike" / "images"
    if yike_images.exists():
        for path in sorted(yike_images.iterdir()):
            if path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                continue
            if path.stat().st_size < 1024:
                continue
            records.append({
                "file": path.name, "kind": "image", "provider": "yike",
                "rel": f"assets/yike/images/{path.name}",
                "size": path.stat().st_size, "md5": md5_of(path),
                "title": "", "author": "", "page": "",
                "license": SOURCES["yike"]["license"], "query": "",
                "tags": "", "width": 0, "height": 0, "duration": None, "id": None,
            })

    return records


def _cell(text: str) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(records: list[dict]) -> str:
    groups: dict[str, list[dict]] = {}
    for rec in records:
        groups.setdefault(rec["provider"], []).append(rec)

    lines = [
        "# 素材署名清单",
        "",
        f"生成时间：{time.strftime('%Y-%m-%d %H:%M')}",
        "",
        "本文件由 sermon-video 工作台生成，列出所有下载素材的网站来源、作者和授权。",
        "发视频时可以直接照抄下面的「声明建议」。",
        "",
        f"共 {len(records)} 个素材。",
        "",
    ]

    order = ["pixabay", "coverr", "pexels", "ai", "unknown"]
    for provider in order:
        items = groups.get(provider)
        if not items:
            continue
        meta = SOURCES.get(provider, SOURCES["unknown"])
        lines.append(f"## {meta['label']}")
        if meta["site"]:
            lines.append(f"- 网站：{meta['site']}")
        if meta["license_url"]:
            lines.append(f"- 授权：{meta['license']}（{meta['license_url']}）")
        else:
            lines.append(f"- 授权：{meta['license']}")
        lines.append(f"- 说明：{meta['note']}")
        if provider != "unknown":
            names = "、".join(sorted({i["author"] for i in items if i["author"]})) or "未记录"
            lines.append(f"- 声明建议：本视频部分素材来自 {meta['label']}（{meta['site']}），作者：{names}。")
        lines.append("")
        if provider == "ai":
            lines.append("| 文件 | 路径 | 指纹 | 说明 |")
            lines.append("|---|---|---|---|")
            for it in items:
                lines.append(
                    f"| {_cell(it['file'])} | {_cell(it['rel'])} | "
                    f"{_cell(str(it.get('md5') or '')[:10])} | 本项目生成 |"
                )
        else:
            lines.append("| 文件 | 标题 / 关键词 | 作者 | 原始页面 | 指纹 |")
            lines.append("|---|---|---|---|---|")
            for it in items:
                lines.append(
                    f"| {_cell(it['file'])} | {_cell(it['title'])} | "
                    f"{_cell(it['author']) or '未记录'} | {_cell(it['page']) or '—'} | "
                    f"{_cell(str(it.get('md5') or '')[:10])} |"
                )
        lines.append("")

    if groups.get("unknown"):
        lines += [
            "> ⚠ 「来源未知」的文件没有 manifest 记录，发布前请自己补上来源或署名。",
            "",
        ]

    lines += [
        "---",
        "",
        "## 关于指纹",
        "",
        "「指纹」是文件的 MD5 前 10 位。素材传进网盘（例如一刻相册）再下回来时，",
        "网站、作者这些信息会丢，甚至文件名也会变；但**文件内容不变，指纹就不变**。",
        "把下回来的文件交给 `python tools/credits.py --scan <目录>`，就能按指纹认出来源。",
        "完整登记数据在 `public/assets/credits.json`。",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- 登记簿 / 认领


def update_registry(records: list[dict]) -> Path:
    """把「MD5 → 来源」写成 public/assets/credits.json。"""
    items = []
    for rec in records:
        if rec.get("provider") == "unknown" or not rec.get("md5"):
            continue
        items.append({
            "md5": rec["md5"],
            "size": rec.get("size"),
            "file": rec["file"],
            "kind": rec.get("kind"),
            "provider": rec["provider"],
            "title": rec.get("title"),
            "author": rec.get("author"),
            "page": rec.get("page"),
            "license": rec.get("license"),
            "query": rec.get("query"),
            "tags": rec.get("tags") or "",
            "width": rec.get("width") or 0,
            "height": rec.get("height") or 0,
            "duration": rec.get("duration"),
            "id": rec.get("id"),
        })
    seen = {str(i.get("md5") or "").lower() for i in items}
    for old in _load_registry().get("items") or []:
        md5 = str(old.get("md5") or "").lower()
        if not md5 or md5 in seen:
            continue
        if str(old.get("provider") or "") in ("", "unknown"):
            continue
        seen.add(md5)
        items.append(old)
    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "note": "按文件 MD5 登记素材来源。从网盘下回来的文件可以用 --scan 认领。",
        "items": items,
    }
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return REGISTRY


def _load_registry() -> dict:
    if not REGISTRY.exists():
        return {"items": []}
    try:
        return json.loads(REGISTRY.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"items": []}


def with_registry(records: list[dict]) -> list[dict]:
    """补上登记簿里已有、但本地已经删除/上传云盘的条目，让署名清单不丢记录。"""
    seen = {str(r.get("md5") or "").lower() for r in records if r.get("md5")}
    extra = []
    for old in _load_registry().get("items") or []:
        md5 = str(old.get("md5") or "").lower()
        provider = str(old.get("provider") or "")
        if not md5 or md5 in seen or provider in ("", "unknown"):
            continue
        seen.add(md5)
        extra.append({
            "file": old.get("file") or "",
            "kind": old.get("kind") or "video",
            "rel": "",
            "size": old.get("size") or 0,
            "md5": old.get("md5"),
            "provider": provider,
            "title": old.get("title") or "",
            "author": old.get("author") or "",
            "page": old.get("page") or "",
            "license": old.get("license") or "",
            "query": old.get("query") or "",
            "tags": old.get("tags") or "",
            "width": old.get("width") or 0,
            "height": old.get("height") or 0,
            "duration": old.get("duration"),
            "id": old.get("id"),
        })
    return records + extra


def scan(paths: list[Path]) -> list[dict]:
    """认领外部文件：先按 MD5，再按文件名。返回带来源的结果（认不出的标 unknown）。"""
    items = _load_registry().get("items") or []
    by_md5 = {i.get("md5"): i for i in items if i.get("md5")}
    by_name: dict[str, dict] = {}
    for item in items:
        by_name.setdefault(str(item.get("file") or ""), item)

    results = []
    for target in paths:
        if target.is_file():
            files = [target]
        else:
            files = sorted(list(target.rglob("*.mp4")) + list(target.rglob("*.png")))
        for path in files:
            if path.stat().st_size < 1024:
                continue
            digest = md5_of(path)
            hit = by_md5.get(digest)
            how = "md5"
            if not hit:
                hit = by_name.get(path.name)
                how = "文件名"
            results.append({
                "path": str(path),
                "file": path.name,
                "md5": digest,
                "matched_by": how if hit else "",
                "source": hit or {},
            })
    return results


def summary(records: list[dict]) -> str:
    counts: dict[str, int] = {}
    for rec in records:
        counts[rec["provider"]] = counts.get(rec["provider"], 0) + 1
    parts = [f"{SOURCES.get(p, SOURCES['unknown'])['label']} {n}" for p, n in counts.items()]
    return f"共 {len(records)} 个素材：" + "，".join(parts)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    ap = argparse.ArgumentParser(description="生成素材署名清单，并按 MD5 登记来源")
    ap.add_argument("--out", default=str(OUT / "CREDITS.md"), help="输出路径")
    ap.add_argument("--print", action="store_true", help="只打印，不写文件")
    ap.add_argument("--update", action="store_true", help="只刷新 public/assets/credits.json")
    ap.add_argument("--scan", type=Path, help="认领一个目录/文件里的素材来源（不写文件）")
    args = ap.parse_args()

    if args.scan:
        rows = scan([args.scan])
        found = sum(1 for r in rows if r["source"])
        print(f"扫描 {len(rows)} 个文件，认出 {found} 个来源：\n")
        for row in rows:
            src = row["source"]
            if src:
                meta = SOURCES.get(src.get("provider"), {})
                print(f"  {row['file']}")
                print(f"    来源：{meta.get('label') or src.get('provider')} · {src.get('author') or '作者未知'}")
                print(f"    授权：{src.get('license') or '未知'}  原页：{src.get('page') or '—'}")
                print(f"    依据：{row['matched_by']} · md5 {row['md5'][:12]}")
            else:
                print(f"  {row['file']}  → 未登记（md5 {row['md5'][:12]}）")
        return

    records = with_registry(collect())
    update_registry(records)
    print(summary(records))
    print(f"登记簿：{REGISTRY}")
    if args.update:
        return

    text = render_markdown(records)
    if args.print:
        print()
        print(text)
        return
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"已写入 {out}")


if __name__ == "__main__":
    main()

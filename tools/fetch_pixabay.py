#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pixabay 视频素材批量下载器（仅用 Python 标准库，无需 pip 安装）。

准备：把 API key 写进 tools/pixabay_key.txt（一行，纯 key），
      或设置环境变量 PIXABAY_KEY。
      key 在 https://pixabay.com/api/docs/ 页面顶部，登录后可见。

用法：
    # 直接给关键词，每个下 3 条
    python tools/fetch_pixabay.py "clouds sky" "sunlight rays" -n 3

    # 从 episode JSON 里读 scenes[].background.query
    python tools/fetch_pixabay.py --episode episodes/demo_sermon.json -n 3

    # 只看会下什么，不真下
    python tools/fetch_pixabay.py "candle flame" --dry-run

    # 走代理（例：本地 Clash/v2rayN）
    python tools/fetch_pixabay.py "ocean waves" --proxy http://127.0.0.1:10809

输出：
    public/assets/pixabay/<slug>__<id>.mp4
    public/assets/pixabay/manifest.json   （含 pageURL / 作者 / 时长，方便追溯）
"""

from __future__ import annotations

import argparse
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import http_download

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "public" / "assets" / "pixabay"
MANIFEST = ASSETS / "manifest.json"
KEY_FILE = ROOT / "tools" / "pixabay_key.txt"
API = "https://pixabay.com/api/videos/"
IMAGE_API = "https://pixabay.com/api/"

RATE_LIMIT_SEC = 0.75  # 官方限制 100 次 / 60 秒，留足余量
UA = "sermon-video-fetcher/1.0"


# ---------------------------------------------------------------- key / http


def read_key() -> str:
    key = (__import__("os").environ.get("PIXABAY_KEY") or "").strip()
    if key:
        return key
    if KEY_FILE.exists():
        for line in KEY_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
    raise RuntimeError(
        "缺少 Pixabay API key。\n"
        f"  · 登录 https://pixabay.com/api/docs/ 复制 key\n"
        f"  · 写入 {KEY_FILE}（一行，纯 key）\n"
        "  · 或设置环境变量 PIXABAY_KEY"
    )


def load_key() -> str:
    try:
        return read_key()
    except RuntimeError as exc:
        sys.exit(str(exc))


def key_configured() -> bool:
    key = (__import__("os").environ.get("PIXABAY_KEY") or "").strip()
    if key:
        return True
    if not KEY_FILE.exists():
        return False
    return any(
        line.strip() and not line.strip().startswith("#")
        for line in KEY_FILE.read_text(encoding="utf-8").splitlines()
    )


def make_opener(proxy: str | None):
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


def get_json(opener, url: str, retries: int = 5) -> dict:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with opener.open(req, timeout=40) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 10 * (attempt + 1)
                print(f"  触发限速，等待 {wait}s …")
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                http.client.IncompleteRead, http.client.RemoteDisconnected) as e:
            # 代理不稳时常出现半截响应（IncompleteRead），这类是暂时性的，重试即可
            if attempt == retries - 1:
                raise RuntimeError(f"Pixabay 请求失败：{e}") from e
            print(f"  网络异常（{e}），重试 …")
            time.sleep(3)
    raise RuntimeError("请求失败")


def download(opener, url: str, dest: Path, retries: int = 8) -> int:
    # 走断点续传下载器：系统代理会在 ~2MB 处断流，半截 mp4 会毁掉转码
    return http_download.fetch(opener, url, dest, retries=retries)
    return 0


# ---------------------------------------------------------------- selection


def slugify(query: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_") or "clip"


def pick_variant(hit: dict) -> dict | None:
    """优先 1920 宽的 large，退而求其次 medium。"""
    videos = hit.get("videos") or {}
    for name in ("large", "medium"):
        v = videos.get(name)
        if v and v.get("url"):
            return v
    return None


def score(hit: dict, v: dict, target: float) -> float:
    s = 0.0
    if hit.get("editors_choice"):
        s += 50
    w, h = v.get("width", 0), v.get("height", 0)
    if w >= 1920:
        s += 30
    if w and h and abs(w / h - 16 / 9) < 0.05:
        s += 20
    s += min(hit.get("downloads", 0) / 5000.0, 20)
    dur = hit.get("duration", 0)
    s -= abs(dur - target)  # 越接近目标时长越好
    return s


def search(opener, key: str, query: str, min_dur: float, max_dur: float, target: float,
           *, pages: int = 1, start_page: int = 1):
    """翻 pages 页（每页 50 条，Pixabay 单页上限），筛完再排序返回候选。

    之前只取第 1 页，热门关键词也就 20~30 条能过时长筛选，看着像「没素材」。
    """
    per_page = 50
    start_page = max(1, int(start_page))
    pages = max(1, min(int(pages), 10))
    seen: set = set()
    hits: list[dict] = []
    total = 0
    for page in range(start_page, start_page + pages):
        params = {
            "key": key,
            "q": query,
            "lang": "en",
            "video_type": "film",
            "orientation": "horizontal",
            "min_width": 1920,
            "safesearch": "true",
            "order": "popular",
            "per_page": per_page,
            "page": page,
        }
        url = API + "?" + urllib.parse.urlencode(params)
        try:
            data = get_json(opener, url)
        except Exception:
            # 第 2、3 页请求失败时，已经拿到的结果照常返回，别让整个搜索报错
            if hits:
                break
            raise
        total = int(data.get("totalHits") or total)
        batch = data.get("hits", [])
        for hit in batch:
            hid = hit.get("id")
            if hid in seen:
                continue
            seen.add(hid)
            hits.append(hit)
        if len(batch) < per_page:
            break
        time.sleep(RATE_LIMIT_SEC)

    candidates = []
    for hit in hits:
        dur = hit.get("duration", 0)
        if not (min_dur <= dur <= max_dur):
            continue
        v = pick_variant(hit)
        if not v:
            continue
        candidates.append((score(hit, v, target), hit, v))

    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates, total or len(hits)


def search_images(opener, key: str, query: str, *, pages: int = 1,
                  start_page: int = 1) -> tuple[list[dict], int]:
    """图片搜索（Pixabay photo API）。返回 (rows, totalHits)。"""
    per_page = 50
    start_page = max(1, int(start_page))
    pages = max(1, min(int(pages), 10))
    seen: set = set()
    rows: list[dict] = []
    total = 0
    for page in range(start_page, start_page + pages):
        params = {
            "key": key, "q": query, "lang": "en",
            "image_type": "photo", "orientation": "horizontal",
            "min_width": 1280, "safesearch": "true",
            "order": "popular", "per_page": per_page, "page": page,
        }
        try:
            data = get_json(opener, IMAGE_API + "?" + urllib.parse.urlencode(params))
        except Exception:
            if rows:
                break
            raise
        total = int(data.get("totalHits") or total)
        batch = data.get("hits") or []
        for hit in batch:
            hid = hit.get("id")
            if hid in seen:
                continue
            seen.add(hid)
            rows.append({
                "id": hid,
                "provider": "pixabay",
                "kind": "image",
                "title": hit.get("tags") or "",
                "tags": hit.get("tags") or "",
                "user": hit.get("user") or "",
                "pageURL": hit.get("pageURL") or "",
                "thumb": hit.get("webformatURL") or hit.get("previewURL") or "",
                "url": (hit.get("fullHDURL") or hit.get("imageURL")
                        or hit.get("largeImageURL") or hit.get("webformatURL") or ""),
                "width": hit.get("imageWidth"),
                "height": hit.get("imageHeight"),
                "size_mb": round((hit.get("imageSize") or 0) / 1e6, 1),
                "duration": None,
                "license": "Pixabay Content License",
            })
        if len(batch) < per_page:
            break
        time.sleep(RATE_LIMIT_SEC)
    return rows, total or len(rows)


# ---------------------------------------------------------------- episode


def queries_from_episode(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: list[str] = []
    for scene in data.get("scenes", []):
        bg = scene.get("background") or {}
        provider = str(bg.get("provider") or "").strip().lower()
        if provider and provider != "pixabay":
            continue
        q = bg.get("query")
        if q and q not in out:
            out.append(q)
    return out


# ---------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description="Pixabay 视频素材批量下载")
    ap.add_argument("queries", nargs="*", help="英文关键词，可给多个")
    ap.add_argument("--episode", type=Path, help="从 episode JSON 的 background.query 读关键词")
    ap.add_argument("-n", "--count", type=int, default=3, help="每个关键词下载几条（默认 3）")
    ap.add_argument("--min-duration", type=float, default=5.0, help="最短时长秒（默认 5）")
    ap.add_argument("--max-duration", type=float, default=30.0, help="最长时长秒（默认 30）")
    ap.add_argument("--target-duration", type=float, default=10.0, help="理想时长，用于排序")
    ap.add_argument("--proxy", help="例：http://127.0.0.1:10809")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不下载")
    args = ap.parse_args()

    queries = list(args.queries)
    if args.episode:
        queries += [q for q in queries_from_episode(args.episode) if q not in queries]

    if not queries:
        if args.episode:
            print("没有未标注或 provider=pixabay 的 background.query，跳过 Pixabay。")
            return
        ap.error("没有关键词：给位置参数，或用 --episode 指定 JSON")

    key = load_key()
    opener = make_opener(args.proxy)
    ASSETS.mkdir(parents=True, exist_ok=True)

    manifest: list[dict] = []
    if MANIFEST.exists():
        try:
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = []
    known = {m["file"] for m in manifest}

    for qi, query in enumerate(queries):
        if qi > 0:
            time.sleep(RATE_LIMIT_SEC)
        print(f"\n[搜索] {query}")
        try:
            candidates, total = search(
                opener, key, query, args.min_duration, args.max_duration, args.target_duration
            )
        except Exception as e:  # noqa: BLE001 单个关键词失败不该中断整批
            print(f"  失败：{e}")
            continue

        print(f"  命中 {total} 条，符合条件 {len(candidates)} 条")
        if not candidates:
            print("  换一个更通用的英文词试试（见 tools/keywords_zh_en.json）")
            continue

        slug = slugify(query)
        taken = 0
        for _, hit, v in candidates:
            if taken >= args.count:
                break
            name = f"{slug}__{hit['id']}.mp4"
            dest = ASSETS / name
            if name in known or dest.exists():
                print(f"  跳过（已存在）{name}")
                taken += 1
                continue

            size_mb = (v.get("size") or 0) / 1e6
            print(
                f"  ↓ {name}  {v.get('width')}x{v.get('height')}  "
                f"{hit.get('duration')}s  {size_mb:.1f}MB"
            )
            if args.dry_run:
                taken += 1
                continue

            try:
                got = download(opener, v["url"], dest)
            except Exception as e:  # noqa: BLE001
                print(f"    下载失败：{e}")
                continue

            manifest.append(
                {
                    "file": name,
                    "query": query,
                    "id": hit["id"],
                    "pageURL": hit.get("pageURL"),
                    "user": hit.get("user"),
                    "tags": hit.get("tags"),
                    "duration": hit.get("duration"),
                    "width": v.get("width"),
                    "height": v.get("height"),
                    "bytes": got,
                }
            )
            known.add(name)
            taken += 1

        print(f"  完成 {taken} 条")

    if not args.dry_run:
        MANIFEST.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\n清单已更新：{MANIFEST}")
        print("把文件名填进 episode JSON 的 background.src，例如：")
        print('  {"kind":"video","src":"assets/pixabay/clouds_sky__123456.mp4"}')


if __name__ == "__main__":
    main()

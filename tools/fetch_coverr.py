#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Coverr 视频素材批量下载器（仅用 Python 标准库）。

准备：把 API key 写进 tools/coverr_key.txt（一行，纯 key），
      或设置环境变量 COVERR_KEY。
      Coverr API key 需要向 team@coverr.co 申请。
      文档：https://api.coverr.co/docs/

用法：
    # 直接给关键词，每个下 3 条
    python tools/fetch_coverr.py "clouds sky" "sunlight rays" -n 3

    # 从 episode JSON 里读 scenes[].background.query
    python tools/fetch_coverr.py --episode episodes/demo_sermon.json -n 3

    # 只看会下什么，不真下
    python tools/fetch_coverr.py "candle flame" --dry-run

    # 走代理
    python tools/fetch_coverr.py "ocean waves" --proxy http://127.0.0.1:10809

输出：
    public/assets/coverr/<slug>__<id>.mp4
    public/assets/coverr/manifest.json
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import http_download

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "public" / "assets" / "coverr"
MANIFEST = ASSETS / "manifest.json"
KEY_FILE = ROOT / "tools" / "coverr_key.txt"
API_BASE = os.environ.get("COVERR_API_BASE", "https://api.coverr.co").rstrip("/")
SEARCH_API = API_BASE + "/videos"

RATE_LIMIT_SEC = 1.0
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
ALLOWED_MEDIA_HOSTS = {"storage.coverr.co", "cdn.coverr.co"}


# ---------------------------------------------------------------- key / http


def _key_from_file() -> str:
    if not KEY_FILE.exists():
        return ""
    for line in KEY_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line
    return ""


def read_key() -> str:
    key = (os.environ.get("COVERR_KEY") or "").strip() or _key_from_file()
    if key:
        return key
    raise RuntimeError(
        "缺少 Coverr API key。\n"
        "  · 联系 team@coverr.co 申请 key\n"
        "  · 文档 https://api.coverr.co/docs/\n"
        f"  · 写入 {KEY_FILE}（一行，纯 key）\n"
        "  · 或设置环境变量 COVERR_KEY"
    )


def load_key() -> str:
    try:
        return read_key()
    except RuntimeError as exc:
        sys.exit(str(exc))


def key_configured() -> bool:
    return bool((os.environ.get("COVERR_KEY") or "").strip() or _key_from_file())


def make_opener(proxy: str | None):
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


def get_json(opener, url: str, *, key: str, retries: int = 5) -> dict:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": UA, "x-api-key": key},
            )
            with opener.open(req, timeout=40) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                wait = 10 * (attempt + 1)
                print(f"  触发限速，等待 {wait}s …")
                time.sleep(wait)
                continue
            if exc.code in (401, 403):
                raise RuntimeError(
                    "Coverr API key 无效、过期或没有访问权限。"
                ) from exc
            raise RuntimeError(f"Coverr API 请求失败：HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                http.client.IncompleteRead, http.client.RemoteDisconnected) as exc:
            if attempt == retries - 1:
                raise RuntimeError(f"Coverr 请求失败：{exc}") from exc
            print(f"  网络异常（{exc}），重试 …")
            time.sleep(3)
    raise RuntimeError("Coverr API 请求失败")


def _check_media_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_MEDIA_HOSTS:
        raise RuntimeError("拒绝非 Coverr 媒体地址")
    return url


def download(opener, url: str, dest: Path, retries: int = 8) -> int:
    url = _check_media_url(url)
    return http_download.fetch(opener, url, dest, retries=retries)


# ---------------------------------------------------------------- selection


def slugify(query: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_") or "clip"


def safe_id(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z_-]+", "", str(value)) or "video"


def score(hit: dict, target: float) -> float:
    value = 0.0
    if hit.get("aspect_ratio") == "16:9":
        value += 25
    width = int(hit.get("max_width") or 0)
    if width >= 3840:
        value += 24
    elif width >= 1920:
        value += 20
    elif width >= 1280:
        value += 10
    value += min(float(hit.get("downloads") or 0) / 1000.0, 20)
    duration = float(hit.get("duration") or 0)
    value -= abs(duration - target)
    return value


def search(
    opener,
    key: str,
    query: str,
    min_dur: float,
    max_dur: float,
    target: float,
    *,
    page_size: int = 20,
    pages: int = 1,
    start_page: int = 1,
) -> tuple[list[tuple[float, dict]], int]:
    size = max(1, min(50, int(page_size)))
    start = max(1, int(start_page))
    pages = max(1, min(int(pages), 10))
    seen: set = set()
    hits: list[dict] = []
    total = 0
    for page in range(start - 1, start - 1 + pages):
        params = {
            "query": query,
            "page": page,
            "page_size": size,
            "filter": "is_vertical:false,is_premium:false",
            "sort": "popular",
            "urls": "true",
        }
        url = SEARCH_API + "?" + urllib.parse.urlencode(params)
        try:
            data = get_json(opener, url, key=key)
        except Exception:
            # 第 2 页失败时保留第 1 页结果，别让整个搜索报错
            if hits:
                break
            raise
        total = int(data.get("total") or total)
        batch = data.get("hits") or []
        for hit in batch:
            hid = hit.get("id") or hit.get("slug")
            if hid in seen:
                continue
            seen.add(hid)
            hits.append(hit)
        if len(batch) < size:
            break

    candidates: list[tuple[float, dict]] = []
    for hit in hits:
        if hit.get("is_vertical"):
            continue
        width = int(hit.get("max_width") or 0)
        if width and width < 1920:
            continue
        duration = float(hit.get("duration") or 0)
        if not (min_dur <= duration <= max_dur):
            continue
        urls = hit.get("urls") or {}
        if not (urls.get("mp4_download") or urls.get("mp4")):
            continue
        candidates.append((score(hit, target), hit))

    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates, total or len(hits)


def queries_from_episode(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: list[str] = []
    for scene in data.get("scenes", []):
        bg = scene.get("background") or {}
        provider = str(bg.get("provider") or "").strip().lower()
        if provider != "coverr":
            continue
        query = str(bg.get("query") or "").strip()
        if query and query not in out:
            out.append(query)
    return out


def item_from_hit(hit: dict) -> dict:
    urls = hit.get("urls") or {}
    return {
        "id": hit.get("id"),
        "provider": "coverr",
        "title": hit.get("title") or "",
        "thumb": hit.get("poster") or hit.get("thumbnail") or "",
        "pageURL": "",
        "tags": ", ".join(hit.get("tags") or []),
        "user": "Coverr",
        "duration": hit.get("duration"),
        "width": hit.get("max_width"),
        "height": hit.get("max_height"),
        "size_mb": None,
        "url": urls.get("mp4_download") or urls.get("mp4"),
        "preview_url": urls.get("mp4_preview") or "",
    }


# ---------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description="Coverr 视频素材批量下载")
    ap.add_argument("queries", nargs="*", help="英文关键词，可给多个")
    ap.add_argument("--episode", type=Path, help="从 episode JSON 的 background.query 读关键词")
    ap.add_argument("-n", "--count", type=int, default=3, help="每个关键词下载几条（默认 3）")
    ap.add_argument("--min-duration", type=float, default=5.0, help="最短时长秒（默认 5）")
    ap.add_argument("--max-duration", type=float, default=30.0, help="最长时长秒（默认 30）")
    ap.add_argument("--target-duration", type=float, default=10.0, help="理想时长，用于排序")
    ap.add_argument("--page-size", type=int, default=20, help="Coverr 每页结果数（默认 20）")
    ap.add_argument("--proxy", help="例：http://127.0.0.1:10809")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不下载")
    args = ap.parse_args()

    queries = list(args.queries)
    if args.episode:
        queries += [q for q in queries_from_episode(args.episode) if q not in queries]
    if not queries:
        if args.episode:
            print("没有 provider=coverr 的 background.query，跳过 Coverr。")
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
    known = {item.get("file") for item in manifest}

    for qi, query in enumerate(queries):
        if qi > 0:
            time.sleep(RATE_LIMIT_SEC)
        print(f"\n[搜索] {query}")
        try:
            candidates, total = search(
                opener,
                key,
                query,
                args.min_duration,
                args.max_duration,
                args.target_duration,
                page_size=args.page_size,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"  失败：{exc}")
            continue

        print(f"  命中 {total} 条，符合条件 {len(candidates)} 条")
        if not candidates:
            print("  换一个更通用的英文词试试")
            continue

        slug = slugify(query)
        taken = 0
        for _, hit in candidates:
            if taken >= args.count:
                break
            item = item_from_hit(hit)
            name = f"{slug}__{safe_id(str(item['id']))}.mp4"
            dest = ASSETS / name
            if name in known or dest.exists():
                print(f"  跳过（已存在）{name}")
                taken += 1
                continue

            print(
                f"  ↓ {name}  {item.get('width')}x{item.get('height')}  "
                f"{item.get('duration')}s"
            )
            if args.dry_run:
                taken += 1
                continue

            try:
                got = download(opener, item["url"], dest)
            except Exception as exc:  # noqa: BLE001
                print(f"    下载失败：{exc}")
                continue

            manifest.append(
                {
                    "file": name,
                    "provider": "coverr",
                    "query": query,
                    "id": item["id"],
                    "title": item["title"],
                    "tags": item["tags"],
                    "duration": item["duration"],
                    "width": item.get("width"),
                    "height": item.get("height"),
                    "bytes": got,
                }
            )
            known.add(name)
            taken += 1

        print(f"  完成 {taken} 条")

    if not args.dry_run:
        MANIFEST.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\n清单已更新：{MANIFEST}")
        print("episode JSON 里可以这样引用：")
        print('  {"kind":"video","provider":"coverr","src":"assets/coverr/clouds_sky__abc123.mp4"}')


if __name__ == "__main__":
    main()

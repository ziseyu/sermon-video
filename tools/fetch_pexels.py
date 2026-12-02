#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pexels 素材批量下载器（无需 API key）。

背景：Pexels 已暂停发放新 API key；搜索页在 Cloudflare 挑战之后，普通 HTTP
客户端一律 403。但媒体 CDN（videos.pexels.com / images.pexels.com）不受保护，
可以直连下载。所以流程是：真实浏览器渲染搜索页 → 读 __NEXT_DATA__ → 从 CDN 直下。

浏览器优先用本机已装好的 CloakBrowser（免费档 1 个并发会话，串行跑）；
没有时退回 Playwright 驱动本机 Chrome（必须带窗口，无头会被拦）。

用法：
    # 每个关键词下 3 条
    python tools/fetch_pexels.py "clouds sky" "sunlight rays" -n 3

    # 从 episode JSON 里读 provider=pexels 的 background.query
    python tools/fetch_pexels.py --episode episodes/demo_sermon.json -n 3

    # 只看会下什么，不真下
    python tools/fetch_pexels.py "candle flame" --dry-run

    # 走代理
    python tools/fetch_pexels.py "ocean waves" --proxy http://127.0.0.1:10809

输出：
    public/assets/pexels/<slug>__<id>.mp4
    public/assets/pexels/manifest.json

素材授权：Pexels License，可免费商用、不强制署名；但抓取网页本身与其 ToS 有冲突，
仅建议自用、低频，不要做成对外服务。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import http_download

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "public" / "assets" / "pexels"
MANIFEST = ASSETS / "manifest.json"
LICENSE_FILE = ROOT / "tools" / "cloakbrowser_key.txt"
BASE = "https://www.pexels.com"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)
NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
CANONICAL_RE = re.compile(
    r'<link[^>]*(?:rel="canonical"[^>]*href="([^"]+)"|href="([^"]+)"[^>]*rel="canonical")',
    re.I,
)
ALLOWED_MEDIA_HOSTS = {"videos.pexels.com", "images.pexels.com"}
RATE_LIMIT_SEC = 4.0
MAX_PAGES = 10          # 每个关键词最多翻这么多页，别把 300 页全爬了
MIN_WIDTH = 1280        # 横屏短视频至少这个宽度，太小做背景糊

# 免费档只允许 1 个并发浏览器会话，整个进程串行
_BROWSER_LOCK = threading.Lock()


# ---------------------------------------------------------------- 基础工具


def slugify(query: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_") or "clip"


def safe_id(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z_-]+", "", str(value)) or "media"


def page_url(query: str, page: int, kind: str = "video") -> str:
    path = "search/videos" if kind == "video" else "search"
    return f"{BASE}/{path}/{urllib.parse.quote(query)}/?page={page}&orientation=landscape"


def canonical_base(html: str, fallback: str) -> str:
    """取页面的 canonical 搜索地址，并保留横屏筛选。

    Pexels 会把关键词归一化（clouds sky → sky clouds）。直接请求原词的第 2 页，
    会被 301 到规范地址、page 参数丢掉，永远只拿到第 1 页；所以先用第 1 页
    返回的 canonical 作为后续翻页的基地址。
    """
    match = CANONICAL_RE.search(html)
    url = (match.group(1) or match.group(2)) if match else fallback
    parts = urllib.parse.urlsplit(url)
    query = dict(urllib.parse.parse_qsl(parts.query))
    query["orientation"] = "landscape"
    query.pop("page", None)
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query), "")
    )


def page_of(base: str, page: int) -> str:
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}page={page}"


def make_opener(proxy: str | None = None):
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


def engine_available() -> bool:
    """能不能起浏览器（CloakBrowser 优先，其次 Playwright）。"""
    try:
        import cloakbrowser  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        pass
    try:
        import playwright  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def cloak_license() -> str | None:
    """CloakBrowser 许可证：优先环境变量，其次 tools/cloakbrowser_key.txt。

    文件已 gitignore。有许可证后会话上限/关闭策略按账号走，没有也能跑但容易撞限。
    """
    import os

    key = (os.environ.get("CLOAKBROWSER_LICENSE_KEY") or "").strip()
    if key:
        return key
    if LICENSE_FILE.exists():
        for line in LICENSE_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
    return None


def key_configured() -> bool:
    """Pexels 不需要 key，但需要浏览器；这里给工作台一个统一的状态入口。"""
    return engine_available()


# ---------------------------------------------------------------- 浏览器


class _Browser:
    """统一 cloak / chrome 两种引擎的打开与关闭。"""

    def __init__(self, engine: str, headless: bool, proxy: str | None):
        self.engine = engine
        self._pw = None
        self.browser = None
        if engine == "cloak":
            try:
                from cloakbrowser import launch
            except ImportError as exc:  # noqa: BLE001
                raise RuntimeError("缺少 cloakbrowser：pip install cloakbrowser") from exc
            kwargs = {"headless": headless, "proxy": proxy}
            lic = cloak_license()
            if lic:
                kwargs["license_key"] = lic
            self.browser = launch(**kwargs)
        elif engine == "chrome":
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as exc:  # noqa: BLE001
                raise RuntimeError("缺少 playwright：pip install playwright") from exc
            self._pw = sync_playwright().start()
            launch_kwargs = {"headless": headless}
            try:
                self.browser = self._pw.chromium.launch(channel="chrome", **launch_kwargs)
            except Exception:  # noqa: BLE001
                self.browser = self._pw.chromium.launch(channel="msedge", **launch_kwargs)
        else:
            raise RuntimeError(f"未知浏览器引擎：{engine}")

    def close(self) -> None:
        try:
            if self.browser is not None:
                self.browser.close()
        finally:
            if self._pw is not None:
                self._pw.stop()


def _open_browser(engine: str, headless: bool, proxy: str | None) -> _Browser:
    if engine == "auto":
        engine = "cloak" if _has_module("cloakbrowser") else "chrome"
    return _Browser(engine, headless, proxy)


def _has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:  # noqa: BLE001
        return False


def parse_initial_data(html: str) -> dict:
    match = NEXT_DATA_RE.search(html)
    if not match:
        if not html.strip():
            raise RuntimeError(
                "Pexels 打不开：浏览器没能加载页面。多半是代理节点连不上 pexels.com，"
                "换个节点 / 确认代理在运行后再试。"
            )
        head = html[:200].replace("\n", " ")
        raise RuntimeError(f"页面里没有 __NEXT_DATA__（可能被 Cloudflare 拦了）：{head!r}")
    return json.loads(match.group(1))["props"]["pageProps"]["initialData"]


def html_via_browser(browser: _Browser, url: str, wait_s: int = 25) -> str:
    """打开页面，等 __NEXT_DATA__。超时就重开一页再试。"""
    page = browser.browser.new_page()
    try:
        html = ""
        for attempt in range(2):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=35_000)
            except Exception:  # noqa: BLE001
                # 代理抖动时导航会超时，等一下再试
                page.close()
                page = browser.browser.new_page()
                time.sleep(4)
                continue
            try:
                page.wait_for_selector(
                    "script#__NEXT_DATA__", state="attached", timeout=wait_s * 1000
                )
            except Exception:  # noqa: BLE001
                pass
            html = page.content()
            if "__NEXT_DATA__" in html:
                return html
            time.sleep(3)
        return html
    finally:
        page.close()


# ---------------------------------------------------------------- 解析


def _pick_video(files: list[dict], max_width: int) -> dict | None:
    """不超过 max_width 的最宽一档；全都更宽就取最窄的。"""
    if not files:
        return None
    ordered = sorted(files, key=lambda f: (f["width"], f["height"]))
    if not max_width:
        return ordered[-1]
    fits = [f for f in ordered if f["width"] <= max_width]
    return fits[-1] if fits else ordered[0]


def _video_files(attributes: dict) -> list[dict]:
    video = attributes.get("video") or {}
    out = []
    for f in video.get("video_files") or []:
        link = f.get("link") or f.get("download_link")
        if not link:
            continue
        if not (f.get("file_type") or "video/mp4").startswith("video/"):
            continue
        out.append({
            "url": link,
            "width": int(f.get("width") or 0),
            "height": int(f.get("height") or 0),
            "fps": f.get("fps"),
            "type": f.get("file_type"),
        })
    return out


def _tags_of(attributes: dict) -> str:
    """tags 可能是字符串列表，也可能是 {"title": ...} 字典列表。"""
    out = []
    for tag in attributes.get("tags") or []:
        if isinstance(tag, dict):
            out.append(str(tag.get("title") or tag.get("name") or ""))
        else:
            out.append(str(tag))
    return ", ".join(t for t in out if t)


def _thumb_of(attributes: dict) -> str:
    thumb = (attributes.get("video") or {}).get("thumbnail") or {}
    if isinstance(thumb, dict):
        return thumb.get("medium") or thumb.get("large") or thumb.get("small") or ""
    return str(thumb or "")


def row_from_item(item: dict, max_width: int) -> dict | None:
    """把 __NEXT_DATA__ 的一条转成工作台/CLI 通用结构。"""
    a = item.get("attributes") or {}
    if item.get("type") != "video":
        return None
    files = _video_files(a)
    chosen = _pick_video(files, max_width)
    if not chosen:
        return None
    if chosen["width"] < MIN_WIDTH:
        return None
    # 只要横屏（竖屏素材做不了 16:9 背景）
    if chosen["width"] and chosen["height"] and chosen["width"] <= chosen["height"]:
        return None
    user = a.get("user") or {}
    author = user.get("name") or " ".join(
        part for part in (user.get("first_name"), user.get("last_name")) if part
    ).strip()
    return {
        "id": a.get("id"),
        "provider": "pexels",
        "title": a.get("title") or a.get("alt") or "",
        "slug": a.get("slug") or "",
        "thumb": _thumb_of(a),
        "pageURL": f"{BASE}/video/{a.get('slug')}-{a.get('id')}/",
        "tags": _tags_of(a),
        "user": author,
        "duration": a.get("duration"),
        "width": chosen["width"],
        "height": chosen["height"],
        "fps": chosen.get("fps") or a.get("fps"),
        "size_mb": None,
        "url": chosen["url"],
        "license": a.get("license") or "Pexels License",
    }


def row_from_photo(item: dict) -> dict | None:
    """把 __NEXT_DATA__ 的图片条目转成通用结构。"""
    if item.get("type") != "photo":
        return None
    a = item.get("attributes") or {}
    image = a.get("image") or {}
    url = image.get("large") or image.get("medium") or ""
    if not url:
        return None
    width = int(a.get("width") or 0)
    height = int(a.get("height") or 0)
    if width and height and width <= height:
        return None
    user = a.get("user") or {}
    author = user.get("name") or " ".join(
        part for part in (user.get("first_name"), user.get("last_name")) if part
    ).strip()
    return {
        "id": a.get("id"),
        "provider": "pexels",
        "kind": "image",
        "title": a.get("title") or a.get("alt") or "",
        "slug": a.get("slug") or "",
        "thumb": image.get("medium") or image.get("small") or url,
        "pageURL": f"{BASE}/photo/{a.get('id')}/",
        "tags": _tags_of(a),
        "user": author,
        "duration": None,
        "width": width,
        "height": height,
        "size_mb": None,
        "url": url,
        "license": a.get("license") or "Pexels License",
    }


def items_from_data(data: dict, max_width: int, kind: str = "video") -> list[dict]:
    out = []
    for item in data.get("data") or []:
        row = row_from_photo(item) if kind == "image" else row_from_item(item, max_width)
        if row:
            out.append(row)
    return out


def score(row: dict, target: float) -> float:
    value = 0.0
    width = int(row.get("width") or 0)
    if width >= 3840:
        value += 24
    elif width >= 1920:
        value += 20
    elif width >= 1280:
        value += 10
    duration = float(row.get("duration") or 0)
    value -= abs(duration - target)
    return value


def search(
    query: str,
    max_width: int = 1920,
    pages: int = 1,
    *,
    start_page: int = 1,
    kind: str = "video",
    engine: str = "auto",
    headless: bool = True,
    proxy: str | None = None,
    min_dur: float = 0.0,
    max_dur: float = 1e9,
    target: float = 10.0,
    meta: bool = False,
):
    """搜索但不下载，给工作台用。返回按匹配度排序的素材列表（meta=True 时带分页信息）。"""
    rows: list[dict] = []
    info: dict = {}
    with _BROWSER_LOCK:                 # 免费档只有 1 个会话，别并发开
        browser = _open_browser(engine, headless, proxy)
        try:
            rows, info = _search_with(browser, query, max_width, pages, start_page, kind)
        finally:
            browser.close()

    # 翻页时同一条可能重复出现，按 id 去重
    seen: set[str] = set()
    deduped: list[dict] = []
    for r in rows:
        key = str(r.get("id"))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(r)

    if kind != "image":
        deduped = [
            r for r in deduped
            if min_dur <= float(r.get("duration") or 0) <= max_dur
        ]
    deduped.sort(key=lambda r: score(r, target), reverse=True)
    return (deduped, info) if meta else deduped


def _search_with(browser: _Browser, query: str, max_width: int, pages: int,
                 start_page: int = 1, kind: str = "video") -> tuple[list[dict], dict]:
    rows: list[dict] = []
    info: dict = {}
    start = max(1, int(start_page))
    base = page_url(query, 1, kind)
    # 第 1 页总是要打开：要拿 canonical 地址，否则后面翻页会被 301 丢参数
    seq = [1] if start == 1 else [1] + list(range(start, start + max(1, pages)))
    for page in seq:
        data = None
        last: Exception | None = None
        url = base if page == 1 else page_of(base, page)
        for _attempt in range(2):
            try:
                html = html_via_browser(browser, url)
                data = parse_initial_data(html)
                if page == 1:
                    base = canonical_base(html, base)
                break
            except Exception as exc:  # noqa: BLE001
                last = exc
                time.sleep(5)
        if data is None:
            # 代理抖动时个别页会超时：第 2 页起跳过，别让整次搜索白跑
            if rows:
                continue
            raise last
        if page == 1:
            pag = data.get("pagination") or {}
            info = {
                "total_pages": int(pag.get("total_pages") or 1),
                "total_results": int(pag.get("total_results") or 0),
            }
            if start > 1:
                time.sleep(RATE_LIMIT_SEC)
                continue        # 第 1 页只用来取 canonical，不要把它的结果混进「加载更多」
        rows.extend(items_from_data(data, max_width, kind))
        total_pages = int((data.get("pagination") or {}).get("total_pages") or 1)
        if page >= total_pages:
            break
        time.sleep(RATE_LIMIT_SEC)
    return rows, info


def queries_from_episode(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    out: list[str] = []
    for scene in data.get("scenes", []):
        bg = scene.get("background") or {}
        provider = str(bg.get("provider") or "").strip().lower()
        if provider != "pexels":
            continue
        query = str(bg.get("query") or "").strip()
        if query and query not in out:
            out.append(query)
    return out


# ---------------------------------------------------------------- 下载


def _check_media_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_MEDIA_HOSTS:
        raise RuntimeError("拒绝非 Pexels 媒体地址")
    return url


def download(opener, url: str, dest: Path, retries: int = 8) -> int:
    """CDN 直下（不受 Cloudflare 保护）。opener 可为 None。"""
    url = _check_media_url(url)
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 1024:
        return dest.stat().st_size
    opener = opener or urllib.request.build_opener()
    return http_download.fetch(opener, url, dest, retries=retries)


# ---------------------------------------------------------------- 主流程


def _load_manifest() -> list[dict]:
    if not MANIFEST.exists():
        return []
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def main() -> None:
    ap = argparse.ArgumentParser(description="Pexels 视频素材批量下载（无需 API key）")
    ap.add_argument("queries", nargs="*", help="英文关键词，可给多个")
    ap.add_argument("--episode", type=Path, help="从 episode JSON 里读 provider=pexels 的 query")
    ap.add_argument("-n", "--count", type=int, default=3, help="每个关键词下载几条（默认 3）")
    ap.add_argument("--min-duration", type=float, default=5.0, help="最短时长秒（默认 5）")
    ap.add_argument("--max-duration", type=float, default=30.0, help="最长时长秒（默认 30）")
    ap.add_argument("--target-duration", type=float, default=10.0, help="理想时长，用于排序")
    ap.add_argument("--max-width", type=int, default=1920, help="视频宽度上限（默认 1920）")
    ap.add_argument("--pages", type=int, default=1, help=f"每个关键词翻几页（最多 {MAX_PAGES}）")
    ap.add_argument(
        "--engine", choices=["auto", "cloak", "chrome"], default="auto",
        help="浏览器引擎：auto 优先 CloakBrowser，其次本机 Chrome",
    )
    ap.add_argument("--headed", action="store_true", help="显示浏览器窗口（chrome 引擎通常必须）")
    ap.add_argument("--proxy", help="例：http://127.0.0.1:10809")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不下载")
    args = ap.parse_args()

    queries = list(args.queries)
    if args.episode:
        queries += [q for q in queries_from_episode(args.episode) if q not in queries]
    if not queries:
        if args.episode:
            print("没有 provider=pexels 的 background.query，跳过 Pexels。")
            return
        ap.error("没有关键词：给位置参数，或用 --episode 指定 JSON")

    if not engine_available():
        sys.exit("缺少浏览器依赖：pip install cloakbrowser（推荐）或 pip install playwright")

    ASSETS.mkdir(parents=True, exist_ok=True)
    manifest = _load_manifest()
    known = {m.get("file") for m in manifest}
    seen_ids = {str(m.get("id")) for m in manifest}
    pages = max(1, min(args.pages, MAX_PAGES))
    headless = not args.headed

    browser = _open_browser(args.engine, headless, args.proxy)   # 搜索始终要浏览器，--dry-run 也要

    try:
        for qi, query in enumerate(queries):
            if qi > 0:
                time.sleep(RATE_LIMIT_SEC)
            print(f"\n[搜索] {query}")
            slug = slugify(query)
            taken = 0
            try:
                for page in range(1, pages + 1):
                    if taken >= args.count:
                        break
                    url = page_url(query, page, "video")
                    html = html_via_browser(browser, url)
                    data = parse_initial_data(html)
                    rows = items_from_data(data, args.max_width)
                    rows = [
                        r for r in rows
                        if args.min_duration <= float(r.get("duration") or 0) <= args.max_duration
                    ]
                    rows.sort(key=lambda r: score(r, args.target_duration), reverse=True)
                    print(f"  第 {page} 页：符合条件 {len(rows)} 条")

                    for row in rows:
                        if taken >= args.count:
                            break
                        media_id = safe_id(str(row["id"]))
                        name = f"{slug}__{media_id}.mp4"
                        dest = ASSETS / name
                        label = f"{row.get('title') or ''} [{row['width']}x{row['height']} {row.get('duration')}s]"

                        if name in known or dest.exists():
                            print(f"  跳过（已存在）{name}")
                            continue

                        if args.dry_run:
                            print(f"  would get {name}  {label}\n    {row['url']}")
                            taken += 1
                            continue

                        print(f" 下载 {name}  {label}")
                        try:
                            got = download(make_opener(args.proxy), row["url"], dest)
                        except Exception as exc:  # noqa: BLE001
                            print(f"  失败 {media_id}: {exc}")
                            continue

                        taken += 1
                        if str(row["id"]) not in seen_ids:
                            seen_ids.add(str(row["id"]))
                            entry = {
                                "id": row["id"],
                                "slug": row.get("slug") or "",
                                "title": row.get("title") or "",
                                "kind": "video",
                                "width": row["width"],
                                "height": row["height"],
                                "duration": row.get("duration"),
                                "fps": row.get("fps"),
                                "photographer": row.get("user") or "",
                                "page": row.get("pageURL") or "",
                                "file": name,
                                "license": row.get("license") or "Pexels License",
                                "provider": "pexels",
                                "query": query,
                                "bytes": got,
                            }
                            manifest.append(entry)
                            known.add(name)
                            MANIFEST.write_text(
                                json.dumps(manifest, ensure_ascii=False, indent=1),
                                encoding="utf-8",
                            )

                    total_pages = int((data.get("pagination") or {}).get("total_pages") or 1)
                    if page >= min(total_pages, MAX_PAGES):
                        break
                    time.sleep(RATE_LIMIT_SEC)

            except Exception as exc:  # noqa: BLE001
                print(f"  失败：{exc}")
                continue
    finally:
        if browser is not None:
            browser.close()

    MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"\n完成，manifest 共 {len(manifest)} 条 -> {ASSETS}")
    print("下一步：python tools/normalize_clips.py --provider pexels")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sermon-studio 素材工作台 —— 本地服务。

只用 Python 标准库。职责：
  · 搜素材（Pixabay / Coverr API，不下载先看）
  · 批量下载选中素材
  · 浏览本地素材库（视频 + AI 生成图）
  · 提交 AI 出图任务到 Kaggle
  · 合成（调用 studio.py）

启动：双击 启动.bat，或 python app/server.py
"""

from __future__ import annotations

import atexit
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
EPISODES = ROOT / "episodes"
OUT = ROOT / "out"
PUBLIC = ROOT / "public"
PIXABAY = PUBLIC / "assets" / "pixabay"
PIXABAY_1080 = PIXABAY / "1080"
COVERR = PUBLIC / "assets" / "coverr"
COVERR_1080 = COVERR / "1080"
PEXELS = PUBLIC / "assets" / "pexels"
PEXELS_1080 = PEXELS / "1080"
AI_DIR = PUBLIC / "assets" / "ai"
YIKE_DIR = PUBLIC / "assets" / "yike"
YIKE_1080 = YIKE_DIR / "1080"
YIKE_IMAGES = YIKE_DIR / "images"
THUMBS = OUT / "thumbs"
KERNEL_DIR = ROOT / "kaggle" / "imagegen"

sys.path.insert(0, str(ROOT / "tools"))
try:
    import fetch_pixabay as pb  # noqa: E402
except Exception:  # noqa: BLE001
    pb = None
try:
    import fetch_coverr as cr  # noqa: E402
except Exception:  # noqa: BLE001
    cr = None
try:
    import fetch_pexels as px  # noqa: E402
except Exception:  # noqa: BLE001
    px = None
try:
    import credits as credits_mod  # noqa: E402
except Exception:  # noqa: BLE001
    credits_mod = None
try:
    import http_download  # noqa: E402
except Exception:  # noqa: BLE001
    http_download = None
try:
    import archive as archive_mod  # noqa: E402
except Exception:  # noqa: BLE001
    archive_mod = None

ACTIONS_LOG = OUT / "actions.log"
AUDIT_LOCK = threading.Lock()


def _audit(action: str, detail: str = "") -> None:
    """把做了什么追加到 out/actions.log，界面和排查都能看。"""
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {action} | {detail}".rstrip(" |")
    try:
        with AUDIT_LOCK:
            OUT.mkdir(parents=True, exist_ok=True)
            with ACTIONS_LOG.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
    except OSError:
        pass


def _rebuild_archive() -> None:
    if archive_mod is None:
        return
    try:
        archive_mod.write(archive_mod.build())
    except Exception:  # noqa: BLE001
        pass


ARCHIVE_FILE = PUBLIC / "assets" / "archive.json"


def _archived_ids() -> set:
    """档案里每条素材的 (来源, 素材 id)。

    文件删了、或者已经传进一刻相册，本地就不在了；但档案还留着 id，
    所以下次搜到同一条素材时能认出来，不再重复下载。
    """
    try:
        data = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    items = data.get("items") if isinstance(data, dict) else []
    seen = set()
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        media_id = str(item.get("id") or "")
        provider = str(item.get("provider") or "")
        if not media_id:                      # 老档案：从 文件名__id.jpg 里捡回来
            stem = str(item.get("file") or "").rsplit(".", 1)[0]
            match = re.search(r"__([0-9A-Za-z_-]+)$", stem)
            media_id = match.group(1) if match else ""
        if media_id and provider:
            clouds = item.get("clouds")
            entries = [c for c in clouds.values() if isinstance(c, dict)] \
                if isinstance(clouds, dict) else []
            # 本地没有、所有云盘也确认删了：允许重新下载
            if item.get("present") is False and entries \
                    and all(c.get("present") is False for c in entries):
                continue
            seen.add((provider, media_id))
            clean = re.sub(r"[^0-9A-Za-z_-]+", "", media_id)
            if clean and clean != media_id:
                seen.add((provider, clean))
    return seen


# ---------------------------------------------------------------- 一刻相册联动

YIKE_BASE = os.environ.get("YIKE_BASE", "http://127.0.0.1:8777").rstrip("/")
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _yike_json(path: str, payload: dict | None = None, timeout: int = 60) -> dict:
    """调本机一刻相册服务；直连 127.0.0.1，绕过系统代理。"""
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(YIKE_BASE + path, data=data, headers=headers)
    try:
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"一刻相册没响应（{YIKE_BASE}）：{exc}") from exc


def _cloud_files(force: bool = False) -> list[dict]:
    """把云盘文件全量拉一遍（分页）。"""
    files: list[dict] = []
    offset = 0
    for _ in range(100):
        data = _yike_json(
            f"/api/files?force={'1' if force else '0'}&offset={offset}&limit=500",
            timeout=180,
        )
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "读取一刻相册失败")
        batch = data.get("files") or []
        files.extend(batch)
        if not data.get("has_more") or not batch:
            break
        offset += len(batch)
    return files


def _album_files(album: str, tid: str, force: bool = False) -> list[dict]:
    files: list[dict] = []
    offset = 0
    for _ in range(100):
        data = _yike_json(
            f"/api/files?force={'1' if force else '0'}"
            f"&album={quote(str(album))}&tid={quote(str(tid))}"
            f"&offset={offset}&limit=500",
            timeout=180,
        )
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "读取相册失败")
        batch = data.get("files") or []
        files.extend(batch)
        if not data.get("has_more") or not batch:
            break
        offset += len(batch)
    return files


def _all_cloud_files(force: bool = False) -> list[dict]:
    """根目录 + 所有相册，按 fsid 去重。相册里也可能有要同步的文件。"""
    files = _cloud_files(force=force)
    seen = {str(f.get("fsid") or "") for f in files}
    albums = _yike_json("/api/albums", timeout=120).get("albums") or []
    for album in albums:
        album_id = str(album.get("id") or "")
        if not album_id:
            continue
        for item in _album_files(album_id, str(album.get("tid") or ""), force=force):
            fsid = str(item.get("fsid") or "")
            if fsid and fsid not in seen:
                seen.add(fsid)
                files.append(item)
    return files


def _sync_cloud(files: list[dict] | None = None, force: bool = False) -> dict:
    if archive_mod is None:
        raise RuntimeError("tools/archive.py 不可用")
    if files is None:
        files = _all_cloud_files(force=force)
    result = archive_mod.sync_cloud(files)
    _audit("云盘同步", f"云端 {result['cloud_files']} 个 · 命中 {result['matched']} · 云删 {result['deleted']}")
    return result


def _safe_dest(rel: str) -> Path:
    target = (PUBLIC / rel).resolve()
    if PUBLIC.resolve() not in target.parents:
        raise ValueError("素材路径不合法")
    return target


def _file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unique_path(dest: Path) -> Path:
    if not dest.exists():
        return dest
    for n in range(1, 1000):
        candidate = dest.with_name(f"{dest.stem}__yike{n}{dest.suffix}")
        if not candidate.exists():
            return candidate
    raise RuntimeError("同名文件太多，起不出新名字")


def _pull_destination(cloud: dict, hit: dict | None) -> tuple[Path, str]:
    """优先放回档案里的原路径；认不出来就进 assets/yike/。"""
    if hit and str(hit.get("rel") or "").startswith("assets/"):
        rel = str(hit["rel"])
        parent = (PUBLIC / rel).resolve().parent
        known = (
            PIXABAY.resolve(), COVERR.resolve(), PEXELS.resolve(),
            AI_DIR.resolve(), (PUBLIC / "assets" / "backgrounds").resolve(),
            YIKE_DIR.resolve(),
        )
        if any(parent == k or k in parent.parents for k in known):
            return _safe_dest(rel), rel
    name = str(cloud.get("name") or "cloud.bin")
    name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "cloud.bin"
    suffix = Path(name).suffix.lower()
    if cloud.get("kind") == "video" or suffix in (".mp4", ".mov", ".m4v", ".webm", ".mkv"):
        YIKE_1080.mkdir(parents=True, exist_ok=True)
        dest = YIKE_1080 / name
        return _unique_path(dest), f"assets/yike/1080/{dest.name}"
    YIKE_IMAGES.mkdir(parents=True, exist_ok=True)
    dest = YIKE_IMAGES / name
    return _unique_path(dest), f"assets/yike/images/{dest.name}"


def _download_cloud(fsid: str, name: str, dest: Path) -> tuple[int, str]:
    """从一刻相册下载到 dest，返回 (字节数, MD5)。失败不留半截文件。"""
    url = f"{YIKE_BASE}/api/download?fsid={urllib.parse.quote(str(fsid))}&name={urllib.parse.quote(name)}"
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5()
    got = 0
    try:
        with _LOCAL_OPENER.open(url, timeout=180) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            with part.open("wb") as fh:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
                    digest.update(chunk)
                    got += len(chunk)
        if total and got != total:
            raise RuntimeError(f"下载不完整：{got}/{total} 字节")
        part.replace(dest)
        return got, digest.hexdigest()
    except Exception:
        part.unlink(missing_ok=True)
        dest.unlink(missing_ok=True)
        raise


def upload_to_cloud(jid: str, rels: list[str], album: str, tid: str,
                    remove_after: bool) -> None:
    failed = 0
    done = 0
    for i, rel in enumerate(rels, 1):
        try:
            target = _safe_dest(rel)
            if not target.is_file():
                raise RuntimeError("本地文件不存在")
            _log(jid, f"[{i}/{len(rels)}] 上传 {rel}")
            local_md5 = _file_md5(target)
            submitted = _yike_json(
                "/api/upload",
                {"path": str(target), "album": album, "tid": tid},
                timeout=60,
            )
            if not submitted.get("ok"):
                raise RuntimeError(submitted.get("error") or "提交上传失败")
            cloud_job = submitted.get("id")
            state = "queued"
            detail = {}
            for _ in range(2400):          # 最多等 20 分钟
                detail = (_yike_json(f"/api/job?id={cloud_job}", timeout=30).get("job") or {})
                state = detail.get("state") or "queued"
                if state in ("done", "error"):
                    break
                time.sleep(0.5)
            if state != "done":
                raise RuntimeError(detail.get("message") or f"上传状态 {state}")
            item = detail.get("result") or {}
            fsid = str(item.get("fsid") or "")
            if not fsid:
                raise RuntimeError("云端没有返回 fsid")
            if archive_mod is not None:
                hit = archive_mod.mark_cloud(
                    fsid,
                    name=item.get("name") or target.name,
                    md5=item.get("md5") or local_md5,
                    size=item.get("size") or target.stat().st_size,
                    mtime=item.get("mtime") or 0,
                    uploaded=True, album=album, tid=tid,
                )
                if hit is None:
                    _rebuild_archive()
                    archive_mod.mark_cloud(
                        fsid, name=item.get("name") or target.name,
                        md5=item.get("md5") or local_md5, size=item.get("size") or 0,
                        mtime=item.get("mtime") or 0, uploaded=True,
                        album=album, tid=tid,
                    )
            _log(jid, f"  云端已收：{item.get('name') or target.name}（fsid {fsid}）")
            _audit("上传云盘", f"{rel} → fsid {fsid}")
            done += 1
            if remove_after:
                removed = delete_asset(rel)
                _log(jid, f"  上传成功，已删本地 {', '.join(removed)}")
                _audit("上传后删本地", "，".join(removed))
            else:
                _log(jid, "  本地文件保留（未勾选「上传后删本地」）")
        except Exception as exc:  # noqa: BLE001
            _log(jid, f"  失败：{exc}")
            _audit("上传云盘失败", f"{rel} · {exc}")
            failed += 1
    _rebuild_archive()
    _log(jid, f"完成：成功 {done} / 失败 {failed}")
    _audit("上传云盘完成", f"成功 {done} / 失败 {failed}")


def pull_from_cloud(jid: str, items: list[dict]) -> None:
    if archive_mod is None:
        raise RuntimeError("tools/archive.py 不可用")
    payload = archive_mod.load()
    archive_items = payload.get("items") or []
    done = failed = skipped = 0
    for i, cloud in enumerate(items, 1):
        try:
            fsid = str(cloud.get("fsid") or "")
            name = str(cloud.get("name") or "")
            md5 = str(cloud.get("md5") or "").lower()
            if not fsid:
                raise RuntimeError("缺少 fsid")
            hit = archive_mod._cloud_hit(
                archive_items, md5=md5, name=name, fsid=fsid, provider="yike")
            dest, rel = _pull_destination(cloud, hit)
            if dest.exists():
                same = bool(md5) and _file_md5(dest) == md5
                if not md5:
                    same = dest.stat().st_size == int(cloud.get("size") or 0)
                if same:
                    archive_mod.mark_cloud(fsid, name=name, md5=md5,
                                           size=cloud.get("size") or 0,
                                           mtime=cloud.get("mtime") or 0)
                    _log(jid, f"[{i}/{len(items)}] 已在本地 {rel}")
                    skipped += 1
                    continue
                dest = _unique_path(dest)
                rel = dest.relative_to(PUBLIC).as_posix()
            _log(jid, f"[{i}/{len(items)}] 拉回 {name} → {rel}")
            size, got_md5 = _download_cloud(fsid, name, dest)
            if md5 and got_md5 != md5:
                dest.unlink(missing_ok=True)
                raise RuntimeError(f"MD5 不一致（云端 {md5[:10]} / 本地 {got_md5[:10]}）")
            archive_mod.mark_cloud(fsid, name=name, md5=got_md5,
                                   size=size, mtime=cloud.get("mtime") or 0)
            _log(jid, f"  完成 {round(size / 1e6, 1)}MB")
            _audit("云盘拉回", f"{name} → {rel}")
            done += 1
        except Exception as exc:  # noqa: BLE001
            _log(jid, f"  失败：{exc}")
            _audit("云盘拉回失败", f"{cloud.get('name') or cloud.get('fsid')} · {exc}")
            failed += 1
    _rebuild_archive()
    _log(jid, f"完成：拉回 {done} / 已在本地 {skipped} / 失败 {failed}")
    _audit("云盘拉回完成", f"拉回 {done} / 跳过 {skipped} / 失败 {failed}")

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
MAX_LINES = 1500


# ------------------------------------------------------------------ 功能路由


def _story_router():
    root = str(ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    from features.story_to_handdrawn import router

    return router


def _illustrated_router():
    root = str(ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    from features.clean_illustration_motion import router

    return router


YIKE_INFO: dict = {}


def start_yikedrive() -> dict:
    """一刻相册网盘是独立 Handler + 端口 8777，这里在后台线程拉起来。"""
    try:
        root = str(ROOT)
        if root not in sys.path:
            sys.path.insert(0, root)
        from features.yikedrive import app as yike_app

        info = yike_app.start_background()
        info["url"] = f"http://127.0.0.1:{info.get('port', 8777)}"
        return info
    except Exception as exc:  # noqa: BLE001
        return {"started": False, "url": "", "reason": str(exc)}


# ------------------------------------------------------- 123 云盘（OpenList）
OPENLIST_DIR = ROOT / "tools" / "openlist"
OPENLIST_PORT = int(os.environ.get("OPENLIST_PORT", "8788"))
OPENLIST_INFO: dict = {}
_OPENLIST_PROC = None


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def start_openlist() -> dict:
    """123 云盘用 OpenList 当引擎。它是独立 exe，这里顺手拉到本机 8788。"""
    global _OPENLIST_PROC
    url = f"http://127.0.0.1:{OPENLIST_PORT}"
    exe = OPENLIST_DIR / "openlist.exe"
    if _port_open(OPENLIST_PORT):
        return {"started": True, "url": url, "reason": "already running"}
    if not exe.exists():
        return {"started": False, "url": "", "reason": "缺少 tools/openlist/openlist.exe"}
    try:
        (ROOT / "out").mkdir(exist_ok=True)
        log = open(ROOT / "out" / "openlist.log", "ab")
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        _OPENLIST_PROC = subprocess.Popen(
            [str(exe), "server", "--data", str(OPENLIST_DIR / "data"), "--force-bin-dir"],
            cwd=str(OPENLIST_DIR),
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )
        for _ in range(40):
            if _port_open(OPENLIST_PORT):
                return {"started": True, "url": url, "reason": ""}
            if _OPENLIST_PROC.poll() is not None:
                return {"started": False, "url": "", "reason": "启动失败，看 out/openlist.log"}
            time.sleep(0.25)
        return {"started": False, "url": url, "reason": "启动超时"}
    except Exception as exc:  # noqa: BLE001
        return {"started": False, "url": "", "reason": str(exc)}


def _stop_openlist() -> None:
    if _OPENLIST_PROC and _OPENLIST_PROC.poll() is None:
        try:
            _OPENLIST_PROC.terminate()
            _OPENLIST_PROC.wait(3)
        except Exception:  # noqa: BLE001
            pass


atexit.register(_stop_openlist)


# ------------------------------------------------------------------ 任务


def _job_new(action: str, name: str = "") -> str:
    jid = uuid.uuid4().hex[:8]
    with JOBS_LOCK:
        JOBS[jid] = {"status": "running", "lines": [], "started": time.time(),
                     "action": action, "name": name}
    return jid


def _log(jid: str, line: str) -> None:
    with JOBS_LOCK:
        buf = JOBS[jid]["lines"]
        buf.append(str(line).rstrip())
        if len(buf) > MAX_LINES:
            del buf[: len(buf) - MAX_LINES]


def _finish(jid: str, ok: bool) -> None:
    with JOBS_LOCK:
        JOBS[jid]["status"] = "done" if ok else "failed"
        JOBS[jid]["finished"] = time.time()


def start_process_job(action: str, name: str | None = None,
                      where: str | None = None, frame: int | None = None) -> str:
    jid = _job_new(action, name or "")

    def worker() -> None:
        cmd = [sys.executable, str(ROOT / "studio.py"), action]
        if name:
            cmd.append(name)
        if where and action in ("render", "all"):
            cmd += ["--where", where]
        if frame is not None and action == "preview":
            cmd += ["--frame", str(frame)]

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        try:
            proc = subprocess.Popen(
                cmd, cwd=ROOT, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
        except Exception as exc:  # noqa: BLE001
            _log(jid, f"[启动失败] {exc}")
            _finish(jid, False)
            return
        assert proc.stdout is not None
        for line in proc.stdout:
            _log(jid, line)
        proc.wait()
        _finish(jid, proc.returncode == 0)

    threading.Thread(target=worker, daemon=True).start()
    return jid


def start_callable_job(action: str, fn, name: str = "") -> str:
    jid = _job_new(action, name)

    def worker() -> None:
        ok = False
        try:
            fn(jid)
            ok = True
        except Exception as exc:  # noqa: BLE001
            _log(jid, f"[错误] {exc}")
        _finish(jid, ok)

    threading.Thread(target=worker, daemon=True).start()
    return jid


# ------------------------------------------------------------------ 素材


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "clip"


def _page_count(total: int, per: int) -> int:
    return max(1, -(-int(total or 0) // max(1, per)))


def search_materials(
    q: str,
    min_dur: float,
    max_dur: float,
    target: float,
    provider: str = "pixabay",
    *,
    kind: str = "video",
    page_start: int = 1,
    pages: int | None = None,
) -> dict:
    """返回 {items, page_start, pages, total_pages, total_results}。"""
    start = max(1, int(page_start))
    kind = "image" if kind == "image" else "video"

    if provider == "coverr":
        if kind == "image":
            raise RuntimeError("Coverr 只有视频，没有图片素材；图片请选 Pixabay 或 Pexels")
        if cr is None:
            raise RuntimeError("tools/fetch_coverr.py 不可用")
        key = cr.read_key()          # 没配 key 时抛带指引的 RuntimeError
        opener = cr.make_opener(None)
        n = pages or 2
        candidates, total = cr.search(
            opener, key, q, min_dur, max_dur, target,
            page_size=50, pages=n, start_page=start,
        )
        return {
            "items": [cr.item_from_hit(hit) for _score, hit in candidates],
            "page_start": start, "pages": n,
            "total_pages": _page_count(total, 50), "total_results": total,
        }

    if provider == "pexels":
        if px is None:
            raise RuntimeError("tools/fetch_pexels.py 不可用")
        if not px.key_configured():
            raise RuntimeError(
                "缺少浏览器依赖：pip install cloakbrowser（推荐）或 pip install playwright"
            )
        # 搜索页缓慢（真实浏览器 ~10s/页）；每页只剩 8~12 条横屏，翻 4 页才够看
        n = pages or (6 if kind == "video" else 4)
        rows, info = px.search(
            q, max_width=1920, pages=n, start_page=start, kind=kind, meta=True,
            min_dur=min_dur, max_dur=max_dur, target=target,
        )
        return {
            "items": rows, "page_start": start, "pages": n,
            "total_pages": max(1, int(info.get("total_pages") or 1)),
            "total_results": int(info.get("total_results") or len(rows)),
        }

    if provider != "pixabay":
        raise RuntimeError("未知素材源")
    if pb is None:
        raise RuntimeError("tools/fetch_pixabay.py 不可用")
    key = pb.read_key()
    opener = pb.make_opener(None)
    if kind == "image":
        n = pages or 3
        rows, total = pb.search_images(opener, key, q, pages=n, start_page=start)
        return {
            "items": rows, "page_start": start, "pages": n,
            "total_pages": _page_count(total, 50), "total_results": total,
        }
    # 每页 50 条，翻 3 页 ≈ 150 条原始候选；翻页由界面「加载更多」补
    n = pages or 3
    candidates, total = pb.search(
        opener, key, q, min_dur, max_dur, target, pages=n, start_page=start
    )
    out = []
    for _score, hit, variant in candidates:
        videos = hit.get("videos") or {}
        thumb = (
            (videos.get("medium") or {}).get("thumbnail")
            or (videos.get("small") or {}).get("thumbnail")
            or (videos.get("tiny") or {}).get("thumbnail")
        )
        out.append({
            "id": hit.get("id"),
            "provider": "pixabay",
            "thumb": thumb,
            "pageURL": hit.get("pageURL"),
            "tags": hit.get("tags"),
            "user": hit.get("user"),
            "duration": hit.get("duration"),
            "width": variant.get("width"),
            "height": variant.get("height"),
            "size_mb": round((variant.get("size") or 0) / 1e6, 1),
            "url": variant.get("url"),
        })
    return {
        "items": out, "page_start": start, "pages": n,
        "total_pages": min(_page_count(total, 50), 10),
        "total_results": total,
    }


def source_status() -> dict:
    def ready(module) -> bool:
        check = getattr(module, "key_configured", None)
        return bool(module is not None and check and check())

    return {
        "pixabay": {
            "label": "Pixabay",
            "configured": ready(pb),
            "keyFile": "tools/pixabay_key.txt",
            "env": "PIXABAY_KEY",
            "docs": "https://pixabay.com/api/docs/",
        },
        "coverr": {
            "label": "Coverr",
            "configured": ready(cr),
            "keyFile": "tools/coverr_key.txt",
            "env": "COVERR_KEY",
            "docs": "https://api.coverr.co/docs/",
        },
        "pexels": {
            "label": "Pexels",
            "configured": ready(px),       # 不需要 key，只要浏览器依赖在
            "keyFile": "",
            "env": "",
            "docs": "https://www.pexels.com/license/",
            "note": "无需 API key · 浏览器翻 4 页，约 30~60 秒",
        },
    }


def fetch_thumb(url: str) -> Path:
    """把远程缩略图搬到本地缓存，浏览器有没有挂代理都能看到。"""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {
        "cdn.pixabay.com", "storage.coverr.co", "cdn.coverr.co", "images.pexels.com",
    }:
        raise ValueError("只接受 Pixabay / Coverr / Pexels 缩略图 CDN")
    THUMBS.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(url.encode()).hexdigest()[:20]
    for suffix in (".jpg", ".png", ".webp"):
        cached = THUMBS / (digest + suffix)
        if cached.exists() and cached.stat().st_size > 1024:
            return cached
    opener = urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with opener.open(req, timeout=40) as resp:
        ctype = resp.headers.get_content_type()
        suffix = {
            "image/png": ".png",
            "image/webp": ".webp",
        }.get(ctype, ".jpg")
        dest = THUMBS / (digest + suffix)
        dest.write_bytes(resp.read())
    return dest


IMAGE_DIRS = {"pixabay": PIXABAY / "images", "pexels": PEXELS / "images"}


def _download_images(jid: str, items: list[dict], query: str, provider: str) -> None:
    if provider not in IMAGE_DIRS:
        raise RuntimeError("这个素材源没有图片素材")
    if http_download is None:
        raise RuntimeError("tools/http_download.py 不可用")
    directory = IMAGE_DIRS[provider]
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "manifest.json"
    manifest = []
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = []
    known = {m.get("file") for m in manifest}
    archived = _archived_ids()
    slug = _slug(query)
    failed = 0
    for i, it in enumerate(items, 1):
        media_id = re.sub(r"[^0-9A-Za-z_-]+", "", str(it.get("id") or "")) or "img"
        name = f"{slug}__{media_id}.jpg"
        dest = directory / name
        if name in known or dest.exists():
            _log(jid, f"[{i}/{len(items)}] 已存在 {name}")
            continue
        if (provider, str(it.get("id") or "")) in archived or (provider, media_id) in archived:
            _log(jid, f"[{i}/{len(items)}] 档案已有（可能已传云盘/已删本地），跳过 {name}")
            continue
        _log(jid, f"[{i}/{len(items)}] 下载图片 {name}  {it.get('width')}x{it.get('height')}")
        try:
            http_download.fetch(None, it["url"], dest)
        except Exception as exc:  # noqa: BLE001
            _log(jid, f"  失败：{exc}")
            failed += 1
            continue
        manifest.append({
            "file": name, "provider": provider, "query": query, "kind": "image",
            "id": it.get("id"), "title": it.get("title"),
            "pageURL": it.get("pageURL"), "user": it.get("user"),
            "tags": it.get("tags"), "width": it.get("width"),
            "height": it.get("height"), "bytes": dest.stat().st_size,
        })
        known.add(name)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if failed:
        _log(jid, f"有 {failed} 个图片下载失败")
    _log(jid, "完成")
    _audit("下载完成", f"{provider}/图片 {query} · 在册 {len(manifest)} 张")
    _rebuild_archive()


def download_items(
    jid: str,
    items: list[dict],
    query: str,
    provider: str = "pixabay",
    kind: str = "video",
) -> None:
    if kind == "image":
        _download_images(jid, items, query, provider)
        return
    module = {"pixabay": pb, "coverr": cr, "pexels": px}.get(provider)
    directory = {"pixabay": PIXABAY, "coverr": COVERR, "pexels": PEXELS}.get(provider)
    if module is None or directory is None:
        raise RuntimeError("未知素材源")
    directory.mkdir(parents=True, exist_ok=True)
    opener = module.make_opener(None)
    manifest_path = directory / "manifest.json"
    manifest = []
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = []
    known = {m.get("file") for m in manifest}
    archived = _archived_ids()
    slug = _slug(query)
    failed = 0

    for i, it in enumerate(items, 1):
        media_id = re.sub(r"[^0-9A-Za-z_-]+", "", str(it.get("id") or "")) or "video"
        name = f"{slug}__{media_id}.mp4"
        dest = directory / name
        if name in known or dest.exists():
            _log(jid, f"[{i}/{len(items)}] 已存在 {name}")
            continue
        if (provider, str(it.get("id") or "")) in archived or (provider, media_id) in archived:
            _log(jid, f"[{i}/{len(items)}] 档案已有（可能已传云盘/已删本地），跳过 {name}")
            continue
        size = (
            f"{it.get('size_mb')}MB"
            if it.get("size_mb") is not None
            else "大小未知"
        )
        _log(
            jid,
            f"[{i}/{len(items)}] 下载 {name}  "
            f"{it.get('width')}x{it.get('height')}  {size}",
        )
        try:
            got = module.download(opener, it["url"], dest)
        except Exception as exc:  # noqa: BLE001
            _log(jid, f"  失败：{exc}")
            failed += 1
            continue
        if dest.exists() and dest.stat().st_size < 1024:
            _log(jid, "  失败：文件太小，已删除")
            dest.unlink(missing_ok=True)
            failed += 1
            continue
        manifest.append({
            "file": name, "provider": provider, "query": query, "id": it["id"],
            "title": it.get("title"),
            "pageURL": it.get("pageURL"), "user": it.get("user"),
            "tags": it.get("tags"), "duration": it.get("duration"),
            "width": it.get("width"), "height": it.get("height"), "bytes": got,
        })
        known.add(name)

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if failed:
        _log(jid, f"有 {failed} 个文件下载失败，其余继续")
    _log(jid, "转码 1080p …")
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "normalize_clips.py")],
        cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace",
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    for line in (proc.stdout or "").splitlines():
        _log(jid, line)
    if proc.returncode != 0:
        raise RuntimeError("转码失败")
    _log(jid, "完成")
    _audit("下载完成", f"{provider}/视频 {query} · 在册 {len(manifest)} 条")
    _rebuild_archive()


def _credit_map() -> dict[str, dict]:
    """文件名 → 来源信息，给素材库每个卡片挂署名。"""
    if credits_mod is None:
        return {}
    try:
        index = {r["file"]: r for r in credits_mod.collect()}
    except Exception:  # noqa: BLE001
        return {}
    # 从云盘拉回的文件落在 assets/yike/，manifest 里没有来源；
    # 档案按 MD5 记得原网站，这里补回去。
    if archive_mod is not None:
        try:
            by_md5 = {
                str(i.get("md5") or "").lower(): i
                for i in (archive_mod.load().get("items") or [])
                if i.get("md5")
            }
            for name, record in index.items():
                if str(record.get("provider") or "") not in ("", "unknown", "yike"):
                    continue
                hit = by_md5.get(str(record.get("md5") or "").lower())
                if not hit or str(hit.get("provider") or "") in ("", "unknown", "yike"):
                    continue
                index[name] = {**record, **{
                    k: hit.get(k) for k in (
                        "provider", "title", "author", "page", "license",
                        "query", "tags", "width", "height", "duration",
                    )
                }}
        except Exception:  # noqa: BLE001
            pass
    return index


_CREDIT_PROVIDERS = ("pixabay", "coverr", "pexels", "ai")


def _merge_archived_credits(records: list[dict]) -> list[dict]:
    """本地已删/已传云盘的素材，档案里还有来源，署名清单补回来。"""
    if archive_mod is None:
        return records
    try:
        items = archive_mod.load().get("items") or []
    except Exception:  # noqa: BLE001
        return records
    seen = {str(r.get("md5") or "").lower() for r in records if r.get("md5")}
    for it in items:
        md5 = str(it.get("md5") or "").lower()
        provider = str(it.get("provider") or "")
        if not md5 or md5 in seen or provider not in _CREDIT_PROVIDERS:
            continue
        seen.add(md5)
        records.append({
            "file": it.get("file") or "",
            "kind": it.get("kind") or "video",
            "rel": it.get("rel") or "",
            "size": it.get("size") or 0,
            "md5": it.get("md5"),
            "provider": provider,
            "title": it.get("title") or "",
            "author": it.get("author") or "",
            "page": it.get("page") or "",
            "license": it.get("license") or "",
            "query": it.get("query") or "",
            "tags": it.get("tags") or "",
            "width": it.get("width") or 0,
            "height": it.get("height") or 0,
            "duration": it.get("duration"),
            "id": it.get("id"),
        })
    return records


def write_credits() -> tuple[Path, list[dict]]:
    """生成 out/CREDITS.md 并刷新 MD5 登记簿，返回 (路径, 记录)。"""
    if credits_mod is None:
        raise RuntimeError("tools/credits.py 不可用")
    records = _merge_archived_credits(credits_mod.collect())
    text = credits_mod.render_markdown(records)
    dest = OUT / "CREDITS.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    credits_mod.update_registry(records)
    _audit("导出署名", f"{len(records)} 条")
    return dest, records


def library() -> dict:
    credits = _credit_map()
    cloud_map = {}
    if archive_mod is not None:
        try:
            for record in archive_mod.load().get("items") or []:
                clouds = record.get("clouds")
                entries = [c for c in clouds.values() if isinstance(c, dict)] \
                    if isinstance(clouds, dict) else []
                if any(c.get("present") for c in entries):
                    cloud_map[str(record.get("file") or "")] = record
        except Exception:  # noqa: BLE001
            pass
    videos = []
    for d, rel in (
        (PIXABAY_1080, "assets/pixabay/1080"),
        (COVERR_1080, "assets/coverr/1080"),
        (PEXELS_1080, "assets/pexels/1080"),
        (PUBLIC / "assets" / "backgrounds", "assets/backgrounds"),
        (YIKE_1080, "assets/yike/1080"),
    ):
        if not d.exists():
            continue
        for p in sorted(d.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True):
            st = p.stat()
            if st.st_size < 1024:          # 跳过没下完的半截文件
                continue
            videos.append({
                "name": p.name, "kind": "video",
                "rel": f"{rel}/{p.name}",
                "url": f"/media/{rel}/{p.name}",
                "size_mb": round(st.st_size / 1e6, 1),
                "cloud": p.name in cloud_map,
                "mtime": time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime)),
                "credit": credits.get(p.name) or {},
                "md5": (credits.get(p.name) or {}).get("md5") or "",
            })
    images = []
    if AI_DIR.exists():
        for p in sorted(AI_DIR.rglob("*.png"), key=lambda x: x.stat().st_mtime, reverse=True):
            st = p.stat()
            if st.st_size < 1024:
                continue
            rel = p.relative_to(PUBLIC).as_posix()   # assets/ai/ai_000.png
            images.append({
                "name": p.name, "kind": "image",
                "rel": rel,
                "url": f"/media/{rel}",
                "size_mb": round(st.st_size / 1e6, 2),
                "cloud": p.name in cloud_map,
                "mtime": time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime)),
                "credit": credits.get(p.name) or {},
                "md5": (credits.get(p.name) or {}).get("md5") or "",
            })
    for base, rel_dir in (
        (PIXABAY / "images", "assets/pixabay/images"),
        (PEXELS / "images", "assets/pexels/images"),
        (YIKE_IMAGES, "assets/yike/images"),
    ):
        if not base.exists():
            continue
        for p in sorted(base.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                continue
            st = p.stat()
            if st.st_size < 1024:
                continue
            rel = f"{rel_dir}/{p.name}"
            images.append({
                "name": p.name, "kind": "image",
                "rel": rel, "url": f"/media/{rel}",
                "size_mb": round(st.st_size / 1e6, 2),
                "cloud": p.name in cloud_map,
                "mtime": time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime)),
                "credit": credits.get(p.name) or {},
                "md5": (credits.get(p.name) or {}).get("md5") or "",
            })
    return {"videos": videos, "images": images}


def delete_asset(rel: str) -> list[str]:
    """删掉素材库里的一个文件；视频会连原片和 manifest 记录一起清掉。"""
    rel = (rel or "").replace("\\", "/").lstrip("/")
    target = (PUBLIC / rel).resolve()
    root = PUBLIC.resolve()
    if root not in target.parents or not target.is_file():
        raise ValueError("素材不存在")

    removed = [rel]
    target.unlink()

    parts = rel.split("/")
    # assets/<provider>/1080/name.mp4 → 原片 assets/<provider>/name.mp4 也删
    if (len(parts) == 4 and parts[0] == "assets" and parts[2] == "1080"
            and parts[1] in ("pixabay", "coverr", "pexels")):
        provider, name = parts[1], parts[3]
        source = PUBLIC / "assets" / provider / name
        if source.is_file():
            source.unlink()
            removed.append(f"assets/{provider}/{name}")
        manifest = PUBLIC / "assets" / provider / "manifest.json"
        if manifest.exists():
            try:
                items = json.loads(manifest.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                items = []
            kept = [m for m in items if m.get("file") != name]
            if len(kept) != len(items):
                manifest.write_text(
                    json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8"
                )

    # assets/<provider>/images/name.jpg → 清图片 manifest
    if (len(parts) == 4 and parts[0] == "assets" and parts[2] == "images"
            and parts[1] in ("pixabay", "pexels")):
        manifest = PUBLIC / "assets" / parts[1] / "images" / "manifest.json"
        if manifest.exists():
            try:
                items = json.loads(manifest.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                items = []
            kept = [m for m in items if m.get("file") != parts[3]]
            if len(kept) != len(items):
                manifest.write_text(
                    json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8"
                )

    if credits_mod is not None:
        try:
            credits_mod.update_registry(credits_mod.collect())
        except Exception:  # noqa: BLE001
            pass
    _rebuild_archive()
    _audit("删除素材", "、".join(removed))
    return removed


# ------------------------------------------------------------------ 期数


def episodes() -> list[dict]:
    items = []
    for p in sorted(EPISODES.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            scenes = data.get("scenes", [])
            if not scenes:
                items.append({"name": p.stem, "title": "（旧格式）" + p.stem,
                              "scenes": 0, "seconds": 0})
                continue
            title = next((s.get("title") for s in scenes if s.get("kind") == "title"), "") or p.stem
            frames = sum(int(s.get("durationInFrames", 0)) for s in scenes)
            items.append({
                "name": p.stem, "title": title, "scenes": len(scenes),
                "seconds": round(max(0, frames - max(0, len(scenes) - 1) * 14) / 30, 1),
            })
        except Exception as exc:  # noqa: BLE001
            items.append({"name": p.stem, "title": f"(解析失败: {exc})", "scenes": 0, "seconds": 0})
    return items


def videos() -> list[dict]:
    out = []
    for p in sorted(OUT.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        out.append({"name": p.name, "size_mb": round(st.st_size / 1e6, 1),
                    "mtime": time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime))})
    return out


def safe_name(name: str) -> str:
    name = unquote(name)
    if not re.fullmatch(r"[0-9A-Za-z_\-一-龥]+", name):
        raise ValueError("非法名称")
    return name


def safe_rel(rel: str) -> str:
    rel = unquote(rel)
    if ".." in rel or rel.startswith(("/", "\\")):
        raise ValueError("非法路径")
    return rel


# ------------------------------------------------------------------ HTTP


class Handler(BaseHTTPRequestHandler):
    server_version = "SermonStudio/2.0"

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

    def _file(self, path: Path, download_name: str | None = None) -> None:
        """按 Range 分块发送。素材库几十个视频，整文件读进内存会把页面拖死。"""
        try:
            self._send_file(path, download_name)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # 卡片封面截完就断连是常态，别往日志里刷 traceback
            pass

    def _send_file(self, path: Path, download_name: str | None = None) -> None:
        if not path.exists() or not path.is_file():
            return self._json({"error": "not found"}, 404)
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".md": "text/markdown; charset=utf-8",
            ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp",
            ".mp4": "video/mp4", ".json": "application/json; charset=utf-8",
            ".log": "text/plain; charset=utf-8",
        }.get(path.suffix, "application/octet-stream")
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        header = self.headers.get("Range") or ""
        match = re.match(r"bytes=(\d*)-(\d*)", header.strip())
        if match:
            first, last = match.group(1), match.group(2)
            if first:
                start = int(first)
                if last:
                    end = min(int(last), size - 1)
            elif last:
                start = max(0, size - int(last))
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        length = max(0, end - start + 1)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        cache = "no-store" if path.suffix in (".html", ".js", ".css", ".json") else "private, max-age=3600"
        self.send_header("Cache-Control", cache)
        if download_name:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{download_name}"'
            )
        self.end_headers()
        try:
            with path.open("rb") as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(256 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # ---------- GET

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path, qs = parsed.path, parse_qs(parsed.query)
        try:
            if path == "/story" or path.startswith("/story/") or path.startswith("/api/story"):
                if _story_router().handle_get(self, path):
                    return
            if (
                path == "/illustrated"
                or path.startswith("/illustrated/")
                or path.startswith("/api/illustrated")
            ):
                if _illustrated_router().handle_get(self, path):
                    return
            if path in ("/", "/index.html"):
                return self._file(STATIC / "index.html")
            if path.startswith("/static/"):
                return self._file(STATIC / safe_rel(path[len("/static/"):]))
            if path.startswith("/files/"):
                return self._file(OUT / safe_rel(path[len("/files/"):]))
            if path.startswith("/media/"):
                return self._file(PUBLIC / safe_rel(path[len("/media/"):]))
            if path.startswith("/assets/"):          # 旧路径，留作兼容
                return self._file(PUBLIC / safe_rel(path[len("/assets/"):]))

            if path == "/thumb":
                u = unquote((qs.get("u") or [""])[0])
                if not u:
                    return self._json({"error": "缺少 u"}, 400)
                return self._file(fetch_thumb(u))
            if path == "/api/search":
                q = (qs.get("q") or [""])[0].strip()
                if not q:
                    return self._json({"error": "缺少关键词"}, 400)
                provider = (qs.get("provider") or ["pixabay"])[0].strip().lower()
                kind = (qs.get("kind") or ["video"])[0].strip().lower()
                if kind not in ("video", "image"):
                    kind = "video"
                try:
                    page_start = int((qs.get("page_start") or ["1"])[0])
                    page_count = int((qs.get("pages") or ["0"])[0]) or None
                except ValueError:
                    page_start, page_count = 1, None
                if provider not in ("pixabay", "coverr", "pexels"):
                    return self._json({"error": "未知素材源"}, 400)
                try:
                    result = search_materials(
                        q,
                        float((qs.get("min_dur") or ["5"])[0]),
                        float((qs.get("max_dur") or ["30"])[0]),
                        float((qs.get("target") or ["10"])[0]),
                        provider=provider, kind=kind,
                        page_start=page_start, pages=page_count,
                    )
                except Exception as exc:  # noqa: BLE001
                    # 网络抖动（代理半截响应）之类也回给前端，别让界面只看到 500
                    return self._json(
                        {"error": f"{type(exc).__name__}: {exc}"}, 400
                    )
                archived = _archived_ids()
                for item in result.get("items") or []:
                    media_id = str(item.get("id") or "")
                    clean = re.sub(r"[^0-9A-Za-z_-]+", "", media_id)
                    item["archived"] = bool(
                        media_id and (
                            (provider, media_id) in archived
                            or (provider, clean) in archived
                        )
                    )
                _audit("搜索", f"{provider}/{kind} q={q} → {len(result.get('items') or [])} 条")
                return self._json(
                    {"query": q, "provider": provider, "kind": kind, **result}
                )
            if path == "/api/sources":
                return self._json(source_status())
            if path == "/api/yikedrive":
                return self._json(YIKE_INFO or {"started": False, "url": ""})
            if path == "/api/yike/status":
                try:
                    return self._json({"ok": True, **_yike_json("/api/status", timeout=10)})
                except Exception as exc:  # noqa: BLE001
                    return self._json({"ok": False, "error": str(exc)}, 503)
            if path == "/api/yike/albums":
                try:
                    data = _yike_json("/api/albums", timeout=120)
                    return self._json({"ok": True, "albums": data.get("albums") or []})
                except Exception as exc:  # noqa: BLE001
                    return self._json({"ok": False, "error": str(exc)}, 502)
            if path == "/api/yike/files":
                try:
                    force = (qs.get("force") or ["0"])[0] == "1"
                    offset = max(0, int((qs.get("offset") or ["0"])[0]))
                    limit = min(120, max(1, int((qs.get("limit") or ["60"])[0])))
                    album = (qs.get("album") or [""])[0]
                    tid = (qs.get("tid") or [""])[0]
                    summary = None
                    if (qs.get("sync") or ["1"])[0] == "1":
                        summary = _sync_cloud(force=force)
                    data = _yike_json(
                        f"/api/files?force={'1' if force else '0'}"
                        f"&album={quote(album)}&tid={quote(tid)}"
                        f"&offset={offset}&limit={limit}", timeout=180,
                    )
                    page = data.get("files") or []
                    total = int(data.get("total") or 0)
                    return self._json({
                        "ok": True, "files": page, "total": total,
                        "offset": offset, "has_more": offset + len(page) < total,
                        "sync": summary,
                    })
                except Exception as exc:  # noqa: BLE001
                    return self._json(
                        {"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 502
                    )
            if path == "/api/credits":
                dest, records = write_credits()
                return self._json({
                    "summary": credits_mod.summary(records) if credits_mod else "",
                    "count": len(records),
                    "markdown": dest.read_text(encoding="utf-8"),
                })
            if path == "/api/credits.md":
                dest, _records = write_credits()
                return self._file(dest, download_name="CREDITS.md")
            if path == "/api/archive":
                if archive_mod is None:
                    return self._json({"error": "tools/archive.py 不可用"}, 400)
                items = archive_mod.build()
                return self._json({"count": len(items), "items": items})
            if path == "/api/archive.json":
                if archive_mod is None:
                    return self._json({"error": "tools/archive.py 不可用"}, 400)
                dest = archive_mod.write(archive_mod.build())
                _audit("导出档案", f"{dest.name}")
                return self._file(dest, download_name="archive.json")
            if path == "/api/actions":
                lines: list[str] = []
                if ACTIONS_LOG.exists():
                    try:
                        lines = ACTIONS_LOG.read_text(encoding="utf-8").splitlines()[-400:]
                    except OSError:
                        lines = []
                return self._json({"lines": lines})
            if path == "/api/actions.log":
                return self._file(ACTIONS_LOG, download_name="actions.log")
            if path == "/api/library":
                return self._json(library())
            if path == "/api/episodes":
                return self._json(episodes())
            if path.startswith("/api/episode/"):
                name = safe_name(path[len("/api/episode/"):])
                p = EPISODES / f"{name}.json"
                if not p.exists():
                    return self._json({"error": "不存在"}, 404)
                return self._json(json.loads(p.read_text(encoding="utf-8")))
            if path.startswith("/api/job/"):
                with JOBS_LOCK:
                    job = JOBS.get(path[len("/api/job/"):])
                    if not job:
                        return self._json({"error": "no job"}, 404)
                    return self._json(job)
            if path == "/api/videos":
                return self._json(videos())
            return self._json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._json({"error": str(exc)}, 500)

    # ---------- PUT / POST

    def do_PUT(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            if path.startswith("/api/story"):
                if _story_router().handle_put(self, path, self._body()):
                    return
            if path.startswith("/api/illustrated"):
                if _illustrated_router().handle_put(self, path, self._body()):
                    return
            if path.startswith("/api/episode/"):
                name = safe_name(path[len("/api/episode/"):])
                data = self._body()
                p = EPISODES / f"{name}.json"
                p.parent.mkdir(exist_ok=True)
                p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                return self._json({"ok": True})
            return self._json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._json({"error": str(exc)}, 500)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            body = self._body()

            if path.startswith("/api/story"):
                if _story_router().handle_post(self, path, body):
                    return

            if path.startswith("/api/illustrated"):
                if _illustrated_router().handle_post(self, path, body):
                    return

            if path == "/api/download":
                items = body.get("items") or []
                query = body.get("query") or "clip"
                provider = str(body.get("provider") or "pixabay").lower()
                if not items:
                    return self._json({"error": "没有选中素材"}, 400)
                if provider not in ("pixabay", "coverr", "pexels"):
                    return self._json({"error": "未知素材源"}, 400)
                kind = str(body.get("kind") or "video").lower()
                if kind not in ("video", "image"):
                    kind = "video"
                _audit("下载提交", f"{provider}/{kind} {len(items)} 条 · {query}")
                jid = start_callable_job(
                    "download",
                    lambda j: download_items(j, items, query, provider, kind),
                )
                return self._json({"job": jid})

            if path == "/api/delete":
                try:
                    removed = delete_asset(str(body.get("rel") or ""))
                except (ValueError, OSError) as exc:
                    return self._json({"error": str(exc)}, 400)
                return self._json({"removed": removed})

            if path == "/api/yike/sync":
                try:
                    return self._json({"ok": True, **_sync_cloud(force=bool(body.get("force")))})
                except Exception as exc:  # noqa: BLE001
                    return self._json({"ok": False, "error": str(exc)}, 502)

            if path == "/api/yike/upload":
                rels = [str(r) for r in (body.get("rels") or []) if str(r).strip()]
                if not rels:
                    return self._json({"error": "没有选中素材"}, 400)
                album = str(body.get("album") or "")
                tid = str(body.get("tid") or "")
                remove_after = bool(body.get("remove_after"))
                _audit("上传云盘提交", f"{len(rels)} 个 · 删本地={remove_after}")
                jid = start_callable_job(
                    "upload",
                    lambda j: upload_to_cloud(j, rels, album, tid, remove_after),
                )
                return self._json({"job": jid})

            if path == "/api/yike/pull":
                items = body.get("items") or []
                if not items:
                    return self._json({"error": "没有选中云盘文件"}, 400)
                _audit("云盘拉回提交", f"{len(items)} 个")
                jid = start_callable_job("pull", lambda j: pull_from_cloud(j, items))
                return self._json({"job": jid})

            if path == "/api/yike/cloud_event":
                action = str(body.get("action") or "")
                matched = None
                if archive_mod is not None:
                    if action == "upload":
                        matched = archive_mod.mark_cloud(
                            str(body.get("fsid") or ""),
                            name=str(body.get("name") or ""),
                            md5=str(body.get("md5") or ""),
                            size=int(body.get("size") or 0),
                            mtime=int(body.get("mtime") or 0),
                            uploaded=True,
                            album=str(body.get("album") or ""),
                            tid=str(body.get("tid") or ""),
                        )
                    elif action == "delete":
                        matched = archive_mod.mark_cloud_deleted(str(body.get("fsid") or ""))
                _audit("云盘事件", f"{action} fsid={body.get('fsid')} 命中={bool(matched)}")
                return self._json({"ok": True, "matched": bool(matched)})

            if path == "/api/gen":
                prompts = [p for p in (body.get("prompts") or []) if str(p).strip()]
                if not prompts:
                    return self._json({"error": "没有提示词"}, 400)
                KERNEL_DIR.mkdir(parents=True, exist_ok=True)
                (KERNEL_DIR / "prompts.json").write_text(
                    json.dumps(prompts, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                _audit("Kaggle 出图提交", f"{len(prompts)} 条提示词")
                jid = start_process_job("gen")
                return self._json({"job": jid})

            if path == "/api/job":
                action = body.get("action", "")
                if action not in ("fetch", "gen", "render", "all", "status", "preview"):
                    return self._json({"error": "未知操作"}, 400)
                jid = start_process_job(action, body.get("name") or None,
                                        body.get("where"), body.get("frame"))
                return self._json({"job": jid})

            if path == "/api/open":
                if os.name == "nt":
                    os.startfile(str(OUT))  # type: ignore[attr-defined]
                return self._json({"ok": True})

            return self._json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._json({"error": str(exc)}, 500)


def free_port(start: int = 8975) -> int:
    for port in range(start, start + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    YIKE_INFO.update(start_yikedrive())
    OPENLIST_INFO.update(start_openlist())

    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"\n  sermon-studio 素材工作台：{url}")
    if YIKE_INFO.get("url"):
        state = "已启动" if YIKE_INFO.get("started") else "已在运行"
        print(f"  一刻相册网盘（{state}）：{YIKE_INFO['url']}")
    elif YIKE_INFO.get("reason"):
        print(f"  一刻相册网盘未启动：{YIKE_INFO['reason']}")
    if OPENLIST_INFO.get("url"):
        state = "已启动" if OPENLIST_INFO.get("started") else "已在运行"
        print(f"  123 云盘（{state}）：{OPENLIST_INFO['url']}")
    elif OPENLIST_INFO.get("reason"):
        print(f"  123 云盘未启动：{OPENLIST_INFO['reason']}")
    print("  关闭这个窗口即可停止。\n")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()

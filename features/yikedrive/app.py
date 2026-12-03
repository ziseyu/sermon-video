import hashlib
import json
import os
import random
import re
import shutil
import threading
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import requests

API_ROOT = "https://photo.baidu.com/youai/"
WEB_ROOT = "https://photo.baidu.com/"
UPLOAD_URL = "https://c3.pcs.baidu.com/rest/2.0/pcs/superfile2"
PART_SIZE = 4 * 1024 * 1024
HERE = Path(__file__).resolve().parent
STATE = HERE / "session.json"
INDEX = HERE / "index.html"
CACHE_DIR = HERE / "cache"
THUMB_DIR = CACHE_DIR / "thumbs"
TMP_DIR = CACHE_DIR / "tmp"

SESSION = {"cookie": "", "bdstoken": "", "uk": "", "bduss": ""}
JOBS = {}
LOCK = threading.Lock()
CACHE = {}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
WORKBENCH_URL = os.environ.get("SERMON_BASE", "http://127.0.0.1:8975").rstrip("/")
_NOTIFY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def notify_workbench(payload):
    """把上传/删除事件告诉工作台，让它更新 archive.json；工作台没开就算了。"""
    try:
        request = urllib.request.Request(
            WORKBENCH_URL + "/api/yike/cloud_event",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        _NOTIFY.open(request, timeout=3).read()
    except Exception:  # noqa: BLE001
        pass


def api_headers():
    return {
        "Cookie": SESSION["cookie"],
        "Referer": WEB_ROOT,
        "X-Requested-With": "XMLHttpRequest",
        "User-Agent": UA,
    }


def api(path, params=None, form=None, timeout=90):
    query = {"clienttype": "70", "bdstoken": SESSION["bdstoken"]}
    if params:
        query.update(params)
    if form is None:
        response = requests.get(API_ROOT + path, params=query, headers=api_headers(), timeout=timeout)
    else:
        response = requests.post(API_ROOT + path, params=query, data=form, headers=api_headers(), timeout=timeout)
    try:
        return response.json()
    except ValueError:
        raise RuntimeError(f"接口返回非 JSON：{path}（HTTP {response.status_code}）")


def api_post(path, params=None, timeout=90):
    query = {"clienttype": "70", "bdstoken": SESSION["bdstoken"]}
    if params:
        query.update(params)
    response = requests.post(API_ROOT + path, params=query, headers=api_headers(), timeout=timeout)
    try:
        return response.json()
    except ValueError:
        raise RuntimeError(f"接口返回非 JSON：{path}（HTTP {response.status_code}）")


def load_state():
    if STATE.exists():
        try:
            data = json.loads(STATE.read_text(encoding="utf-8"))
            SESSION.update({k: data.get(k, "") for k in SESSION})
        except ValueError:
            pass


def save_state():
    STATE.write_text(json.dumps(SESSION, ensure_ascii=False), encoding="utf-8")
    try:
        STATE.chmod(0o600)
    except OSError:
        pass


def do_login(cookie):
    cookie = " ".join(cookie.split())
    if "BDUSS" not in cookie:
        raise RuntimeError("这段 Cookie 里没有 BDUSS，请复制完整 Cookie")
    session = requests.Session()
    session.headers.update({"Cookie": cookie, "User-Agent": UA})
    page = session.get(WEB_ROOT + "photo/web/home", timeout=60)
    if "/photo/web/login" in page.url:
        raise RuntimeError("Cookie 无效或已过期（被重定向到登录页）")
    html = page.text
    token = re.search(r"bdstoken['\"]?\s*[:=]\s*['\"]([^'\"]+)['\"]", html)
    candidate = SESSION.copy()
    SESSION.update({"cookie": cookie, "bdstoken": token.group(1) if token else ""})
    info = api("user/v1/getuinfo")
    if info.get("errno"):
        SESSION.update(candidate)
        raise RuntimeError(f"登录校验失败：errno={info.get('errno')} {info.get('error_msg', '')}")
    data = info.get("data") or {}
    SESSION["uk"] = str(data.get("uk") or data.get("user_id") or "")
    match = re.search(r"BDUSS=([^;]+)", cookie)
    SESSION["bduss"] = match.group(1) if match else ""
    save_state()
    return {"uk": SESSION["uk"], "has_token": bool(SESSION["bdstoken"])}


def thumb_of(obj):
    stack = [obj]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                low = key.lower()
                if "thumb" in low or "cover" in low:
                    if isinstance(value, str) and value.startswith("http"):
                        return value
                    if isinstance(value, list):
                        for entry in value:
                            if isinstance(entry, str) and entry.startswith("http"):
                                return entry
                if isinstance(value, (dict, list)):
                    stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)
    return ""


VIDEO_EXT = {"mp4", "mov", "m4v", "avi", "mkv", "flv", "wmv", "webm"}


def parse_item(raw):
    name = str(raw.get("path") or raw.get("server_filename") or "")
    name = name.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return {
        "fsid": str(raw.get("fsid") or raw.get("fs_id") or ""),
        "name": name,
        "size": int(raw.get("size") or 0),
        "mtime": int(raw.get("mtime") or raw.get("server_mtime") or 0),
        "thumb": thumb_of(raw),
        "kind": "video" if ext in VIDEO_EXT else "image",
        "md5": str(raw.get("md5") or raw.get("server_md5") or ""),
    }


def list_files(album_id="", tid=""):
    params = {"need_thumbnail": "1", "need_filter_hidden": "0", "limit": "1000"}
    if album_id:
        params.update({"album_id": album_id, "tid": tid, "need_amount": "1"})
        endpoint = "album/v1/listfile"
    else:
        endpoint = "file/v1/list"
    items, seen_ids, seen_cursors = [], set(), set()
    cursor = ""
    for _ in range(500):
        params["cursor"] = cursor
        data = api(endpoint, params)
        if data.get("errno"):
            raise RuntimeError(f"列目录失败：errno={data.get('errno')} {data.get('error_msg', '')}")
        chunk = data.get("list") or []
        for raw in chunk:
            item = parse_item(raw)
            if item["fsid"] and item["fsid"] not in seen_ids:
                seen_ids.add(item["fsid"])
                items.append(item)
        cursor = str(data.get("cursor") or "")
        if not cursor or cursor in seen_cursors or not chunk:
            break
        seen_cursors.add(cursor)
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items


def list_albums():
    albums, seen_ids, seen_cursors = [], set(), set()
    cursor = ""
    for _ in range(200):
        data = api("album/v1/list", {"need_amount": "1", "limit": "100", "cursor": cursor})
        if data.get("errno"):
            raise RuntimeError(f"读取相册失败：errno={data.get('errno')}")
        for raw in data.get("list") or []:
            album_id = str(raw.get("album_id") or "")
            if album_id and album_id not in seen_ids:
                seen_ids.add(album_id)
                albums.append({
                    "id": album_id,
                    "tid": str(raw.get("tid") or ""),
                    "title": raw.get("title") or "未命名",
                    "count": int(raw.get("amount") or 0),
                    "cover": thumb_of(raw),
                })
        cursor = str(data.get("cursor") or "")
        if not cursor or cursor in seen_cursors:
            break
        seen_cursors.add(cursor)
    return albums


def album_create(title):
    title = (title or "").strip()
    if not title or len(title) > 50:
        raise RuntimeError("分类名需要 1-50 个字")
    tid = f"3{int(time.time())}{random.randint(0, 999999):06d}"
    data = api_post("album/v1/create", {"title": title, "source": 0, "tid": tid})
    if data.get("errno"):
        raise RuntimeError(f"新建失败：errno={data.get('errno')} {data.get('error_msg') or ''}".strip())
    album_id = str(data.get("album_id") or "")
    if not album_id:
        raise RuntimeError("新建失败：接口没有返回相册 id")
    return {"id": album_id, "tid": tid, "title": title, "count": 0, "cover": ""}


def search_files(keyword, album_id="", tid="", limit=500, offset=0):
    keyword = (keyword or "").strip().lower()
    if not keyword:
        return [], 0
    items = cached_files(album_id, tid)
    hits = [x for x in items if keyword in str(x.get("name") or "").lower()]
    return hits[offset:offset + limit], len(hits)


def dir_size(path):
    total = 0
    if not path.exists():
        return 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def cache_info():
    listings = 0
    for item in CACHE_DIR.glob("*.json"):
        try:
            listings += item.stat().st_size
        except OSError:
            pass
    free = shutil.disk_usage(HERE).free
    return {
        "listings_mb": round(listings / 1048576, 1),
        "thumbs_mb": round(dir_size(THUMB_DIR) / 1048576, 1),
        "tmp_mb": round(dir_size(TMP_DIR) / 1048576, 1),
        "free_gb": round(free / 1073741824, 2),
    }


def clear_cache(what):
    freed = 0
    folders = []
    if what in ("thumbs", "all"):
        folders.append(THUMB_DIR)
    if what in ("tmp", "all"):
        folders.append(TMP_DIR)
    for folder in folders:
        if not folder.exists():
            continue
        for item in folder.glob("*"):
            if item.is_file():
                try:
                    freed += item.stat().st_size
                    item.unlink()
                except OSError:
                    pass
    if what in ("listings", "all"):
        with LOCK:
            CACHE.clear()
        for item in CACHE_DIR.glob("*.json"):
            try:
                freed += item.stat().st_size
                item.unlink()
            except OSError:
                pass
    return freed


DISK_TTL = 7 * 86400


def first_ids(album_id="", tid="", count=3):
    params = {"need_thumbnail": "0", "need_filter_hidden": "0", "limit": "1000", "cursor": ""}
    if album_id:
        params.update({"album_id": album_id, "tid": tid, "need_amount": "1"})
        endpoint = "album/v1/listfile"
    else:
        endpoint = "file/v1/list"
    data = api(endpoint, params)
    if data.get("errno"):
        raise RuntimeError("检查更新失败")
    ids = []
    for raw in data.get("list") or []:
        fsid = str(raw.get("fsid") or raw.get("fs_id") or "")
        if fsid:
            ids.append(fsid)
            if len(ids) >= count:
                break
    return ids


def save_cache(key, ts, items):
    with LOCK:
        CACHE[key] = (ts, items)
    disk = CACHE_DIR / (hashlib.sha1(f"{key[0]}|{key[1]}".encode()).hexdigest() + ".json")
    try:
        CACHE_DIR.mkdir(exist_ok=True)
        disk.write_text(json.dumps({"ts": ts, "items": items}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def cached_files(album_id="", tid="", ttl=900, force=False):
    key = (album_id, tid)
    now = time.time()
    with LOCK:
        hit = CACHE.get(key)
    disk = CACHE_DIR / (hashlib.sha1(f"{album_id}|{tid}".encode()).hexdigest() + ".json")
    if hit is None and disk.exists():
        try:
            saved = json.loads(disk.read_text(encoding="utf-8"))
            hit = (saved.get("ts", 0), saved["items"])
            with LOCK:
                CACHE[key] = hit
        except (ValueError, KeyError, OSError):
            hit = None
    if hit and not force and now - hit[0] < DISK_TTL:
        return hit[1]
    if force and hit:
        try:
            head = {x.get("fsid") for x in hit[1][:3]}
            if head and set(first_ids(album_id, tid, len(head))) == head:
                save_cache(key, now, hit[1])
                return hit[1]
        except Exception:
            pass
    items = list_files(album_id, tid)
    save_cache(key, now, items)
    return items


def invalidate_cache():
    with LOCK:
        CACHE.clear()
    if CACHE_DIR.exists():
        for path in CACHE_DIR.glob("*.json"):
            try:
                path.unlink()
            except OSError:
                pass


def cache_prepend(item, album_id="", tid=""):
    if not item.get("fsid"):
        return
    key = (album_id, tid)
    disk = CACHE_DIR / (hashlib.sha1(f"{album_id}|{tid}".encode()).hexdigest() + ".json")
    with LOCK:
        hit = CACHE.get(key)
        if not hit and disk.exists():
            try:
                saved = json.loads(disk.read_text(encoding="utf-8"))
                hit = (saved.get("ts", 0), saved.get("items") or [])
                CACHE[key] = hit
            except (ValueError, OSError):
                hit = None
        if not hit:
            return
        ts, items = hit
        merged = [item] + [x for x in items if x.get("fsid") != item["fsid"]]
        CACHE[key] = (ts, merged)
    try:
        disk.write_text(json.dumps({"ts": ts, "items": merged}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def cache_remove(fsid):
    with LOCK:
        snapshot = list(CACHE.items())
        for key, (ts, items) in snapshot:
            CACHE[key] = (ts, [x for x in items if x.get("fsid") != fsid])
    for key, (ts, items) in snapshot:
        disk = CACHE_DIR / (hashlib.sha1(f"{key[0]}|{key[1]}".encode()).hexdigest() + ".json")
        try:
            if disk.exists():
                disk.write_text(json.dumps({"ts": ts, "items": items}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


THUMB_REFRESH = {}
THUMB_LOCK = threading.Lock()


def schedule_thumb_refresh(album_id="", tid="", delay=90, tries=2):
    """一刻相册的封面是上传后异步生成的；过一会儿重读列表，把缩略图补进缓存。"""
    key = (album_id, tid)
    with THUMB_LOCK:
        if key in THUMB_REFRESH:
            return
        timer = threading.Timer(delay, _thumb_refresh, args=(album_id, tid, tries))
        timer.daemon = True
        THUMB_REFRESH[key] = timer
        timer.start()


def _thumb_refresh(album_id, tid, tries):
    missing = 0
    try:
        items = list_files(album_id, tid)
        missing = sum(1 for x in items if x.get("kind") == "video" and not x.get("thumb"))
        # 封面还没齐就把缓存标成 5 分钟后过期，下次浏览会再读一遍
        ts = time.time() - (DISK_TTL - 300 if missing else 0)
        save_cache((album_id, tid), ts, items)
    except Exception:  # noqa: BLE001
        missing = 1
    with THUMB_LOCK:
        THUMB_REFRESH.pop((album_id, tid), None)
    if missing and tries > 1:
        schedule_thumb_refresh(album_id, tid, delay=180, tries=tries - 1)


def add_to_album(album_id, tid, fsid):
    """把已上传的文件加进相册。list 里的 fsid 必须是数字，不能带引号。"""
    if not album_id or not fsid:
        return
    try:
        fid = int(fsid)
    except (TypeError, ValueError):
        raise RuntimeError(f"fsid 不合法：{fsid}")
    data = api("album/v1/addfile", {
        "album_id": album_id,
        "tid": tid,
        "list": '[{"fsid":%d}]' % fid,
    })
    if data.get("errno"):
        raise RuntimeError(
            f"加入相册失败：errno={data.get('errno')} {data.get('error_msg', '')}"
        )


def delete_file(fsid):
    for value in (f"[{fsid}]", json.dumps([fsid]), fsid):
        data = api("file/v1/delete", {"fsid_list": value})
        if not data.get("errno"):
            cache_remove(fsid)
            return True
        last = data
    raise RuntimeError(f"删除失败：errno={last.get('errno')} {last.get('error_msg', '')}")


def md5_file(path):
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def set_job(job_id, **fields):
    with LOCK:
        JOBS[job_id].update(fields)


def upload_worker(job_id, path, album_id="", tid="", upload_name=None,
                  remove_after=False, always_remove=False):
    ok = False
    try:
        path = Path(path)
        if not path.is_file():
            raise RuntimeError(f"找不到文件：{path}")
        name = upload_name or path.name
        size = path.stat().st_size
        set_job(job_id, state="hashing", total=size, done=0, message="计算哈希")
        content_md5 = md5_file(path)
        with open(path, "rb") as handle:
            slice_md5 = hashlib.md5(handle.read(256 * 1024)).hexdigest()
        blocks = []
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(PART_SIZE)
                if not chunk:
                    break
                blocks.append(hashlib.md5(chunk).hexdigest())
        form = {
            "autoinit": "1",
            "isdir": "0",
            "rtype": "1",
            "ctype": "11",
            "path": "/" + name,
            "size": str(size),
            "slice-md5": slice_md5,
            "content-md5": content_md5,
            "block_list": json.dumps(blocks),
        }
        if album_id:
            form.update({"album_id": album_id, "tid": tid})
        set_job(job_id, state="precreate", message="向云端预创建")
        ticket = api("file/v1/precreate", form=form, timeout=120)
        if ticket.get("errno"):
            raise RuntimeError(f"预创建失败：errno={ticket.get('errno')} {ticket.get('error_msg', '')}")
        return_type = int(ticket.get("return_type") or 0)
        upload_path = ticket.get("path") or ("/" + name)
        if return_type in (2, 3) and ticket.get("data"):
            item = parse_item(ticket["data"])
            if album_id:
                add_to_album(album_id, tid, item.get("fsid"))
            cache_prepend(item, "", "")
            if album_id:
                cache_prepend(item, album_id, tid)
            ok = True
            set_job(job_id, state="done", done=size, result=item, message="秒传完成")
            notify_workbench({
                "action": "upload", "fsid": item.get("fsid"), "name": item.get("name") or name,
                "md5": item.get("md5") or content_md5, "size": size, "mtime": item.get("mtime") or 0,
                "album": album_id, "tid": tid,
            })
            schedule_thumb_refresh("", "")
            if album_id:
                schedule_thumb_refresh(album_id, tid)
            return
        upload_id = ticket.get("uploadid")
        if return_type != 1 or not upload_id:
            raise RuntimeError(f"未知的预创建返回：return_type={return_type}")
        missing = sorted(int(x) for x in (ticket.get("block_list") or []))
        if not missing:
            missing = list(range(len(blocks)))
        for number, part in enumerate(missing, start=1):
            offset = part * PART_SIZE
            with open(path, "rb") as handle:
                handle.seek(offset)
                chunk = handle.read(PART_SIZE)
            digest = hashlib.md5(chunk).hexdigest()
            if digest != blocks[part]:
                raise RuntimeError("分片哈希与本地不一致，文件可能在计算后被修改")
            last = None
            for attempt in range(5):
                try:
                    response = requests.post(
                        UPLOAD_URL,
                        params={
                            "method": "upload",
                            "path": upload_path,
                            "partseq": str(part),
                            "uploadid": upload_id,
                            "app_id": "16051585",
                        },
                        headers={"Cookie": "BDUSS=" + SESSION["bduss"], "User-Agent": UA},
                        files={"file": (name, chunk, "application/octet-stream")},
                        timeout=300,
                    )
                    result = response.json()
                    if str(result.get("md5", "")).lower() == digest:
                        last = None
                        break
                    last = f"分片 {part} 返回的 md5 不匹配"
                except Exception as error:
                    last = str(error)
                time.sleep(2 * (attempt + 1))
            if last:
                raise RuntimeError(f"分片 {part} 上传失败：{last}")
            set_job(job_id, state="uploading", done=min(size, offset + len(chunk)),
                    message=f"上传分片 {number}/{len(missing)}（第 {part + 1}/{len(blocks)} 片）")
        set_job(job_id, state="create", message="提交合并")
        form["path"] = upload_path
        form["uploadid"] = upload_id
        created = api("file/v1/create", form=form, timeout=180)
        if created.get("errno"):
            raise RuntimeError(f"合并失败：errno={created.get('errno')} {created.get('error_msg', '')}")
        item = parse_item(created.get("data") or {})
        if album_id:
            add_to_album(album_id, tid, item.get("fsid"))
        cache_prepend(item, "", "")
        if album_id:
            cache_prepend(item, album_id, tid)
        ok = True
        set_job(job_id, state="done", done=size, result=item, message="上传完成")
        notify_workbench({
            "action": "upload", "fsid": item.get("fsid"), "name": item.get("name") or name,
            "md5": item.get("md5") or content_md5, "size": size, "mtime": item.get("mtime") or 0,
            "album": album_id, "tid": tid,
        })
        schedule_thumb_refresh("", "")
        if album_id:
            schedule_thumb_refresh(album_id, tid)
    except Exception as error:
        set_job(job_id, state="error", message=str(error))
    finally:
        if remove_after and (always_remove or ok):
            try:
                Path(path).unlink()
            except OSError:
                pass


def dlink_of(fsid):
    data = api("file/v2/download", {"fsid": fsid})
    if data.get("errno"):
        raise RuntimeError(f"获取下载链接失败：errno={data.get('errno')} {data.get('error_msg', '')}")
    link = data.get("dlink")
    if not link:
        raise RuntimeError("下载链接为空")
    return link


def refresh_worker(job_id, album_id, tid):
    try:
        set_job(job_id, state="running", message="正在重新读取目录")
        items = list_files(album_id, tid)
        save_cache((album_id, tid), time.time(), items)
        set_job(job_id, state="done", total=len(items), done=len(items),
                message=f"共 {len(items)} 个文件")
    except Exception as error:
        set_job(job_id, state="error", message=str(error))


class Handler(BaseHTTPRequestHandler):
    server_version = "YikeDrive/0.1"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, message, status=400):
        self.send_json({"ok": False, "error": str(message)}, status)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        try:
            if parsed.path in ("/", "/index.html"):
                body = INDEX.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store, max-age=0")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == "/api/status":
                return self.send_json({"ok": True, "logged_in": bool(SESSION["cookie"]), "uk": SESSION["uk"]})
            if parsed.path == "/api/albums":
                return self.send_json({"ok": True, "albums": list_albums()})
            if parsed.path == "/api/files":
                items = cached_files(query.get("album", ""), query.get("tid", ""),
                                     force=query.get("force") == "1")
                offset = max(0, int(query.get("offset") or 0))
                limit = min(500, max(1, int(query.get("limit") or 200)))
                page = items[offset:offset + limit]
                return self.send_json({
                    "ok": True,
                    "files": page,
                    "total": len(items),
                    "offset": offset,
                    "has_more": offset + limit < len(items),
                })
            if parsed.path == "/api/search":
                offset = max(0, int(query.get("offset") or 0))
                limit = min(500, max(1, int(query.get("limit") or 500)))
                files, total = search_files(query.get("q", ""), query.get("album", ""),
                                            query.get("tid", ""), limit=limit, offset=offset)
                return self.send_json({"ok": True, "files": files, "total": total,
                                       "keyword": query.get("q", ""),
                                       "has_more": offset + limit < total})
            if parsed.path == "/api/thumb":
                return self.proxy_thumb(unquote(query.get("u", "")))
            if parsed.path == "/api/download":
                return self.stream_download(query.get("fsid", ""), query.get("name", ""))
            if parsed.path == "/api/stream":
                return self.stream_media(query.get("fsid", ""))
            if parsed.path == "/api/delete":
                return self.handle_delete(query.get("fsid", ""))
            if parsed.path == "/api/job":
                with LOCK:
                    job = dict(JOBS.get(query.get("id", "")) or {})
                return self.send_json({"ok": bool(job), "job": job})
            if parsed.path == "/api/cache":
                return self.send_json({"ok": True, **cache_info()})
            self.send_error(404)
        except Exception as error:
            try:
                self.send_error_json(error, 500)
            except OSError:
                pass

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if parsed.path == "/api/upload_file":
                return self.receive_file(length)
            raw = self.rfile.read(length) if length else b"{}"
            if parsed.path == "/api/login":
                payload = json.loads(raw.decode("utf-8"))
                return self.send_json({"ok": True, **do_login(payload.get("cookie", ""))})
            if parsed.path == "/api/album_create":
                payload = json.loads(raw.decode("utf-8"))
                return self.send_json({"ok": True, "album": album_create(payload.get("title", ""))})
            if parsed.path == "/api/refresh":
                payload = json.loads(raw.decode("utf-8"))
                job_id = uuid.uuid4().hex[:12]
                with LOCK:
                    JOBS[job_id] = {"state": "queued", "total": 0, "done": 0, "message": "排队中"}
                threading.Thread(
                    target=refresh_worker,
                    daemon=True,
                    args=(job_id, payload.get("album", ""), payload.get("tid", "")),
                ).start()
                return self.send_json({"ok": True, "id": job_id})
            if parsed.path == "/api/cache_clear":
                payload = json.loads(raw.decode("utf-8"))
                what = payload.get("what") or "all"
                freed = clear_cache(what)
                return self.send_json({"ok": True, "freed_mb": round(freed / 1048576, 1),
                                       "what": what, **cache_info()})
            if parsed.path == "/api/upload":
                payload = json.loads(raw.decode("utf-8"))
                job_id = uuid.uuid4().hex[:12]
                with LOCK:
                    JOBS[job_id] = {"state": "queued", "total": 0, "done": 0, "message": "排队中"}
                threading.Thread(
                    target=upload_worker,
                    daemon=True,
                    args=(job_id, payload.get("path", ""), payload.get("album", ""), payload.get("tid", "")),
                ).start()
                return self.send_json({"ok": True, "id": job_id})
            self.send_error(404)
        except Exception as error:
            try:
                self.send_error_json(error, 500)
            except OSError:
                pass

    def receive_file(self, length):
        query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        raw_name = unquote(self.headers.get("X-Filename") or "upload.bin")
        name = raw_name.replace("\\", "/").rsplit("/", 1)[-1].strip() or "upload.bin"
        if length <= 0:
            raise RuntimeError("空文件")
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        temp = TMP_DIR / (uuid.uuid4().hex + (Path(name).suffix or ".bin"))
        remaining = length
        with open(temp, "wb") as handle:
            while remaining > 0:
                block = self.rfile.read(min(1024 * 1024, remaining))
                if not block:
                    break
                handle.write(block)
                remaining -= len(block)
        if remaining > 0:
            temp.unlink(missing_ok=True)
            raise RuntimeError("接收文件不完整")
        job_id = uuid.uuid4().hex[:12]
        with LOCK:
            JOBS[job_id] = {"state": "queued", "total": length, "done": 0, "message": "排队中"}
        threading.Thread(
            target=upload_worker,
            daemon=True,
            args=(job_id, str(temp), query.get("album", ""), query.get("tid", ""), name, True, True),
        ).start()
        return self.send_json({"ok": True, "id": job_id})

    def proxy_thumb(self, url):
        if not url.startswith("http"):
            raise RuntimeError("缩略图地址无效")
        key = hashlib.sha1(url.encode()).hexdigest()
        cached = THUMB_DIR / (key + ".bin")
        meta = THUMB_DIR / (key + ".type")
        if cached.exists() and meta.exists():
            body = cached.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", meta.read_text(encoding="utf-8").strip() or "image/jpeg")
            self.send_header("Cache-Control", "max-age=604800")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            return
        upstream = None
        for attempt in range(2):
            upstream = requests.get(url, headers={"Referer": WEB_ROOT, "Cookie": SESSION["cookie"]}, timeout=60)
            if "image" in (upstream.headers.get("Content-Type") or ""):
                break
            if b"31142" in upstream.content[:200]:
                time.sleep(0.6)
                continue
            break
        if "image" not in (upstream.headers.get("Content-Type") or ""):
            self.send_response(503)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            try:
                self.wfile.write(b"thumbnail pending")
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            return
        body = upstream.content
        content_type = upstream.headers.get("Content-Type", "image/jpeg")
        try:
            THUMB_DIR.mkdir(parents=True, exist_ok=True)
            tmp = THUMB_DIR / (key + ".tmp")
            tmp.write_bytes(body)
            tmp.replace(cached)
            meta.write_text(content_type, encoding="utf-8")
        except OSError:
            pass
        self.send_response(upstream.status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "max-age=604800")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def stream_download(self, fsid, name):
        if not fsid:
            raise RuntimeError("缺少 fsid")
        link = dlink_of(fsid)
        upstream = requests.get(link, headers={"Referer": WEB_ROOT}, stream=True, timeout=120)
        if upstream.status_code >= 400:
            raise RuntimeError(f"下载失败：HTTP {upstream.status_code}，可能需要会员或文件已超限")
        total = int(upstream.headers.get("Content-Length") or 0)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        if total:
            self.send_header("Content-Length", str(total))
        if name:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
        self.end_headers()
        try:
            for block in upstream.iter_content(1024 * 1024):
                if block:
                    self.wfile.write(block)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def stream_media(self, fsid):
        if not fsid:
            raise RuntimeError("缺少 fsid")
        link = dlink_of(fsid)
        headers = {"Referer": WEB_ROOT}
        want_range = self.headers.get("Range")
        if want_range:
            headers["Range"] = want_range
        upstream = requests.get(link, headers=headers, stream=True, timeout=60)
        if upstream.status_code >= 400:
            upstream.close()
            raise RuntimeError(f"读取失败：HTTP {upstream.status_code}")
        status = 206 if upstream.status_code == 206 else 200
        self.send_response(status)
        self.send_header("Content-Type", upstream.headers.get("Content-Type") or "application/octet-stream")
        for key in ("Content-Length", "Content-Range"):
            value = upstream.headers.get(key)
            if value:
                self.send_header(key, value)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=3600")
        self.end_headers()
        try:
            for block in upstream.iter_content(256 * 1024):
                if block:
                    self.wfile.write(block)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            upstream.close()

    def handle_delete(self, fsid):
        if not fsid:
            raise RuntimeError("缺少 fsid")
        delete_file(fsid)
        notify_workbench({"action": "delete", "fsid": str(fsid)})
        return self.send_json({"ok": True})


def main():
    load_state()
    port = _port()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"一刻网盘已启动： http://127.0.0.1:{port}")
    if SESSION["cookie"]:
        print(f"已载入会话（uk={SESSION['uk'] or '未知'}）")
    server.serve_forever()


def _port() -> int:
    import os
    try:
        return int(os.environ.get("YIKE_PORT") or 8777)
    except ValueError:
        return 8777


def start_background(port: int | None = None) -> dict:
    """给 sermon-video 工作台用：后台线程起服务。端口被占用（已在跑）则不重复启动。"""
    import socket

    port = port or _port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return {"port": port, "started": False, "reason": "端口已在运行"}

    load_state()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as exc:
        return {"port": port, "started": False, "reason": str(exc)}

    threading.Thread(target=server.serve_forever, daemon=True).start()
    return {"port": port, "started": True, "logged_in": bool(SESSION["cookie"])}


if __name__ == "__main__":
    main()

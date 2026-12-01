#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sermon-studio 本地界面服务。

只用 Python 标准库，不装任何新依赖。
所有重活都是调用 studio.py 的子命令，输出实时回传到网页。

启动：双击项目根目录的 启动.bat，或 python app/server.py
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
EPISODES = ROOT / "episodes"
OUT = ROOT / "out"

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
MAX_LINES = 1500


# ------------------------------------------------------------------ 任务


def start_job(action: str, name: str | None = None, where: str | None = None,
              frame: int | None = None) -> str:
    jid = uuid.uuid4().hex[:8]
    with JOBS_LOCK:
        JOBS[jid] = {"status": "running", "lines": [], "started": time.time(),
                     "action": action, "name": name or ""}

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
            with JOBS_LOCK:
                JOBS[jid]["lines"].append(f"[启动失败] {exc}")
                JOBS[jid]["status"] = "failed"
            return

        assert proc.stdout is not None
        for line in proc.stdout:
            with JOBS_LOCK:
                buf = JOBS[jid]["lines"]
                buf.append(line.rstrip())
                if len(buf) > MAX_LINES:
                    del buf[: len(buf) - MAX_LINES]
        proc.wait()
        with JOBS_LOCK:
            JOBS[jid]["status"] = "done" if proc.returncode == 0 else "failed"
            JOBS[jid]["finished"] = time.time()

    threading.Thread(target=worker, daemon=True).start()
    return jid


# ------------------------------------------------------------------ 数据


def episodes() -> list[dict]:
    items = []
    for p in sorted(EPISODES.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            scenes = data.get("scenes", [])
            if not scenes and ("text" in data or "reference" in data):
                items.append({"name": p.stem, "title": "（旧格式单页）" + p.stem,
                              "scenes": 0, "seconds": 0})
                continue
            title = next(
                (s.get("title") for s in scenes if s.get("kind") == "title"), ""
            ) or p.stem
            frames = sum(int(s.get("durationInFrames", 0)) for s in scenes)
            items.append({
                "name": p.stem,
                "title": title,
                "scenes": len(scenes),
                "seconds": round(max(0, frames - max(0, len(scenes) - 1) * 14) / 30, 1),
            })
        except Exception as exc:  # noqa: BLE001
            items.append({"name": p.stem, "title": f"(解析失败: {exc})",
                          "scenes": 0, "seconds": 0})
    return items


def videos() -> list[dict]:
    out = []
    for p in sorted(OUT.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        out.append({
            "name": p.name,
            "size_mb": round(st.st_size / 1e6, 1),
            "mtime": time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime)),
        })
    return out


def safe_name(name: str) -> str:
    name = unquote(name)
    if not re.fullmatch(r"[0-9A-Za-z_\-一-龥]+", name):
        raise ValueError("非法名称")
    return name


# ------------------------------------------------------------------ HTTP


class Handler(BaseHTTPRequestHandler):
    server_version = "SermonStudio/1.0"

    def log_message(self, fmt, *args):  # 安静点
        pass

    # ---------- 工具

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
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self._json({"error": "not found"}, 404)
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".png": "image/png",
            ".mp4": "video/mp4",
            ".json": "application/json; charset=utf-8",
        }.get(path.suffix, "application/octet-stream")
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    # ---------- GET

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                return self._file(STATIC / "index.html")
            if path.startswith("/static/"):
                rel = safe_asset(path[len("/static/"):])
                return self._file(STATIC / rel)
            if path.startswith("/files/"):
                rel = safe_asset(path[len("/files/"):], allow_dirs=False)
                return self._file(OUT / rel)
            if path == "/api/episodes":
                return self._json(episodes())
            if path.startswith("/api/episode/"):
                name = safe_name(path[len("/api/episode/"):])
                p = EPISODES / f"{name}.json"
                if not p.exists():
                    return self._json({"error": "不存在"}, 404)
                return self._json(json.loads(p.read_text(encoding="utf-8")))
            if path.startswith("/api/job/"):
                jid = path[len("/api/job/"):]
                with JOBS_LOCK:
                    job = JOBS.get(jid)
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

            if path == "/api/job":
                action = body.get("action", "")
                if action not in ("fetch", "gen", "render", "all", "status", "preview"):
                    return self._json({"error": "未知操作"}, 400)
                jid = start_job(
                    action,
                    body.get("name") or None,
                    body.get("where"),
                    body.get("frame"),
                )
                return self._json({"job": jid})

            if path.startswith("/api/open/"):
                # 打开成片所在文件夹
                if os.name == "nt":
                    os.startfile(str(OUT))  # type: ignore[attr-defined]
                return self._json({"ok": True})

            return self._json({"error": "not found"}, 404)
        except Exception as exc:  # noqa: BLE001
            return self._json({"error": str(exc)}, 500)


def safe_asset(rel: str, allow_dirs: bool = True) -> str:
    rel = unquote(rel)
    if ".." in rel or rel.startswith("/") or rel.startswith("\\"):
        raise ValueError("非法路径")
    return rel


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

    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"\n  sermon-studio 已启动：{url}")
    print("  关闭这个窗口即可停止。\n")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()

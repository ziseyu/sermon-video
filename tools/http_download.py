#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
带断点续传的媒体下载器（三个素材源共用）。

为什么不用 urllib 直接读完：
    这台机器的系统代理经常在大约 2MB 处把连接掐断。urllib 有时不抛异常，
    只返回半截数据，于是下载「成功」了，文件其实播放不了（ffmpeg 报
    Invalid NAL unit size / partial file）。

做法：
    · 边下边记到 <文件>.part
    · 断了就拿已有的字节数发 Range 请求续传
    · 用 Content-Length / Content-Range 核对总大小，没拿满就继续，
      拿满才 rename 成正式文件；始终拿不满就抛 DownloadError
    · 服务器不认 Range（返回 200）时从头再来，不会把半截文件当成功
"""

from __future__ import annotations

import http.client
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = "sermon-video-fetcher/1.0"
CHUNK = 1 << 16


class DownloadError(RuntimeError):
    pass


class _Short(Exception):
    """读到连接结束，但没到 Content-Length 声明的长度。"""


def _total_of(resp, offset: int) -> int | None:
    """从响应头算出文件总字节数；算不出就返回 None。"""
    content_range = resp.headers.get("Content-Range")
    if content_range and "/" in content_range:
        tail = content_range.rsplit("/", 1)[1].strip()
        if tail.isdigit():
            return int(tail)
    length = resp.headers.get("Content-Length")
    if length and length.isdigit():
        return offset + int(length)
    return None


def fetch(
    opener,
    url: str,
    dest: Path,
    *,
    headers: dict | None = None,
    retries: int = 8,
    timeout: int = 120,
) -> int:
    """下载 url 到 dest，返回字节数；不完整则抛 DownloadError。"""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if opener is None:
        opener = urllib.request.build_opener()
    part = dest.with_suffix(dest.suffix + ".part")
    expected: int | None = None
    failures = 0
    last_size = part.stat().st_size if part.exists() else 0
    last_error: Exception | None = None

    while True:
        offset = part.stat().st_size if part.exists() else 0
        req_headers = {"User-Agent": UA}
        req_headers.update(headers or {})
        if offset:
            req_headers["Range"] = f"bytes={offset}-"
        req = urllib.request.Request(url, headers=req_headers)
        try:
            with opener.open(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if offset and status != 206:
                    # 服务器忽略了 Range，只能从头来
                    offset = 0
                total = _total_of(resp, offset)
                if total:
                    expected = total
                mode = "ab" if offset else "wb"
                with open(part, mode) as handle:
                    while True:
                        data = resp.read(CHUNK)
                        if not data:
                            break
                        handle.write(data)
            size = part.stat().st_size
            if expected is not None and size < expected:
                raise _Short(f"{size} < {expected}")
            if expected is None and size < 1024:
                raise _Short(f"只有 {size} 字节，且服务器没给总大小")
            part.replace(dest)
            return dest.stat().st_size
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and expected and part.exists() and part.stat().st_size >= expected:
                part.replace(dest)
                return dest.stat().st_size
            failures += 1
            last_error = exc
        except (urllib.error.URLError, TimeoutError, ConnectionError,
                http.client.HTTPException, OSError, _Short) as exc:
            failures += 1
            last_error = exc

        size = part.stat().st_size if part.exists() else 0
        if size > last_size:
            # 这一轮有进展，别急着判死刑
            last_size = size
            failures = 0
        if failures >= retries:
            raise DownloadError(
                f"下载失败：已拿到 {size} 字节，连接反复中断（{last_error}）"
            )
        time.sleep(min(0.5 + 1.5 * failures, 10))

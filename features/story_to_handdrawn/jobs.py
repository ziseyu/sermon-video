"""Small in-process job runner for image generation and Remotion renders."""

from __future__ import annotations

import threading
import time
import traceback
import uuid
from collections.abc import Callable
from typing import Any

MAX_LINES = 2000


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start(
        self,
        action: str,
        name: str,
        worker: Callable[[Callable[[str], None]], None],
    ) -> str:
        job_id = uuid.uuid4().hex[:10]
        with self._lock:
            self._jobs[job_id] = {
                "id": job_id,
                "action": action,
                "name": name,
                "status": "running",
                "lines": [],
                "started": time.time(),
            }

        def log(message: str) -> None:
            line = str(message).rstrip()
            if not line:
                return
            with self._lock:
                lines = self._jobs[job_id]["lines"]
                lines.append(line)
                if len(lines) > MAX_LINES:
                    del lines[: len(lines) - MAX_LINES]

        def run() -> None:
            ok = False
            try:
                log(f"[开始] {action} · {name}")
                worker(log)
                ok = True
                log("[完成]")
            except Exception as exc:  # noqa: BLE001
                log(f"[错误] {exc}")
                traceback.print_exc()
            finally:
                with self._lock:
                    self._jobs[job_id]["status"] = "done" if ok else "failed"
                    self._jobs[job_id]["finished"] = time.time()

        threading.Thread(target=run, daemon=True).start()
        return job_id

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None


JOBS = JobManager()

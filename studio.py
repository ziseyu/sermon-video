#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sermon-studio —— 圣经讲道视频的统一入口。

它不是新功能，只是把已经验证过的几段串起来：

    studio.py new      生成一期 episode JSON 骨架
    studio.py fetch    拉 Pixabay / Coverr 素材并转码
    studio.py gen      Kaggle 出图
    studio.py render   渲染（默认交给 GitHub Actions）
    studio.py status   看渲染任务 / Kaggle 状态
    studio.py all      fetch + render 一条龙

本地只负责调样式（npm run dev），重活都在云端。

用法示例：
    python studio.py new matthew5 --title "虚心的人有福了" --ref "马太福音 5:1-12"
    python studio.py fetch matthew5
    python studio.py render matthew5
    python studio.py render matthew5 --where local
    python studio.py status
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EPISODES = ROOT / "episodes"
OUT = ROOT / "out"
TOKEN_FILE = ROOT / "gh_token.txt"

GH_REPO = "ziseyu/sermon-video"
GH_WORKFLOW = "render.yml"
KAGGLE_KERNEL = "selieyi/sermon-imagegen"
DEFAULT_PROXY = "http://127.0.0.1:10808"

RENDER_TIMEOUT_MIN = 60
KAGGLE_TIMEOUT_MIN = 60


# ------------------------------------------------------------------ 基础工具


def build_env(proxy: bool = True) -> dict[str, str]:
    env = os.environ.copy()
    if proxy:
        p = os.environ.get("STUDIO_PROXY", DEFAULT_PROXY)
        env["HTTPS_PROXY"] = p
        env["HTTP_PROXY"] = p
    if TOKEN_FILE.exists():
        env["GH_TOKEN"] = TOKEN_FILE.read_text(encoding="utf-8").strip()
    env["PYTHONUTF8"] = "1"
    return env


def which(name: str) -> str:
    for cand in (name, name + ".cmd", name + ".exe"):
        path = shutil.which(cand)
        if path:
            return path
    die(f"找不到命令：{name}")


def die(msg: str) -> None:
    print(f"\n[ERR] {msg}", file=sys.stderr)
    sys.exit(1)


def _prepare(cmd: list[str]) -> list[str]:
    """Windows 下 .cmd/.bat 不能直接 CreateProcess，要过一层 cmd /c。"""
    if os.name == "nt" and cmd and cmd[0].lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c"] + cmd
    return cmd


def _redact(text: str) -> str:
    """命令回显里不能出现 token。"""
    return re.sub(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", "***", text)


def run(cmd: list[str], *, proxy: bool = True, check: bool = True) -> subprocess.CompletedProcess:
    cmd = _prepare(cmd)
    print("  $ " + _redact(" ".join(cmd)), flush=True)
    proc = subprocess.run(cmd, cwd=ROOT, env=build_env(proxy), text=True)
    if check and proc.returncode != 0:
        die(f"命令失败（exit {proc.returncode}）：{' '.join(cmd)}")
    return proc


def capture(cmd: list[str], *, proxy: bool = True) -> str:
    cmd = _prepare(cmd)
    proc = subprocess.run(
        cmd, cwd=ROOT, env=build_env(proxy), text=True, capture_output=True
    )
    if proc.returncode != 0:
        die(f"命令失败：{' '.join(cmd)}\n{(proc.stderr or '').strip()}")
    return proc.stdout.strip()


def slugify(text: str) -> str:
    s = re.sub(r"[^0-9a-zA-Z一-龥]+", "-", text).strip("-").lower()
    return s or "episode"


def episode_path(name: str) -> Path:
    p = Path(name)
    if p.suffix == ".json":
        p = EPISODES / p.name if p.parent == Path(".") else p
    else:
        p = EPISODES / f"{name}.json"
    if not p.exists():
        die(f"找不到 episode：{p}")
    return p


# ------------------------------------------------------------------ 子命令


def cmd_new(args: argparse.Namespace) -> None:
    name = slugify(args.name)
    dest = EPISODES / f"{name}.json"
    if dest.exists() and not args.force:
        die(f"已存在：{dest}（加 --force 覆盖）")

    data = {
        "scenes": [
            {
                "kind": "title",
                "title": args.title or "标题占位",
                "subtitle": args.ref or "",
                "durationInFrames": 90,
                "background": {"kind": "video", "query": "clouds sky"},
            },
            {
                "kind": "verse",
                "reference": args.ref or "马太福音 5:3",
                "text": "第一行经文\n第二行经文",
                "durationInFrames": 180,
                "background": {"kind": "video", "query": "sunlight rays"},
            },
        ]
    }
    EPISODES.mkdir(exist_ok=True)
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[OK] 已生成 {dest}")
    print("  1) 编辑 scenes：改经文、时长，把 query 改成你想要的画面关键词")
    print("     （text 里每行就是一行字，不用写 \\n）")
    print(f"  2) python studio.py fetch {name}")
    print(f"  3) python studio.py render {name}")


def cmd_fetch(args: argparse.Namespace) -> None:
    ep = episode_path(args.episode)
    source = getattr(args, "source", "pixabay")
    # 每个源单独跑，一个源缺 key / 被墙不影响其他源
    fetchers = [
        ("pixabay", "fetch_pixabay.py", "Pixabay"),
        ("coverr", "fetch_coverr.py", "Coverr"),
        ("pexels", "fetch_pexels.py", "Pexels"),
    ]
    if source == "both":
        selected = [f for f in fetchers if f[0] in ("pixabay", "coverr")]
    elif source == "all":
        selected = fetchers
    else:
        selected = [f for f in fetchers if f[0] == source]

    total = len(selected) + 1
    for i, (_key, script, label) in enumerate(selected, 1):
        print(f"\n[{i}/{total}] 下载 {label} 素材 → {ep.name}")
        run(
            [sys.executable, f"tools/{script}", "--episode", str(ep), "-n", str(args.count)],
            check=False,
        )
    print(f"\n[{total}/{total}] 转码 1080p")
    run([sys.executable, "tools/normalize_clips.py"])


def cmd_gen(args: argparse.Namespace) -> None:
    print(f"\n[1/3] 推送 Kaggle kernel {KAGGLE_KERNEL}")
    run([which("kaggle"), "kernels", "push", "-p", "kaggle/imagegen"], proxy=False)

    print("\n[2/3] 等待 GPU 出图（最多 %d 分钟）" % KAGGLE_TIMEOUT_MIN)
    deadline = time.time() + KAGGLE_TIMEOUT_MIN * 60
    while time.time() < deadline:
        time.sleep(20)
        status = capture(
            [which("kaggle"), "kernels", "status", KAGGLE_KERNEL], proxy=False
        )
        last = status.splitlines()[-1] if status else ""
        print("  " + last)
        if "COMPLETE" in last:
            break
        if "ERROR" in last or "CANCEL" in last:
            die("Kaggle 任务失败，去看 https://www.kaggle.com/code/" + KAGGLE_KERNEL)
    else:
        die("等待超时")

    print("\n[3/3] 下载图片")
    tmp = ROOT / "kaggle_out"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    run([which("kaggle"), "kernels", "output", KAGGLE_KERNEL, "-p", str(tmp)], proxy=False)

    ai_dir = ROOT / "public" / "assets" / "ai"
    ai_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for z in tmp.glob("*.zip"):
        with zipfile.ZipFile(z) as zf:
            for member in zf.namelist():
                if not member.endswith(".png"):
                    continue
                # 压包里带 images/ 子目录，摊平到 ai/ 一层，方便素材库和 src 引用
                (ai_dir / Path(member).name).write_bytes(zf.read(member))
                count += 1
    print(f"\n[OK] {count} 张图 → {ai_dir}")
    print('  在 episode JSON 里用：{"kind":"image","src":"assets/ai/ai_000.png"}')


def cmd_render(args: argparse.Namespace) -> None:
    ep = episode_path(args.episode)
    name = ep.stem

    if args.where == "local":
        _render_local(ep, name, args)
    else:
        _render_github(ep, name, args)


def _render_local(ep: Path, name: str, args: argparse.Namespace) -> None:
    resolved = OUT / "resolved" / ep.name
    run([sys.executable, "tools/resolve_assets.py", str(ep), "--renderer", "video"])
    OUT.mkdir(exist_ok=True)
    run(
        [
            which("npx"), "remotion", "render", "SermonVideo", f"out/{name}.mp4",
            f"--props={resolved}",
            f"--concurrency={args.concurrency or 2}",
            "--timeout=120000",
        ],
        proxy=False,
    )
    print(f"\n[OK] {OUT / (name + '.mp4')}")


def _git_sync(ep: Path) -> None:
    """只有 episodes/ 的改动自动提交；其他改动提醒但不代劳。"""
    changed = capture(["git", "status", "--porcelain"], proxy=False)
    if not changed:
        pass
    else:
        lines = [ln for ln in changed.splitlines() if ln.strip()]
        others = [ln for ln in lines if "episodes/" not in ln]
        if others:
            print("\n[!] 有未提交的代码改动，CI 会用 GitHub 上的旧代码渲染：")
            for ln in others[:8]:
                print("   " + ln)
            if not args_yes(args):
                die("先提交并推送代码，或加 --yes 忽略")
        if any("episodes/" in ln for ln in lines):
            run(["git", "add", "episodes"], proxy=False)
            run(["git", "commit", "-m", f"episode: {ep.stem}"], proxy=False)

    ahead = capture(["git", "rev-list", "--count", "origin/main..HEAD"], proxy=False)
    if ahead and ahead != "0":
        print(f"\n推送 {ahead} 个提交 …")
        run(["git", "config", "http.postBuffer", "524288000"], proxy=False)
        for attempt in range(1, 4):
            proc = run(["git", "push", "origin", "main"], proxy=False, check=False)
            if proc.returncode == 0:
                break
            print(f"  推送失败（第 {attempt} 次），重试 …")
            time.sleep(4)
        else:
            die("推送失败，检查代理")


_YES = False


def args_yes(_args) -> bool:
    return _YES


def _render_github(ep: Path, name: str, args: argparse.Namespace) -> None:
    if not TOKEN_FILE.exists():
        die(f"缺少 {TOKEN_FILE}（GitHub 经典 PAT，需 repo + workflow 权限）")

    _git_sync(ep)

    print(f"\n[1/3] 触发 GitHub Actions：{name}")
    run([which("gh"), "workflow", "run", GH_WORKFLOW, "-f", f"episode={name}"])
    time.sleep(6)

    run_id = capture(
        [which("gh"), "run", "list", "--workflow", GH_WORKFLOW, "--limit", "1",
         "--json", "databaseId", "--jq", ".[0].databaseId"]
    )
    print(f"  run id = {run_id}")

    print(f"\n[2/3] 等待渲染（最多 {RENDER_TIMEOUT_MIN} 分钟）")
    deadline = time.time() + RENDER_TIMEOUT_MIN * 60
    while time.time() < deadline:
        time.sleep(20)
        info = capture(
            [which("gh"), "run", "view", run_id, "--json", "status,conclusion"]
        )
        data = json.loads(info)
        status, conclusion = data.get("status"), data.get("conclusion")
        print(f"  {status}" + (f" / {conclusion}" if conclusion else ""))
        if status == "completed":
            if conclusion != "success":
                run([which("gh"), "run", "view", run_id, "--log-failed"], check=False)
                die("渲染失败")
            break
    else:
        die("等待超时")

    print("\n[3/3] 下载成片")
    url = capture(
        [which("gh"), "api", f"/repos/{GH_REPO}/actions/artifacts",
         "--jq", f'.artifacts[] | select(.name=="{name}") | .archive_download_url']
    ).splitlines()
    if not url:
        die("找不到产物 artifact")
    url = url[-1]

    OUT.mkdir(exist_ok=True)
    archive = OUT / f"{name}.zip"
    if archive.exists():
        archive.unlink()
    token = build_env().get("GH_TOKEN", "")
    run(
        [which("curl"), "-L", "-C", "-", "--retry", "8", "--retry-all-errors",
         "--retry-delay", "2", "-H", f"Authorization: token {token}",
         "-o", str(archive), url]
    )
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(OUT)
    print(f"\n[OK] {OUT / (name + '.mp4')}")


def cmd_preview(args: argparse.Namespace) -> None:
    """本地渲一张静帧，给界面做即时预览。"""
    ep = episode_path(args.episode)
    name = ep.stem
    resolved = OUT / "resolved" / ep.name
    run([sys.executable, "tools/resolve_assets.py", str(ep), "--renderer", "video"])
    OUT.mkdir(exist_ok=True)
    png = OUT / f"preview_{name}.png"
    run(
        [
            which("npx"), "remotion", "still", "SermonVideo", str(png),
            f"--frame={args.frame}",
            f"--props={resolved}",
            "--timeout=120000",
        ],
        proxy=False,
    )
    print(f"[OK] {png}")


def cmd_all(args: argparse.Namespace) -> None:
    cmd_fetch(args)
    print()
    cmd_render(args)


def cmd_status(args: argparse.Namespace) -> None:
    print("=== GitHub Actions ===")
    try:
        runs = json.loads(
            capture([which("gh"), "run", "list", "--workflow", GH_WORKFLOW,
                     "--limit", "5", "--json", "databaseId,status,conclusion,createdAt"])
        )
        for r in runs:
            mark = {"success": "[OK]", "failure": "[ERR]"}.get(r.get("conclusion") or "", "·")
            print(f"  {mark} {r['databaseId']}  {r['status']:<10} {r.get('conclusion') or ''}  {r['createdAt']}")
    except Exception:  # noqa: BLE001
        print("  （读取失败，检查代理/token）")

    print("\n=== Kaggle ===")
    proc = subprocess.run(
        [which("kaggle"), "kernels", "status", KAGGLE_KERNEL],
        cwd=ROOT, env=build_env(proxy=False), text=True, capture_output=True,
    )
    line = (proc.stdout or proc.stderr).strip().splitlines()
    print("  " + (line[-1] if line else "读取失败"))


# ------------------------------------------------------------------ 入口


def main() -> None:
    # Windows 控制台/管道默认可能是 GBK，中文和符号会炸
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

    ap = argparse.ArgumentParser(
        prog="studio", description="圣经讲道视频生成 —— 统一入口"
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("new", help="生成一期 episode JSON 骨架")
    p.add_argument("name")
    p.add_argument("--title", default="")
    p.add_argument("--ref", default="")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("fetch", help="下载并转码素材")
    p.add_argument("episode")
    p.add_argument("-n", "--count", type=int, default=2)
    p.add_argument(
        "--source",
        choices=["pixabay", "coverr", "pexels", "both", "all"],
        default="pixabay",
        help="素材源：pixabay（默认）/ coverr / pexels / both=Pixabay+Coverr / all=全部",
    )
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("gen", help="Kaggle 出图")
    p.set_defaults(func=cmd_gen)

    p = sub.add_parser("render", help="渲染成片")
    p.add_argument("episode")
    p.add_argument("--where", choices=["github", "local"], default="github")
    p.add_argument("--concurrency", type=int, default=0)
    p.add_argument("--yes", action="store_true", help="忽略未提交的代码改动")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("all", help="fetch + render")
    p.add_argument("episode")
    p.add_argument("-n", "--count", type=int, default=2)
    p.add_argument(
        "--source",
        choices=["pixabay", "coverr", "pexels", "both", "all"],
        default="pixabay",
    )
    p.add_argument("--where", choices=["github", "local"], default="github")
    p.add_argument("--concurrency", type=int, default=0)
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_all)

    p = sub.add_parser("preview", help="本地渲染一张静帧（界面预览用）")
    p.add_argument("episode")
    p.add_argument("--frame", type=int, default=120)
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("status", help="查看任务状态")
    p.set_defaults(func=cmd_status)

    args = ap.parse_args()

    global _YES
    _YES = getattr(args, "yes", False)

    args.func(args)


if __name__ == "__main__":
    main()

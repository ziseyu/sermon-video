#!/usr/bin/env python3
"""Debug CLI for the clean illustration feature."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from features.clean_illustration_motion.imagegen import generate_images  # noqa: E402
from features.clean_illustration_motion.planner import build_plan  # noqa: E402
from features.clean_illustration_motion.render import (  # noqa: E402
    render_preview,
    render_story,
)
from features.clean_illustration_motion.store import (  # noqa: E402
    runtime_story,
    save_story,
    unique_slug,
)


def log(message: str) -> None:
    print(message, flush=True)


def command_plan(args: argparse.Namespace) -> int:
    text = Path(args.text_file).read_text(encoding="utf-8")
    slug = args.slug or unique_slug(args.title or "")
    plan = build_plan(
        title=args.title,
        text=text,
        slug=slug,
        scene_count=args.scenes,
        style=args.style,
        palette=args.palette,
    )
    story = save_story(plan, slug)
    print(runtime_story(story)["slug"])
    return 0


def command_images(args: argparse.Namespace) -> int:
    generate_images(args.slug, log)
    return 0


def command_preview(args: argparse.Namespace) -> int:
    render_preview(args.slug, log)
    return 0


def command_render(args: argparse.Namespace) -> int:
    render_story(args.slug, log)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean illustrated motion video")
    sub = parser.add_subparsers(dest="command", required=True)

    plan = sub.add_parser("plan")
    plan.add_argument("text_file")
    plan.add_argument("--title", default="")
    plan.add_argument("--slug", default="")
    plan.add_argument("--scenes", type=int, default=0)
    plan.add_argument("--style", default="editorial")
    plan.add_argument("--palette", default="dawn")
    plan.set_defaults(func=command_plan)

    images = sub.add_parser("images")
    images.add_argument("slug")
    images.set_defaults(func=command_images)

    preview = sub.add_parser("preview")
    preview.add_argument("slug")
    preview.set_defaults(func=command_preview)

    render = sub.add_parser("render")
    render.add_argument("slug")
    render.set_defaults(func=command_render)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

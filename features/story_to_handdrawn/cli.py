#!/usr/bin/env python3
"""Debug CLI for the story feature.

The normal user path is the local web page at ``/story``. These commands exist
for diagnostics and for running tasks from the terminal without the server.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from features.story_to_handdrawn.imagegen import generate_images  # noqa: E402
from features.story_to_handdrawn.planner import build_plan  # noqa: E402
from features.story_to_handdrawn.render import render_preview, render_story  # noqa: E402
from features.story_to_handdrawn.store import (  # noqa: E402
    runtime_story,
    save_story,
    unique_slug,
)


def log(message: str) -> None:
    print(message, flush=True)


def command_images(args: argparse.Namespace) -> int:
    generate_images(args.slug, log)
    return 0


def command_render(args: argparse.Namespace) -> int:
    render_story(args.slug, log)
    return 0


def command_preview(args: argparse.Namespace) -> int:
    render_preview(args.slug, log)
    return 0


def command_plan(args: argparse.Namespace) -> int:
    text = Path(args.text_file).read_text(encoding="utf-8")
    slug = args.slug or unique_slug(args.title or "")
    plan = build_plan(
        title=args.title,
        text=text,
        slug=slug,
        scene_count=args.scenes,
        style=args.style,
    )
    story = save_story(plan, slug)
    print(runtime_story(story)["slug"])
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Story-to-hand-drawn video")
    sub = parser.add_subparsers(dest="command", required=True)

    plan = sub.add_parser("plan", help="Create a story JSON from a text file")
    plan.add_argument("text_file")
    plan.add_argument("--title", default="")
    plan.add_argument("--slug", default="")
    plan.add_argument("--scenes", type=int, default=0)
    plan.add_argument("--style", default="inkwash")
    plan.set_defaults(func=command_plan)

    images = sub.add_parser("images", help="Generate hand-drawn images with Kaggle")
    images.add_argument("slug")
    images.set_defaults(func=command_images)

    render = sub.add_parser("render", help="Render StoryVideo with Remotion")
    render.add_argument("slug")
    render.set_defaults(func=command_render)

    preview = sub.add_parser("preview", help="Render a half-scale preview still")
    preview.add_argument("slug")
    preview.set_defaults(func=command_preview)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

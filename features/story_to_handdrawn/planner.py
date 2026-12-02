"""Deterministic story-to-storyboard planning.

No remote model is required. The local planner keeps every scene grounded in
the source text and produces editable image prompts. An external LLM can still
be used later by replacing ``build_plan``; the story JSON schema stays stable.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable


class PlanError(ValueError):
    pass


STYLE_PRESETS: dict[str, dict[str, str]] = {
    "inkwash": {
        "label": "水墨淡彩",
        "prompt": (
            "hand-drawn ink wash storybook illustration, loose brush lines, "
            "visible rice-paper grain, muted sepia and indigo palette, "
            "delicate watercolor washes, cinematic composition"
        ),
        "paper": "cream",
    },
    "pencil": {
        "label": "铅笔素描",
        "prompt": (
            "hand-drawn graphite storybook sketch, rough cream paper grain, "
            "confident loose pencil lines, soft cross hatching, monochrome "
            "with warm highlights, cinematic composition"
        ),
        "paper": "white",
    },
    "watercolor": {
        "label": "水彩绘本",
        "prompt": (
            "hand-painted watercolor storybook illustration, loose ink outlines, "
            "soft pigment blooms, visible cold-press paper texture, "
            "warm natural palette, cinematic composition"
        ),
        "paper": "cream",
    },
    "crayon": {
        "label": "蜡笔童话",
        "prompt": (
            "hand-drawn wax crayon storybook illustration, textured paper grain, "
            "naive expressive lines, soft layered color, warm picture-book "
            "feeling, cinematic composition"
        ),
        "paper": "kraft",
    },
}

PAPER_TONES = {"cream", "white", "kraft"}

_SENTENCE_END = re.compile(r"(?<=[。！？!?；;])\s*|(?<=[.!?])\s+|\n+")
_CLAUSE_BREAK = re.compile(r"(?<=[，,、：:；;—])\s*")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def clean_text(text: str) -> str:
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    text = clean_text(text)
    if not text:
        return []

    sentences: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        pieces = [p.strip() for p in _SENTENCE_END.split(line) if p.strip()]
        if not pieces:
            pieces = [line]
        for piece in pieces:
            if len(piece) <= 110:
                sentences.append(piece)
                continue

            clauses = [p.strip() for p in _CLAUSE_BREAK.split(piece) if p.strip()]
            if len(clauses) <= 1:
                chunks = [piece[i : i + 96] for i in range(0, len(piece), 96)]
            else:
                chunks: list[str] = []
                buf = ""
                for clause in clauses:
                    if buf and len(buf) + len(clause) > 96:
                        chunks.append(buf)
                        buf = clause
                    else:
                        buf += clause
                if buf:
                    chunks.append(buf)
            sentences.extend(chunks)
    return sentences


def _split_longest(sentences: list[str]) -> list[str]:
    """Split the longest sentence once so there are enough story beats."""
    index = max(range(len(sentences)), key=lambda i: len(sentences[i]))
    sentence = sentences[index]
    if len(sentence) < 8:
        return sentences

    middle = len(sentence) // 2
    candidates = [
        m.start() + 1
        for m in re.finditer(r"[，,、：:；;。！？!?—]", sentence)
        if 0 < m.start() < len(sentence) - 1
    ]
    if candidates:
        cut = min(candidates, key=lambda pos: abs(pos - middle))
    else:
        cut = middle
    left, right = sentence[:cut].strip(), sentence[cut:].strip()
    if not left or not right:
        return sentences
    return sentences[:index] + [left, right] + sentences[index + 1 :]


def _ensure_enough_sentences(sentences: list[str], count: int) -> list[str]:
    while len(sentences) < count:
        expanded = _split_longest(sentences)
        if expanded == sentences:
            break
        sentences = expanded
    return sentences


def _balanced_groups(items: list[str], count: int) -> list[list[str]]:
    """Partition contiguous sentences into balanced, non-empty groups."""
    count = max(1, min(count, len(items)))
    weights = [max(1, len(item)) for item in items]
    prefix = [0]
    for weight in weights:
        prefix.append(prefix[-1] + weight)
    total = prefix[-1]

    # dp[k][i] = (max group weight, squared deviation) for items[:i] in k groups
    inf = (10**9, 10**18)
    dp: list[list[tuple[int, int]]] = [
        [inf for _ in range(len(items) + 1)] for _ in range(count + 1)
    ]
    back = [[0 for _ in range(len(items) + 1)] for _ in range(count + 1)]
    dp[0][0] = (0, 0)

    for k in range(1, count + 1):
        for i in range(1, len(items) + 1):
            for j in range(k - 1, i):
                if dp[k - 1][j] == inf:
                    continue
                group_weight = prefix[i] - prefix[j]
                deviation = group_weight - total / count
                candidate = (
                    max(dp[k - 1][j][0], group_weight),
                    dp[k - 1][j][1] + int(deviation * deviation),
                )
                if candidate < dp[k][i]:
                    dp[k][i] = candidate
                    back[k][i] = j

    if dp[count][len(items)] == inf:
        return [items]

    groups: list[list[str]] = []
    i = len(items)
    for k in range(count, 0, -1):
        j = back[k][i]
        groups.append(items[j:i])
        i = j
    groups.reverse()
    return groups


def recommended_scene_count(text: str) -> int:
    length = len(clean_text(text))
    if length <= 120:
        return 3
    if length <= 260:
        return 4
    if length <= 520:
        return 6
    if length <= 900:
        return 8
    return 10


def duration_for_caption(caption: str) -> int:
    # 30 fps. Keep scenes between 3.5s and 7s, snapped to half seconds.
    raw = 75 + len(caption) * 2.2
    frames = int(max(105, min(210, raw)))
    return int(round(frames / 15.0) * 15)


def style_prompt(style: str) -> str:
    preset = STYLE_PRESETS.get(style, STYLE_PRESETS["inkwash"])
    return preset["prompt"]


def style_label(style: str) -> str:
    preset = STYLE_PRESETS.get(style, STYLE_PRESETS["inkwash"])
    return preset["label"]


def build_visual_prompt(caption: str, style: str, index: int) -> str:
    caption = re.sub(r"\s+", " ", caption).strip()
    return (
        f"Story beat {index + 1}: {caption}. "
        f"{style_prompt(style)}. "
        "Wide 16:9 composition with breathing room for subtitles, "
        "no typography, no letters, no watermark, no logo."
    )


def normalize_title(title: str, text: str) -> str:
    title = clean_text(title).replace("\n", " ")
    if title:
        return title[:60]
    first = split_sentences(text)[0] if text else ""
    return (first[:22] or "未命名故事").rstrip("，,。.!！?？")


def _clean_slug_hint(slug: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z_-]+", "-", str(slug or "")).strip("-_")
    return slug[:48]


def build_plan(
    *,
    title: str,
    text: str,
    slug: str = "",
    scene_count: int = 0,
    style: str = "inkwash",
    paper_tone: str = "",
) -> dict:
    text = clean_text(text)
    if len(text) < 20:
        raise PlanError("故事太短，请至少写 20 个字。")
    if len(text) > 20000:
        raise PlanError("故事太长，请控制在 20000 字以内。")

    style = style if style in STYLE_PRESETS else "inkwash"
    count = int(scene_count or recommended_scene_count(text))
    count = max(3, min(12, count))

    sentences = split_sentences(text)
    if not sentences:
        raise PlanError("没有识别到可用句子。")
    sentences = _ensure_enough_sentences(sentences, count)
    groups = _balanced_groups(sentences, min(count, len(sentences)))

    resolved_title = normalize_title(title, text)
    tone = paper_tone if paper_tone in PAPER_TONES else STYLE_PRESETS[style]["paper"]
    timestamp = now_iso()

    scenes = []
    for index, group in enumerate(groups):
        caption = "".join(group).strip()
        if not caption:
            continue
        scenes.append(
            {
                "id": f"scene_{index + 1:03d}",
                "caption": caption,
                "narration": caption,
                "visualPrompt": build_visual_prompt(caption, style, index),
                "durationInFrames": duration_for_caption(caption),
                "image": None,
            }
        )

    return {
        "version": 1,
        "slug": _clean_slug_hint(slug),
        "title": resolved_title,
        "subtitle": f"{style_label(style)} · {len(scenes)} 幕",
        "style": style,
        "paperTone": tone,
        "text": text,
        "scenes": scenes,
        "createdAt": timestamp,
        "updatedAt": timestamp,
    }


def renumber_scenes(scenes: Iterable[dict]) -> None:
    for index, scene in enumerate(scenes):
        scene["id"] = f"scene_{index + 1:03d}"


def estimate_seconds(story: dict, cover_frames: int = 75) -> float:
    frames = cover_frames + sum(
        int(scene.get("durationInFrames") or 0) for scene in story.get("scenes", [])
    )
    return round(frames / 30.0, 1)


def summarize_prompt_length(story: dict) -> int:
    return sum(
        len(str(scene.get("visualPrompt") or ""))
        for scene in story.get("scenes", [])
    )

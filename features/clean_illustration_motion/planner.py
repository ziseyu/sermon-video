"""Deterministic story-to-illustrated-storyboard planning."""

from __future__ import annotations

import re
from datetime import datetime, timezone


class PlanError(ValueError):
    pass


STYLE_PRESETS: dict[str, dict[str, str]] = {
    "editorial": {
        "label": "编辑插画",
        "prompt": (
            "clean contemporary editorial illustration, sophisticated flat "
            "shapes, restrained geometric detail, soft paper grain, subtle "
            "shadows, generous negative space, consistent visual language"
        ),
    },
    "papercut": {
        "label": "纸雕层次",
        "prompt": (
            "clean layered paper-cut illustration, cut-paper edges, shallow "
            "depth, soft ambient shadows, tactile matte paper, simple geometric "
            "composition, consistent visual language"
        ),
    },
    "minimal": {
        "label": "极简线面",
        "prompt": (
            "minimal editorial illustration, thin confident linework, simple "
            "flat color fields, deliberate negative space, quiet sophisticated "
            "composition, consistent visual language"
        ),
    },
    "gouache": {
        "label": "现代水粉",
        "prompt": (
            "modern gouache editorial illustration, matte painterly shapes, "
            "clean silhouette design, subtle canvas grain, restrained detail, "
            "sophisticated color harmony, consistent visual language"
        ),
    },
}


PALETTES: dict[str, dict[str, str]] = {
    "dawn": {
        "label": "晨光陶土",
        "prompt": (
            "warm ivory background, terracotta, muted coral, deep navy, "
            "soft ochre highlights"
        ),
        "accent": "#C96F52",
        "secondary": "#24334A",
    },
    "sage": {
        "label": "鼠尾草",
        "prompt": (
            "warm off-white background, sage green, charcoal ink, dusty peach, "
            "gentle cream highlights"
        ),
        "accent": "#6E8C79",
        "secondary": "#28352E",
    },
    "sky": {
        "label": "晴空蓝",
        "prompt": (
            "soft cream background, clear azure blue, muted coral, dark ink, "
            "small golden accents"
        ),
        "accent": "#4E83A8",
        "secondary": "#1F3447",
    },
    "clay": {
        "label": "陶土红",
        "prompt": (
            "pale stone background, brick red, sand, olive gray, deep espresso, "
            "warm natural highlights"
        ),
        "accent": "#B45C47",
        "secondary": "#3B3029",
    },
}

MOTIONS = ("push-in", "pan-left", "pan-right", "tilt-up", "float")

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
        for piece in (p.strip() for p in _SENTENCE_END.split(line)):
            if not piece:
                continue
            if len(piece) <= 100:
                sentences.append(piece)
                continue
            clauses = [p.strip() for p in _CLAUSE_BREAK.split(piece) if p.strip()]
            if len(clauses) <= 1:
                sentences.extend(
                    piece[index : index + 90] for index in range(0, len(piece), 90)
                )
                continue
            buffer = ""
            for clause in clauses:
                if buffer and len(buffer) + len(clause) > 90:
                    sentences.append(buffer)
                    buffer = clause
                else:
                    buffer += clause
            if buffer:
                sentences.append(buffer)
    return sentences


def _split_longest(sentences: list[str]) -> list[str]:
    index = max(range(len(sentences)), key=lambda item: len(sentences[item]))
    sentence = sentences[index]
    if len(sentence) < 8:
        return sentences
    middle = len(sentence) // 2
    candidates = [
        match.start() + 1
        for match in re.finditer(r"[，,、：:；;。！？!?—]", sentence)
        if 0 < match.start() < len(sentence) - 1
    ]
    cut = min(candidates, key=lambda position: abs(position - middle)) if candidates else middle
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
    count = max(1, min(count, len(items)))
    weights = [max(1, len(item)) for item in items]
    prefix = [0]
    for weight in weights:
        prefix.append(prefix[-1] + weight)
    total = prefix[-1]
    inf = (10**9, 10**18)
    dp = [[inf for _ in range(len(items) + 1)] for _ in range(count + 1)]
    back = [[0 for _ in range(len(items) + 1)] for _ in range(count + 1)]
    dp[0][0] = (0, 0)
    for group_count in range(1, count + 1):
        for end in range(1, len(items) + 1):
            for start in range(group_count - 1, end):
                if dp[group_count - 1][start] == inf:
                    continue
                weight = prefix[end] - prefix[start]
                deviation = weight - total / count
                candidate = (
                    max(dp[group_count - 1][start][0], weight),
                    dp[group_count - 1][start][1] + int(deviation * deviation),
                )
                if candidate < dp[group_count][end]:
                    dp[group_count][end] = candidate
                    back[group_count][end] = start
    if dp[count][len(items)] == inf:
        return [items]
    groups: list[list[str]] = []
    end = len(items)
    for group_count in range(count, 0, -1):
        start = back[group_count][end]
        groups.append(items[start:end])
        end = start
    groups.reverse()
    return groups


def recommended_scene_count(text: str) -> int:
    length = len(clean_text(text))
    if length <= 140:
        return 3
    if length <= 340:
        return 4
    if length <= 700:
        return 5
    if length <= 1200:
        return 6
    return 8


def headline_for(text: str, index: int) -> str:
    first = re.split(r"[，,。！？!?；;：:]", text, maxsplit=1)[0].strip()
    if not first:
        first = text.strip()
    if re.search(r"[A-Za-z]", first):
        words = first.split()
        headline = " ".join(words[:7])
    else:
        headline = first
    headline = headline.strip("「」『』“”\"' ")
    if len(headline) > 26:
        headline = headline[:24].rstrip() + "…"
    return headline or f"第 {index + 1} 幕"


def body_for(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > 120:
        text = text[:118].rstrip() + "…"
    return text


def duration_for(text: str) -> int:
    raw = 138 + len(text) * 1.55
    frames = int(max(150, min(240, raw)))
    return int(round(frames / 15.0) * 15)


def normalize_title(title: str, text: str) -> str:
    title = clean_text(title).replace("\n", " ")
    if title:
        return title[:60]
    first = split_sentences(text)[0] if text else ""
    return (first[:22] or "未命名插画故事").rstrip("，,。.!！?？")


def build_plan(
    *,
    title: str,
    text: str,
    slug: str = "",
    scene_count: int = 0,
    style: str = "editorial",
    palette: str = "dawn",
) -> dict:
    text = clean_text(text)
    if len(text) < 20:
        raise PlanError("故事太短，请至少写 20 个字。")
    if len(text) > 20000:
        raise PlanError("故事太长，请控制在 20000 字以内。")

    style = style if style in STYLE_PRESETS else "editorial"
    palette = palette if palette in PALETTES else "dawn"
    count = max(3, min(10, int(scene_count or recommended_scene_count(text))))
    sentences = split_sentences(text)
    if not sentences:
        raise PlanError("没有识别到可用句子。")
    sentences = _ensure_enough_sentences(sentences, count)
    groups = _balanced_groups(sentences, min(count, len(sentences)))
    timestamp = now_iso()

    scenes = []
    for index, group in enumerate(groups):
        caption = "".join(group).strip()
        if not caption:
            continue
        palette_data = PALETTES[palette]
        prompt = (
            f"Story beat {index + 1}: {caption}. "
            f"{STYLE_PRESETS[style]['prompt']}. "
            f"Color palette: {palette_data['prompt']}. "
            "One wide 16:9 editorial scene, clear focal point, generous calm "
            "negative space, no typography, no letters, no watermark, no logo."
        )
        scenes.append(
            {
                "id": f"scene_{index + 1:03d}",
                "kicker": f"SCENE {index + 1:02d}",
                "headline": headline_for(caption, index),
                "body": body_for(caption),
                "narration": caption,
                "visualPrompt": prompt,
                "durationInFrames": duration_for(caption),
                "motion": MOTIONS[index % len(MOTIONS)],
                "accent": palette_data["accent"],
                "image": None,
            }
        )

    return {
        "version": 1,
        "slug": re.sub(r"[^0-9A-Za-z_-]+", "-", slug).strip("-_")[:48],
        "title": normalize_title(title, text),
        "subtitle": (
            f"{STYLE_PRESETS[style]['label']} · "
            f"{PALETTES[palette]['label']} · {len(scenes)} 幕"
        ),
        "style": style,
        "palette": palette,
        "sourceText": text,
        "scenes": scenes,
        "createdAt": timestamp,
        "updatedAt": timestamp,
    }


def scene_seconds(story: dict, intro_frames: int = 75) -> float:
    frames = intro_frames + sum(
        int(scene.get("durationInFrames") or 0) for scene in story.get("scenes", [])
    )
    return round(frames / 30.0, 1)

"""Emoji sentiment lexicon (NLP Pipeline step 2). Scores -1..1 plus an emotion tag."""
from __future__ import annotations

import emoji

EMOJI_SENTIMENT: dict[str, tuple[float, str]] = {
    "😍": (.9, "love"), "🥰": (.9, "love"), "😘": (.8, "love"), "😙": (.6, "love"), "😚": (.6, "love"),
    "❤": (.9, "love"), "❤️": (.9, "love"), "💖": (.9, "love"), "💕": (.9, "love"), "💗": (.9, "love"),
    "💓": (.8, "love"), "💞": (.8, "love"), "💘": (.8, "love"), "💯": (.7, "joy"), "♥": (.8, "love"),
    "😊": (.7, "joy"), "😀": (.7, "joy"), "😃": (.7, "joy"), "😄": (.7, "joy"), "😁": (.7, "joy"),
    "😂": (.4, "joy"), "🤣": (.4, "joy"), "🙂": (.4, "joy"), "😋": (.8, "joy"), "🤤": (.6, "joy"),
    "👌": (.7, "joy"), "👍": (.7, "joy"), "👏": (.7, "joy"), "🙌": (.7, "joy"), "🔥": (.6, "joy"),
    "✨": (.4, "joy"), "🎉": (.7, "joy"), "⭐": (.5, "joy"), "🌟": (.6, "joy"), "😎": (.5, "joy"),
    "🙏": (.4, "trust"), "🤩": (.9, "joy"), "😇": (.6, "joy"), "🥳": (.8, "joy"), "💪": (.5, "joy"),
    "😮": (0, "surprise"), "😲": (0, "surprise"), "😯": (0, "surprise"), "🤔": (-.1, "surprise"),
    "😐": (-.1, "neutral"), "😑": (-.3, "frustration"), "🙄": (-.5, "frustration"), "😒": (-.5, "frustration"),
    "😤": (-.6, "anger"), "😠": (-.8, "anger"), "😡": (-.9, "anger"), "🤬": (-.95, "anger"),
    "👎": (-.8, "anger"), "😞": (-.6, "sadness"), "😔": (-.5, "sadness"), "😢": (-.6, "sadness"),
    "😭": (-.5, "sadness"), "💔": (-.7, "sadness"), "🤮": (-.9, "disgust"), "🤢": (-.8, "disgust"),
    "😷": (-.4, "disgust"), "😩": (-.6, "frustration"), "😫": (-.6, "frustration"), "😖": (-.6, "frustration"),
    "🥵": (-.2, "frustration"), "🥶": (-.3, "frustration"), "⏳": (-.3, "frustration"), "⌛": (-.3, "frustration"),
}


def extract_emojis(text: str) -> list[str]:
    return [e["emoji"] for e in emoji.emoji_list(text or "")]


def emoji_score(text: str) -> tuple[float | None, str | None, int]:
    """Mean sentiment of known emojis, the dominant emotion, and the count of emojis."""
    found = extract_emojis(text)
    scores, emotions = [], {}
    for e in found:
        key = e if e in EMOJI_SENTIMENT else e.replace("️", "")
        if key in EMOJI_SENTIMENT:
            s, emo = EMOJI_SENTIMENT[key]
            scores.append(s)
            emotions[emo] = emotions.get(emo, 0) + 1
    if not scores:
        return None, None, len(found)
    return sum(scores) / len(scores), max(emotions, key=emotions.get), len(found)


def is_emoji_only(text: str) -> bool:
    stripped = emoji.replace_emoji(text or "", replace="").strip()
    return bool(text and text.strip()) and not any(ch.isalnum() for ch in stripped)

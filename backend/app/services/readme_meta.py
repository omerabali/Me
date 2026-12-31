"""Yeni projenin kartı için README'den başlık, açıklama ve kategori çıkarır (src/lib/readmeMeta.ts ile aynı kurallar)."""
import re
from typing import List, Optional

DESC_MAX = 220
_EMOJI = re.compile("[\U0001F1E6-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
_BLOCK = re.compile(r"^(#{1,6}\s|[-*+]\s|\d+\.\s|>|```|~~~|\||<|(-{3,}|\*{3,}|_{3,}|={3,})$)")


def _plain(text: str) -> str:
    text = re.sub(r"!\[[^\]]*]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)]\([^)]*\)", r"\1", text)
    text = re.sub(r"</?[^>]+>", "", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"(\*\*|__)(.+?)\1", r"\2", text)
    text = re.sub(r"(?<!\w)([*_])(.+?)\1(?!\w)", r"\2", text)
    return re.sub(r"\s+", " ", _EMOJI.sub("", text)).strip()


def _without_code(md: str) -> str:
    return re.sub(r"^(```|~~~).*?^\1\s*$", "", md, flags=re.MULTILINE | re.DOTALL)


def extract_title(md: Optional[str]) -> Optional[str]:
    text = _without_code(md or "")
    match = re.search(r"^#\s+(.+)$", text, re.MULTILINE) or re.search(r"<h1[^>]*>(.*?)</h1>", text, re.I | re.S)
    title = _plain(match.group(1)) if match else ""
    return title if 0 < len(title) <= 120 else None


def extract_description(md: Optional[str]) -> Optional[str]:
    """Başlıktan sonraki ilk gerçek paragraf; "Ders: ..." gibi künye satırları ve rozetler atlanır."""
    for block in re.split(r"\n\s*\n", _without_code(md or "")):
        lines = [line.strip() for line in block.strip().split("\n")]
        while lines and re.match(r"^#{1,6}\s", lines[0]):
            lines.pop(0)
        if not lines or any(_BLOCK.match(line) for line in lines):
            continue
        text = _plain(" ".join(lines))
        if len(text) < 40 or not re.search(r"[.!?…]$", text) or re.match(r"^[^.:]{2,30}:", text):
            continue
        if len(text) <= DESC_MAX:
            return text
        return text[: DESC_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return None


def _score(text: str, words: List[str]) -> int:
    return sum(1 for w in words if re.search(rf"\b{w}\b", text))


def guess_category(md: Optional[str], languages: List[str]) -> str:
    text = f"{md or ''} {' '.join(languages)}".lower()
    if _score(text, ["flutter", "dart"]):
        return "mobile"
    ai = _score(text, ["yolo", "tensorflow", "pytorch", "keras", "machine learning", "deep learning", "derin öğrenme", "computer vision", "segmentation", "langchain", "openai", "llm", "nlp", "yapay zeka", "yapay zekâ"])
    ai += 1 if "makine öğren" in text else 0
    mobile = _score(text, ["android", "ios", "swift", "kotlin", "react native"])
    web = _score(text, ["react", r"next\.?js", "vue", "nuxt", "vite", "tailwind", "fastapi", "django", "express", r"node\.?js", "typescript", "javascript", "blazor", r"asp\.net"])
    if ai and ai >= mobile and ai >= web:
        return "ai-ml"
    if mobile and mobile >= web:
        return "mobile"
    return "web-cloud" if web else "software-algo"

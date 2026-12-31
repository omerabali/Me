import re
from typing import Optional


def normalize_markdown(content: Optional[str]) -> Optional[str]:
    """README metnini yalnızca BOM ve satır sonu standardizasyonu için temizler."""
    if content is None:
        return None
    # 1. Başlangıçtaki UTF-8 BOM işaretini kaldır
    text = content.replace("\ufeff", "")
    # 2. Windows CRLF satır sonlarını Linux LF formatına dönüştür
    text = text.replace("\r\n", "\n")
    return text


def slugify(text: str) -> str:
    """Türkçe karakter destekli temiz slug üretir. Alt çizgi korunur (örn. quiz_app)."""
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = text.translate(tr_map).lower()
    cleaned = re.sub(r"[^a-z0-9_\-]+", "-", cleaned)
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    return cleaned or "proje"

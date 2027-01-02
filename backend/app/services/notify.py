"""İletişim formundan gelen mesajı site sahibine e-postayla bildirir (Resend).

Render'ın ücretsiz planı SMTP'yi kapattığı için HTTP API kullanılır. Bildirim gidemezse mesaj
yine panelde durur; hata yalnızca günlüğe yazılır.
"""
import logging
from typing import Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

RESEND_URL = "https://api.resend.com/emails"
MAX_TEXT = 20_000


async def _post(headers: dict, body: dict) -> httpx.Response:
    async with httpx.AsyncClient(timeout=15) as client:
        return await client.post(RESEND_URL, headers=headers, json=body)


async def notify_contact(message_id: int, name: str, email: str, message: str, subject: Optional[str] = None) -> bool:
    key = (settings.RESEND_API_KEY or "").strip()
    if not key:
        return False
    title = " ".join(f"Siteden yeni mesaj: {name}".split())[:150]
    lines = [f"Gönderen: {name}", f"E-posta: {email}"]
    if subject:
        lines.append(f"Konu: {subject}")
    text = message if len(message) <= MAX_TEXT else message[:MAX_TEXT] + "\n\n(Mesajın devamı admin panelinde.)"
    body = {
        "from": settings.CONTACT_FROM,
        "to": [settings.CONTACT_NOTIFY_EMAIL],
        "reply_to": email,
        "subject": title,
        "text": "\n".join(lines) + f"\n\n{text}\n\n--\nBu e-postayı yanıtlarsan cevabın doğrudan {email} adresine gider.",
    }
    try:
        r = await _post({"Authorization": f"Bearer {key}"}, body)
    except Exception as e:  # geçersiz anahtar karakteri dahil hiçbir hata formu etkilemesin
        logger.error(f"Mesaj #{message_id} için e-posta gönderilemedi: {type(e).__name__}")
        return False
    if r.status_code >= 300:
        logger.error(f"Mesaj #{message_id} için e-posta gönderilemedi: {r.status_code} {r.text[:300]}")
        return False
    logger.info(f"Mesaj #{message_id} e-postayla bildirildi")
    return True

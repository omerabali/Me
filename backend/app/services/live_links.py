"""Canlı link adaylarını açıp gerçekten yayında olanı seçer."""
import asyncio
import ipaddress
import socket
from typing import Dict, List, Literal, Optional
from urllib.parse import urlsplit

import httpx

from app.services.readme_meta import normalize_url

Status = Literal["live", "dead", "unknown"]
TIMEOUT = httpx.Timeout(12.0, connect=6.0)
# Giriş duvarına yönlenen önizleme adresleri ziyaretçiye açılmaz
_LOGIN_WALLS = ("vercel.com", "netlify.com", "accounts.google.com", "github.com", "login.microsoftonline.com", "cloudflareaccess.com")
_ERROR_HEADERS = ("DEPLOYMENT_NOT_FOUND", "DEPLOYMENT_DISABLED", "DEPLOYMENT_PAUSED")


async def _resolves_publicly(host: str) -> Optional[bool]:
    """Ad çözülmüyorsa None, iç ağa çözülüyorsa False."""
    try:
        found = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        return None
    return all(ipaddress.ip_address(info[4][0].split("%")[0]).is_global for info in found)


async def check(url: str, client: httpx.AsyncClient, resolve: bool = True) -> Status:
    """
    live: açılıyor. dead: adres yok ya da giriş istiyor. unknown: zaman aşımı veya sunucu hatası
    (Render'ın ücretsiz planında uyuyan site gibi).
    """
    for _ in range(4):
        safe = normalize_url(url)
        if safe is None:
            return "dead"
        if resolve and not await _resolves_publicly(urlsplit(safe).hostname or ""):
            return "dead"
        try:
            async with client.stream("GET", safe, follow_redirects=False, timeout=TIMEOUT) as res:
                code, headers = res.status_code, res.headers
        except httpx.TimeoutException:
            return "unknown"
        except (httpx.HTTPError, httpx.InvalidURL):
            return "dead"
        if headers.get("x-vercel-error") in _ERROR_HEADERS or code in (401, 404, 410):
            return "dead"
        if code in (301, 302, 303, 307, 308) and headers.get("location"):
            url = str(httpx.URL(safe).join(headers["location"]))
            host = urlsplit(url).hostname or ""
            if any(host == wall or host.endswith("." + wall) for wall in _LOGIN_WALLS):
                return "dead"
            if normalize_url(url) == safe:  # yalnızca çerez koyup kendine dönüyor
                return "live"
            continue
        return "unknown" if code >= 500 or code == 429 else "live"
    return "unknown"


async def check_all(urls: List[str], client: httpx.AsyncClient, resolve: bool = True) -> Dict[str, Status]:
    limit = asyncio.Semaphore(8)

    async def one(url: str) -> Status:
        async with limit:
            return await check(url, client, resolve)

    unique = list(dict.fromkeys(urls))
    return dict(zip(unique, await asyncio.gather(*(one(u) for u in unique))))


def best(candidates: List[str], statuses: Dict[str, Status]) -> Optional[str]:
    """Açılan ilk aday; hiçbiri açılmadıysa yanıtı belirsiz olan ilk aday."""
    for wanted in ("live", "unknown"):
        for url in candidates:
            if statuses.get(url) == wanted:
                return url
    return None

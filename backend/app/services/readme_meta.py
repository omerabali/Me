"""
README'den proje kartı çıkarır: başlık, açıklama, canlı link, etiketler, özellikler, kapak görseli, kategori.

Tek kaynak burasıdır; panel de aynı kuralları /api/admin/projects/parse-readme üzerinden kullanır.
Buradaki işlevler ağa çıkmaz. Canlı link adaylarının gerçekten açıldığını live_links.py denetler.
"""
import html
import re
from dataclasses import dataclass
from typing import List, NamedTuple, Optional
from urllib.parse import quote, unquote, urlsplit

from app.core.text import slugify

DESC_MAX = 220
# Kalıplardaki {0,N} sınırları, kapanmamış etiket ve parantezlerde taramanın uzamasını önler
MAX_SOURCE = 200_000
TITLE_MAX = 120

_EMOJI = re.compile("[\U0001F1E6-\U0001FAFF\u2190-\u21FF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3\uFFFD]")
_FENCE = re.compile(r"^[ \t]*(```+|~~~+)[^\n]*\n.*?(?:^[ \t]*\1[ \t]*$|\Z)", re.M | re.S)


@dataclass
class ReadmeMeta:
    title: Optional[str]
    description: Optional[str]
    demo_urls: List[str]
    tags: List[str]
    features: List[str]
    images: List[str]
    category: str
    english: bool


# ---------------- Metni sadeleştirme ----------------


def _clean_source(md: Optional[str]) -> str:
    text = (md or "")[:MAX_SOURCE].replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    text = _FENCE.sub("\n", text)
    # Kapanmamış yorum, GitHub'daki gibi sayfanın sonuna kadar gizlenir
    return re.sub(r"<!--.*?(?:-->|\Z)|<(script|style|svg)\b.{0,5000}?</\1>", "", text, flags=re.S | re.I)


_LINK = r"\[([^\]]{0,1000})\](?:\([^)]{0,2000}\)|\[[^\]]{0,300}\])"


def _plain(text: str) -> str:
    text = re.sub(r"!" + _LINK, "", text)
    text = re.sub(_LINK, r"\1", text)
    text = re.sub(r"</?[a-zA-Z][^<>]*>", "", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"(\*\*|__)(.{1,1000}?)\1", r"\2", text)
    text = re.sub(r"(?<!\w)([*_])(\S.{0,1000}?)\1(?!\w)", r"\2", text)
    return re.sub(r"\s+", " ", _EMOJI.sub("", html.unescape(text))).strip(" \t*_•·|")


class Block(NamedTuple):
    kind: str  # heading | text | item | quote | table
    text: str  # sadeleştirilmiş
    raw: str
    level: int
    heading: str  # içinde bulunduğu en yakın başlık


def _blocks(source: str) -> List[Block]:
    """Markdown ve HTML karışık README'yi düz bir blok listesine çevirir."""
    t = re.sub(r"^(#{1,6} .*)$", lambda m: re.sub(r"</?[a-zA-Z][^<>]*>", "", m[1]), source, flags=re.M)
    t = re.sub(r"<h([1-6])\b[^<>]*>(.{0,3000}?)</h\1>", lambda m: f"\n\n{'#' * int(m[1])} {' '.join(m[2].split())}\n\n", t, flags=re.S | re.I)
    t = re.sub(r"<li\b[^<>]*>", "\n- ", t, flags=re.I)
    t = re.sub(r"<br\s*/?>", " ", t, flags=re.I)
    t = re.sub(r"</?(?:p|div|center|table|thead|tbody|tr|td|th|ul|ol|li|details|summary|section|header|blockquote|hr)\b[^<>]*>", "\n\n", t, flags=re.I)

    out: List[Block] = []
    heading = ""
    para: List[str] = []

    def flush(kind: str = "text") -> None:
        nonlocal heading
        # "#" konmadan yazılmış başlık: kısa, noktasız satır; altındaki satır büyük harfle başlıyor
        while kind == "text" and len(para) > 1 and len(_plain(para[0])) <= 60 and re.match(r"^[^.!?:,;]+$", para[0]) and re.match(r"^[*_]*[A-ZÇĞİÖŞÜ]", para[1]) and len(" ".join(para[1:])) >= 40:
            raw = para.pop(0)
            heading = _plain(raw)
            out.append(Block("heading", heading, raw, 3 if out else 1, heading))
        raw = " ".join(para).strip()
        para.clear()
        if raw:
            out.append(Block(kind, _plain(raw), raw, 0, heading))

    kind = "text"
    marked = False
    for line in t.split("\n"):
        s = line.strip()[:5000]
        h = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", s)
        item = re.match(r"^(?:[-*+]|\d{1,2}[.)])\s+(.*)$", s)
        setext = para and kind == "text" and re.match(r"^(=+|-{2,})$", s)
        if setext and len(para) == 1 and s[0] == "=":
            title = para.pop()
            heading = _plain(title)
            out.append(Block("heading", heading, title, 1, heading))
            marked = True
        elif h:
            flush(kind)
            heading = _plain(h[2])
            out.append(Block("heading", heading, h[2], len(h[1]), heading))
            marked = True
        elif not s or re.match(r"^([-*_=]\s*){3,}$", s):
            flush(kind)
            kind = "text"
        elif s.startswith("|"):
            flush(kind)
            kind = "text"
            if not re.match(r"^\|[\s:|-]+\|?$", s):
                out.append(Block("table", _plain(s), s, 0, heading))
        elif item:
            flush(kind)
            kind = "item"
            para.append(item[1])
        elif s.startswith(">"):
            if kind != "quote":
                flush(kind)
                kind = "quote"
            para.append(s.lstrip("> "))
        else:
            if kind == "quote":
                flush(kind)
                kind = "text"
            para.append(s)
    flush(kind)
    return out if marked else _guess_headings(out)


def _is_name(text: str) -> bool:
    """Cümle değil ad: kısa, sonunda noktalama yok, link ya da "A • B" listesi değil."""
    return 3 <= len(text) <= 100 and bool(re.match(r"[^\W_]", text)) and not re.search(r"[.!?:;,…]$|[•·|]|https?://", text)


def _is_section(text: str) -> bool:
    return len(text) <= 45 and any(p.search(text) for p in (_ABOUT, _NOT_ABOUT, _FEATURES, _TECH_SECTION))


def _guess_headings(blocks: List[Block]) -> List[Block]:
    """
    Hiç # kullanılmamış README (sohbet ekranından düz metin olarak kopyalanmış): bölüm adı olan veya simgeyle başlayan
    kısa satırlar başlık, özelliklerin altındaki satırlar madde sayılır.
    """
    out: List[Block] = []
    heading = ""
    for i, b in enumerate(blocks):
        if b.kind == "heading" or (i and b.kind == "text" and len(b.text) <= 60 and _is_name(b.text) and (_is_section(b.text) or _EMOJI.match(b.raw))):
            heading = b.text
            out.append(b if b.kind == "heading" else Block("heading", heading, b.raw, 2, heading))
        else:
            kind = "item" if b.kind == "text" and _FEATURES.search(heading) else b.kind
            out.append(b._replace(kind=kind, heading=heading))
    return out


# ---------------- Başlık ----------------

_TEMPLATE_TITLE = re.compile(
    r"^(readme(\.md)?|project title|proje (adı|başlığı)|title|untitled|react \+ (typescript \+ )?vite|getting started( with create react app)?|"
    r"welcome to your (lovable|expo|bolt).*|create[- ]next[- ]app|next\.js|angular|vue 3.*|project|proje)$",
    re.I,
)


def pretty_repo_name(name: str) -> str:
    """rice_leaf -> Rice Leaf; içinde büyük harf olan adlara dokunulmaz."""
    words = re.sub(r"[_-]+", " ", name).strip() or name
    return words.title() if words == words.lower() else words


def _title(blocks: List[Block]) -> Optional[str]:
    for b in blocks:
        if b.kind != "heading" or b.level != 1:
            continue
        title = b.text.strip(" :-–—")
        if len(title) >= 5 and re.match(r"^(\S )+\S$", title):  # "Q U I Z • H U B" gibi aralıklı yazılmış
            title = re.sub(r"[•·|]", " ", title.replace(" ", ""))
        if title and len(title) <= TITLE_MAX and not _TEMPLATE_TITLE.match(title) and re.search(r"\w", title):
            return title
        return None
    # Başlık işareti konmamış: README'nin ilk satırı
    first = blocks[0] if len(blocks) > 1 else None
    if first and first.kind in ("text", "heading") and _is_name(first.text) and not _is_section(first.text) and not _TEMPLATE_TITLE.match(first.text):
        return first.text
    return None


# ---------------- Açıklama ----------------

_ABOUT = re.compile(r"hakkında|nedir|vizyon|özet|tanıtım|açıklama|genel bakış|amaç|about|overview|introduction|summary|description|what is|vision|purpose", re.I)
_NOT_ABOUT = re.compile(
    r"kurulum|install|setup|getting started|başla|çalıştır|usage|kullanım|lisans|license|katk|contribut|iletişim|contact|gereksinim|requirement|prerequisite|"
    r"ön koşul|teşekkür|acknowledg|deploy|yayın|test|klasör|dizin|structure|yapı|yazar|author|roadmap|yol harita|komut|command|expanding the eslint|script",
    re.I,
)
_BOILERPLATE = re.compile(
    r"^(this template provides a minimal setup|currently, two official plugins|this project was bootstrapped|this is a \[?next\.js|the react compiler is|if you are developing a production|"
    r"aşağıda|bu repo(da)?,? .{0,20}(içerir|bulunur)\.$|note:|not:|uyarı|warning|important|önemli)",
    re.I,
)


def _shorten(text: str, limit: int = DESC_MAX) -> str:
    if len(text) <= limit:
        return text
    ends = [m.end() for m in re.finditer(r"(?<!\bvs)(?<!\bvb)(?<!\bDr)(?<!\be\.g)(?<!\bi\.e)(?<!\börn)[.!?…](?=\s+[A-ZÇĞİÖŞÜ0-9\"“])", text[: limit + 2])]
    if ends and ends[-1] >= 80:
        return text[: ends[-1]]
    return text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-–—") + "…"


def _description(blocks: List[Block]) -> Optional[str]:
    best: Optional[str] = None
    best_score = 0.0
    order = 0
    for b in blocks:
        if b.kind not in ("text", "quote"):
            continue
        text = b.text
        if len(text) < 40 or re.match(r"^\[!\w+\]", b.raw) or _BOILERPLATE.match(text):
            continue
        if re.match(r"^[^.:!?]{2,30}:(?!//)", text) or _NOT_ABOUT.search(b.heading) or len(re.findall(r"https?://", b.raw)) > 2:
            continue
        # Cümle değil de "A • B • C" gibi ayraçlı sloganlar ya da link çubukları
        if len(re.findall(r"[•·|]", b.raw)) >= 2:
            continue
        sentence = bool(re.search(r"[.!?…][\"'”’)]*$", text))
        order += 1
        score = 6.0 - min(order, 6) * 0.7
        score += 2.5 if _ABOUT.search(b.heading) else 0
        score += 2 if sentence else -1
        score -= 1.5 if b.kind == "quote" else 0
        score -= 1.5 if len(text) < 60 else 0
        if score > best_score:
            best, best_score = text, score
    return _shorten(best) if best and best_score >= 2 else None


# ---------------- Canlı link ----------------

_URL = r"(?:https?://|\bwww\.)[^\s<>\"'`|\\\])}]+(?:\([^\s<>\"'`|\\)]*\)[^\s<>\"'`|\\\])}]*)*"
_LIVE = re.compile(
    r"\bcanlı(ya|da|dan|sı|mız)?\b(?!\s*(skor|veri|destek|kamera|sohbet|maç|ders|borsa|kur\b|fiyat))|"
    r"\blive\s*(demo|site|app|application|preview|link|url|version|production|project|web|here|at|on|:|$)|"
    r"\bdemo(su|ya|yu|muz)?\b|\b(production|prod|deployed|deployment|hosted|website|homepage|playground)\b|web\s?site|"
    r"\b(view|visit|open|try|launch|see|use|check)\s+(out\s+)?(the\s+|it\s+|this\s+|our\s+)?(live|demo|app|application|site|website|project|online|out|now|here)\b|"
    r"\b(site|uygulama|proje|sayfa)\w*\s+(aç|gör|git|ziyaret|dene|incele|kullan|bak|ulaş|buradan)|"
    r"\b(yayında|yayındaki|yayınlanan|online|çevrimiçi)\b|\byayın\s?(adres|link|ortam|url)|site adresi|google play|app store|play store",
    re.I,
)
_DEMO_WORD = re.compile(r"\bcanlı|\blive\b|\bdemo|\byayın", re.I)
# "Site: https://..." gibi yalnızca linkin ne olduğunu söyleyen etiketler
_LABEL = re.compile(r"^((proje|uygulama|site|web)\w*\s+)?(link|url|adres|erişim|bağlantı|site|web|app|uygulama|domain)\w{0,4}\s*:?$", re.I)
_GLOBE = re.compile("[\U0001F310\U0001F30D-\U0001F30F\U0001F5A5\U0001F4BB]")
_POINTER = re.compile("[\U0001F517\U0001F449\U0001F680\u25B6\u27A1\u2192]")
# Proje değil kişi anlatan yerler: README sonundaki portfolyo linki projenin sitesi sanılmasın
_PERSON = re.compile(
    r"portf[oö]l|\bkişisel|\bpersonal\b|about me|hakkımda|\b(made|built|developed|created|designed)\b.{0,20}\bby\b|\bauthors?\b|\byazar|geliştirici|geliştiren|hazırlayan|"
    r"\biletişim|\bcontact|\bconnect\b|\bsosyal|\bsocial|\bekip|\bteam\b|grup üyeleri|contributors|katkıda bulunan",
    re.I,
)
_FRONT = re.compile(r"\b(front-?end|client|web app|web uygulaması|ön yüz|önyüz|arayüz|ui)\b", re.I)
_NOT_LIVE = re.compile(
    r"\b(api|back-?end|arka uç|sunucu\w*|server|swagger|openapi|docs?|documentation|dokümantasyon\w*|doküman\w*|belge\w*|wiki|videos?|videosu|youtube|figma|tasarım dosyası|design file|"
    r"cv|resume|özgeçmiş|linkedin|github|repos?|repository|kaynak kod|source|bug|issue|hata bildir|feature request|suggest|license|lisans|npm|pypi|blog|makale\w*|articles?|"
    r"datasets?|veri seti|kaynak\w*|references?|referans\w*|resources?|credits?|inspired|ilham|staging|test ortamı|health|admin)\b",
    re.I,
)
_DEPLOY_HOST = re.compile(
    r"(^|\.)(vercel\.app|netlify\.app|onrender\.com|github\.io|gitlab\.io|pages\.dev|workers\.dev|web\.app|firebaseapp\.com|railway\.app|fly\.dev|streamlit\.app|"
    r"streamlitapp\.com|hf\.space|gradio\.live|herokuapp\.com|surge\.sh|azurewebsites\.net|azurestaticapps\.net|amplifyapp\.com|lovable\.app|bolt\.host|replit\.app|repl\.co|"
    r"koyeb\.app|deno\.dev|run\.app|appspot\.com|cyclic\.app|glitch\.me|vercel\.dev|now\.sh|base44\.app|expo\.app|itch\.io|pythonanywhere\.com|somee\.com|infinityfreeapp\.com|"
    r"ngrok-free\.app|trycloudflare\.com)$",
    re.I,
)
# Tünel adresleri bilgisayar kapanınca ölür; canlı sayılmaz
_TUNNEL = re.compile(r"(^|\.)(ngrok(-free)?\.(io|app|dev)|trycloudflare\.com|loca\.lt|gradio\.live)$", re.I)
_NEVER_HOST = re.compile(
    r"(^|\.)(github\.com|githubusercontent\.com|githubassets\.com|gitlab\.com|bitbucket\.org|linkedin\.com|twitter\.com|x\.com|instagram\.com|facebook\.com|youtube\.com|youtu\.be|"
    r"vimeo\.com|loom\.com|medium\.com|dev\.to|discord\.(gg|com)|t\.me|wa\.me|shields\.io|badgen\.net|badge\.fury\.io|skillicons\.dev|star-history\.com|codecov\.io|travis-ci\.(org|com)|"
    r"npmjs\.com|pypi\.org|nuget\.org|crates\.io|packagist\.org|kaggle\.com|colab\.research\.google\.com|drive\.google\.com|docs\.google\.com|forms\.gle|figma\.com|notion\.so|"
    r"stackoverflow\.com|wikipedia\.org|opensource\.org|creativecommons\.org|choosealicense\.com|imgur\.com|imgbb\.com|unsplash\.com|jsdelivr\.net|unpkg\.com|cloudflare\.com|"
    r"googleapis\.com|gstatic\.com|example\.(com|org|net)|vercel\.com|netlify\.com|render\.com|railway\.com|heroku\.com|supabase\.(com|io)|firebase\.google\.com|"
    r"console\..*|dashboard\.(render|clerk|stripe|heroku)\.com|openai\.com|platform\.openai\.com|ai\.google\.dev|localhost|.*\.local|.*\.localhost|.*\.test|.*\.example|.*\.invalid)$",
    re.I,
)
_PLACEHOLDER = re.compile(
    r"your[-_.]?(app|demo|site|domain|project|link|name|url|username|website|repo|company|vercel|netlify)|(app|site|proje|demo)-?(adresiniz|linkiniz|adiniz)|"
    r"senin-?(site|proje|link)|demo-link|link-?(here|buraya)|placeholder|example|ornek-|username|<[^>]*>|\[[^\]]*]|\{|xxx+|\.{3}|"
    r"//(www\.)?(demo|site|link|url|domain|website|mysite|myapp|proje|projeniz)\.((vercel|netlify|web|pages)\.)?(app|com|net|org|io|dev|com\.tr)([/?#]|$)",
    re.I,
)
_FILE = re.compile(r"\.(png|jpe?g|gif|svg|webp|ico|pdf|zip|rar|apk|exe|mp4|webm|mov|json|xml|csv|md|txt|js|css|py|ipynb|docx?|xlsx?|pptx?)$", re.I)


def normalize_url(url: Optional[str]) -> Optional[str]:
    """Herkese açık bir site adresi olabilecek URL'yi düzeltir; olamayacaksa None döner."""
    url = html.unescape((url or "").strip()).rstrip(".,;:!?*_~'\"")
    if url and not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I) and re.match(r"^[\w-]+(\.[\w-]+)+(/|$)", url):
        url = "https://" + url
    if not re.match(r"^https?://", url, re.I) or len(url) > 500 or _PLACEHOLDER.search(url):
        return None
    try:
        parts = urlsplit(url)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return None
    # IP adresleri, port'lu adresler ve tek parçalı adlar yerel çalıştırma örnekleridir
    if "." not in host or re.match(r"^[\d.]+$", host) or ":" in host or port not in (None, 80, 443) or parts.username:
        return None
    if _NEVER_HOST.search(host) or _TUNNEL.search(host) or _FILE.search(parts.path):
        return None
    query = "&".join(p for p in parts.query.split("&") if p and not re.match(r"utm_|ref=|fbclid=", p, re.I))
    return f"{parts.scheme.lower()}://{host}{parts.path if parts.path != '/' else ''}{'?' + query if query else ''}{'#' + parts.fragment if parts.fragment else ''}"


def _attr(attrs: str, name: str) -> str:
    """HTML etiketinin bir özelliği; yoksa boş."""
    m = re.search(rf"(?<![\w-]){name}\s?=\s?(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'>]+))", attrs, re.I)
    return (m[1] or m[2] or m[3] or "") if m else ""


class _Link(NamedTuple):
    url: str
    text: str  # tıklanan yazı; rozetse rozetin adı
    before: str  # aynı satırda linkten hemen önceki yazı
    heading: str
    mark: str = ""  # linkin önündeki ya da içindeki simgeler
    intro: bool = False  # README'nin girişinde, satırda tek başına


def _links(source: str) -> List[_Link]:
    refs = {m[1].lower(): m[2] for m in re.finditer(r"^ {0,3}\[([^\]\n]{1,300})\]:[ \t]*<?(\S{1,1000}?)>?(?:[ \t]+[\"'(].*)?$", source, re.M)}
    # Rozet: [![Live Demo](https://img.shields.io/...)](https://site) -> [Live Demo](https://site)
    badge = r"!\[([^\]]{0,1000})\](?:\(([^)\s]{0,2000})[^)]{0,300}\)|\[[^\]]{0,300}\])"

    def badge_name(m: "re.Match[str]") -> str:
        label = m[1]
        found = re.search(r"/badge/([^?]+)", m[2] or "")
        return f"{label} {unquote(found[1]).replace('_', ' ').replace('-', ' ')}" if found else label

    def anchor(m: "re.Match[str]") -> str:
        href = _attr(m[1], "href")
        label = " ".join(re.sub(r"<[^<>]+>", " ", m[2]).split())
        return f"[{label}]({href})" if href else m[2]

    text = re.sub(r"<img\b([^<>]*)>", lambda m: _attr(m[1], "alt"), source, flags=re.I)
    text = re.sub(r"\[\s*" + badge + r"\s*\]", lambda m: f"[{badge_name(m)}]", text)
    text = re.sub(badge, "", text)
    text = re.sub(r"<a\b([^<>]*)>(.{0,3000}?)</a>", anchor, text, flags=re.S | re.I)
    text = re.sub(r"\[([^\]]{1,1000})\]\[([^\]]{0,300})\]", lambda m: f"[{m[1]}]({refs[(m[2] or m[1]).lower()]})" if (m[2] or m[1]).lower() in refs else m[0], text)

    out: List[_Link] = []
    heading = ""
    previous = ""
    headings = 0
    for line in text.split("\n"):
        s = line.strip()
        if re.match(r"^\[[^\]]+\]:\s", s):
            continue
        h = re.match(r"^#{1,6}\s+(.*)$", s) or re.match(r"^<h[1-6][^<>]*>(.*)", s, re.I)
        if h:
            heading = _plain(h[1])
            headings += 1
        # "Canlı: kuaforum.com" gibi başında https:// olmayan adres
        bare = re.match(r"^(.{2,60}:)\W{0,8}((?:[a-z0-9-]{1,63}\.){1,4}[a-z]{2,10}(?:/\S{0,200})?)[\s.*_]{0,8}$", s, re.I)
        if bare and _LIVE.search(bare[1]):
            out.append(_Link(bare[2], "", _plain(bare[1]), heading))
        end = 0
        for m in re.finditer(r"\[([^\]]{0,1000})\]\(\s{0,5}<?([^)\s>]{1,2000})>?[^)]{0,300}\)|<?(" + _URL + ")>?", line):
            before = _plain(re.sub(r"[`<]", "", line[end : m.start()])[-70:])
            # "Canlı site:" satırının altındaki link de o satıra aittir
            if not before and not end and previous.endswith(":"):
                before = previous[-70:]
            around = line[end : m.start()] + (m[1] or "")
            alone = headings < 2 and not re.search(r"\w", line[: m.start()] + line[m.end() :])
            out.append(_Link(m[2] or m[3], _plain(m[1] or ""), re.sub(r"^[-+>|\s]+|[|\s]+$", "", before), heading, around, alone))
            end = m.end()
        if s:
            previous = _plain(re.sub(r"^[-*+>]\s+", "", s))
    return out


def _brand_words(repo_name: str, title: Optional[str]) -> List[str]:
    """Sitenin adresinde geçebilecek adlar: repo adı ve README başlığının ilk bölümü."""
    brand = re.split(r"\s[-–—:|]\s|[:|]", title or "")[0]
    return [w for w in re.split(r"[^a-z0-9]+", f"{repo_name.lower()} {slugify(brand)}") if len(w) >= 4]


def _demo_score(link: _Link, url: str, names: List[str], repo_name: str, owner: str, single_host: bool) -> float:
    parts = urlsplit(url)
    host, path = parts.hostname or "", parts.path.lower()
    flat = re.sub(r"[^a-z0-9]", "", host + path)
    squashed = re.sub(r"[^a-z0-9]", "", repo_name.lower())
    named = (len(squashed) >= 4 and squashed in flat) or any(w in flat for w in names)
    # Yazısı adresin kendisi olan link, yazısız sayılır
    text = "" if re.match(r"^(https?://)?[\w.-]+\.\w{2,}(/|$)", link.text) else link.text
    label = f"{link.before} {text}"
    off_topic = bool(_NOT_LIVE.search(link.heading) and not _LIVE.search(link.heading))
    person = bool(_PERSON.search(link.heading) or _PERSON.search(label))

    score = 0.0
    if _LIVE.search(text):
        score += 6
    elif _LIVE.search(link.before):
        score += 5
    elif _LIVE.search(link.heading) and not text:
        score += 4
    elif not off_topic and (_LABEL.match(text) or (not text and _LABEL.match(link.before))):
        score += 4
    elif not off_topic and not label.strip():
        score += 4 if _GLOBE.search(link.mark) else 3 if _POINTER.search(link.mark) or link.intro else 0

    if _FRONT.search(label):
        score += 3
    if _DEPLOY_HOST.search(host) or (host == "huggingface.co" and path.startswith("/spaces/")):
        score += 4.5 if single_host else 3
    if named or (owner and owner.lower() in host):
        score += 2

    if _NOT_LIVE.search(text) or (not _LIVE.search(text) and (_NOT_LIVE.search(link.before) or off_topic)):
        score -= 6
    if re.search(r"/(docs?|api|swagger|graphql|redoc|health|admin|login|giris)(/|$)", path) or re.search(r"(^|[.-])(api|backend|server|docs|staging)(?=[.-])|^(test|dev)[.-]", host):
        score -= 8
    if not named and not _DEMO_WORD.search(label):
        # Hesap adındaki kök adres (omerabali.vercel.app) kişinin kendi sitesidir
        own_site = owner and host.removeprefix("www.").split(".")[0] == owner.lower() and path in ("", "/")
        score -= 8 if person else 6 if own_site else 0
    return score


def find_demo_urls(md: Optional[str], repo_name: str = "", owner: str = "", homepage: Optional[str] = None, has_pages: bool = False, title: Optional[str] = None) -> List[str]:
    """
    Canlı link adayları, en güçlüsü başta: GitHub'daki "Website" alanı, README'dekiler, GitHub Pages adresi.
    """
    source = _clean_source(md)
    links = _links(source)
    if len(links) > 150:  # bağlantı listesi (awesome-..., public-apis); hiçbiri projenin kendi sitesi değildir
        links = []
    valid = [(link, url) for link in links if (url := normalize_url(link.url))]
    deploy_hosts = {urlsplit(u).hostname for _, u in valid if _DEPLOY_HOST.search(urlsplit(u).hostname or "")}
    names = _brand_words(repo_name, title or _title(_blocks(source)))

    scores: dict = {}
    for link, url in valid:
        score = _demo_score(link, url, names, repo_name, owner, len(deploy_hosts) <= 2)
        if score >= 4:
            scores[url] = max(score, scores.get(url, 0))

    ranked = sorted(scores, key=lambda u: -scores[u])
    own = normalize_url(homepage)
    if own:
        ranked = [own] + [u for u in ranked if u != own]
    ranked = ranked[:5]
    if has_pages and owner and repo_name:
        host = f"{owner.lower()}.github.io"
        pages = f"https://{host}" if repo_name.lower() == host else f"https://{host}/{repo_name}/"
        if not any(u.rstrip("/").lower() == pages.rstrip("/").lower() for u in ranked):
            ranked.append(pages)
    return ranked


# ---------------- Etiketler ----------------

# Ad -> eşleşen yazımlar. "!" ile başlayanlar gündelik kelimedir, yalnızca rozet ve teknoloji bölümünde aranır.
_TECH = [
    ("React Native", r"react[- ]native"), ("React", r"react(?:\.?js)?(?![- ]native)"), ("Next.js", r"next\.?js"), ("Vue", r"vue(?:\.?js)?"), ("Nuxt", r"nuxt(?:\.?js)?"),
    ("Angular", r"angular"), ("Svelte", r"svelte(?:kit)?"), ("Astro", r"astro"), ("TypeScript", r"typescript"), ("JavaScript", r"javascript"), ("Vite", r"vite"),
    ("Tailwind CSS", r"tailwind(?:\s?css)?"), ("Bootstrap", r"bootstrap"), ("shadcn/ui", r"shadcn(?:[/-]ui)?"), ("Framer Motion", r"framer[- ]motion"), ("Redux", r"redux"), ("Three.js", r"three\.?js"),
    ("Node.js", r"node\.?js"), ("Express", r"!express(?:\.?js)?"), ("NestJS", r"nest\.?js"), ("Deno", r"deno"), ("Socket.io", r"socket\.?io"), ("WebSocket", r"web\s?sockets?"), ("GraphQL", r"graphql"),
    ("Python", r"python"), ("FastAPI", r"fastapi"), ("Django", r"django"), ("Flask", r"flask"), ("Streamlit", r"streamlit"), ("Gradio", r"gradio"), ("Pandas", r"pandas"), ("NumPy", r"numpy"),
    ("scikit-learn", r"scikit[- ]learn|sklearn"), ("TensorFlow", r"tensorflow"), ("Keras", r"keras"), ("PyTorch", r"pytorch"), ("OpenCV", r"open\s?cv"), ("YOLO", r"yolo(?:v?\d+)?"), ("Hugging Face", r"hugging\s?face"),
    ("LangChain", r"langchain"), ("OpenAI", r"openai"), ("Gemini", r"(?:google[- ])?gemini"), ("Claude", r"!claude"), ("Selenium", r"selenium"), ("Beautiful Soup", r"beautiful\s?soup|bs4"),
    ("Flutter", r"flutter"), ("Dart", r"!dart"), ("Kotlin", r"kotlin"), ("Swift", r"!swift"), ("Expo", r"!expo"), ("Capacitor", r"!capacitor"),
    ("Java", r"java"), ("Spring Boot", r"spring[- ]boot"), ("Spring", r"!spring(?![- ]boot)"), ("JavaFX", r"javafx"), ("Hibernate", r"!hibernate"),
    ("C#", r"c#|csharp"), (".NET", r"(?:asp)?\.net(?:\s?core)?|dotnet"), ("Blazor", r"blazor"), ("Entity Framework", r"entity framework"), ("C++", r"c\+\+|cpp"), ("Go", r"!go(?:lang)?"), ("Rust", r"!rust"),
    ("PHP", r"php"), ("Laravel", r"laravel"), ("Ruby on Rails", r"ruby on rails"), ("PostgreSQL", r"postgres(?:ql)?"), ("pgvector", r"pgvector"), ("MySQL", r"mysql"), ("SQL Server", r"ms\s?sql|sql server"),
    ("SQLite", r"sqlite"), ("MongoDB", r"mongo\s?db"), ("Redis", r"redis"), ("BullMQ", r"bullmq"), ("Firebase", r"firebase"), ("Supabase", r"supabase"), ("Neon", r"neon(?=\W+(?:serverless|postgres|db|database|tech))"), ("Prisma", r"prisma"), ("SQLAlchemy", r"sqlalchemy"),
    ("Docker", r"docker"), ("Kubernetes", r"kubernetes|k8s"), ("AWS", r"aws|amazon web services"), ("Azure", r"azure"), ("Google Cloud", r"google cloud|gcp"), ("Stripe", r"!stripe"), ("Clerk", r"!clerk"), ("Electron", r"!electron"),
]
_TECH_SECTION = re.compile(r"teknoloj|teknik (ekosistem|altyapı)|\byığın|\btech\b|tech\w* ?stack|technolog|\bstack\b|built with|bağımlılık|dependenc|araçlar|\btools\b|kütüphane|librar|framework", re.I)
_LANG_NAMES = {"Jupyter Notebook": "Python", "Vue": "Vue", "Dockerfile": None, "Makefile": None, "Shell": None, "Batchfile": None, "PowerShell": None, "PLpgSQL": None, "CMake": None, "Procfile": None, "Mako": None, "SCSS": "CSS"}


def _techs(text: str, strict: bool = True) -> List[str]:
    found = []
    for label, pattern in _TECH:
        common = pattern.startswith("!")
        if common and not strict:
            continue
        flags = re.I
        m = re.search(rf"(?<![\w.#+/-])(?:{pattern.lstrip('!')})(?![\w#+])", text, flags)
        if m:
            found.append((m.start(), label))
    return [label for _, label in sorted(found)]


def _tags(source: str, blocks: List[Block], languages: List[str]) -> List[str]:
    section: List[str] = []
    active_level = 0
    for b in blocks:
        if b.kind == "heading":
            if active_level and b.level > active_level:
                section.append(b.text)
            else:
                active_level = b.level if _TECH_SECTION.search(b.text) else 0
        elif active_level:
            section.append(b.text)
    badges = []
    for m in re.finditer(r"/badge/([^)\s\"'?]+)(?:\?([^)\s\"']*))?", source):
        logo = re.search(r"logo=([\w.%+-]+)", m[2] or "")
        badges.append(f"{re.sub(r'[-_]+', ' ', unquote(m[1]))} , {unquote(logo[1]) if logo else ''}")
    for m in re.finditer(r"skillicons\.dev/icons\?i=([\w,]+)", source):
        badges += m[1].split(",")
    langs = [_LANG_NAMES.get(x, x) for x in languages]
    ranked = _techs("\n".join(badges)) + _techs("\n".join(section)) + [x for x in langs if x]
    if len(set(ranked)) < 3:
        ranked += _techs(" ".join(b.text for b in blocks[:12]), strict=False)
    out: List[str] = []
    for tag in ranked:
        if tag not in out:
            out.append(tag)
    return out[:10]


# ---------------- Özellikler ve görsel ----------------

_FEATURES = re.compile(r"özellik|yetenekler|yetkinlik|neler yap|features?\b|capabilit|highlights|öne çıkan|what it does", re.I)


def _features(blocks: List[Block]) -> List[str]:
    out: List[str] = []
    active_level = 0
    for b in blocks:
        if b.kind == "heading":
            if active_level and b.level > active_level:
                text = re.sub(r"^\d+[.)]\s*", "", b.text)
                out.append(text)
                continue
            if out:
                break
            active_level = b.level if b.level > 1 and _FEATURES.search(b.text) and not re.search(r"önem|importance|seçimi|selection|mühendisliği|engineering", b.text, re.I) and not _TECH_SECTION.search(b.text) else 0
        elif active_level and b.kind == "item":
            out.append(b.text)
    # Alt başlıklar ve maddeler birlikte geldiyse alt başlıklar özettir
    heads = [b.text for b in blocks if b.kind == "heading"]
    top = [x for x in out if any(h.endswith(x) for h in heads)]
    picked = top if len(top) >= 2 else [x for x in out if x not in top] or top
    return [_shorten(x.rstrip(" :"), 120) for x in dict.fromkeys(picked) if len(x) >= 4 and not x.lower().startswith("[ ]")][:6]


_NOT_COVER = re.compile(
    r"shields\.io|badge|skillicons|komarev|readme-typing|readme-stats|summary-cards|streak-stats|capsule-render|contrib\.rocks|star-history|visitor|buymeacoffee|button|hits\.|"
    r"logo|icon|favicon|avatar|profile|profil|\.svg|\.ico|placeholder",
    re.I,
)
_SCREENSHOT = re.compile(r"screen|ekran|ss\d|preview|önizleme|demo|dashboard|panel|arayüz|\bui\b|home|ana ?sayfa|görüntü|app", re.I)


def find_images(md: Optional[str], owner: str, repo_name: str) -> List[str]:
    """Kapak olabilecek görseller: rozet, logo ve küçük simgeler dışında kalanlar, ekran görüntüleri başta."""
    source = _clean_source(md)
    found = []
    for m in re.finditer(r"!\[([^\]]{0,1000})\]\([ \t]{0,5}<?(.{1,1000}?)>?(?:[ \t]{1,5}[\"'][^\"'\n]{0,300}[\"'])?[ \t]{0,5}\)|<img\b([^<>]*)>", source, re.I):
        attrs = m[3] or ""
        if m[3] is not None:
            url, label = _attr(attrs, "src"), _attr(attrs, "alt")
        else:
            url, label = m[2], m[1]
        size = re.search(r"\b(?:width|height)=[\"']?(\d+)(?!\d*%)", attrs, re.I)
        if not url or _NOT_COVER.search(f"{url} {label}") or (size and int(size[1]) < 300):
            continue
        url = html.unescape(url.strip())
        if re.match(r"^https?://", url, re.I):
            url = re.sub(r"^https://github\.com/([^/]+/[^/]+)/(?:blob|raw)/", r"https://raw.githubusercontent.com/\1/", url)
        elif re.match(r"^[a-z]+:", url, re.I) or url.startswith("//"):
            continue
        else:
            path = quote(unquote(re.sub(r"^(\./|/)+", "", url.split("?")[0].split("#")[0])))
            url = f"https://raw.githubusercontent.com/{owner}/{repo_name}/HEAD/{path}"
        if len(url) <= 500:
            found.append((0 if _SCREENSHOT.search(f"{url.rsplit('/', 1)[-1]} {label}") else 1, len(found), url))
    return list(dict.fromkeys(u for _, _, u in sorted(found)))[:3]


# ---------------- Kategori ve dil ----------------


def _score(text: str, words: List[str]) -> int:
    return sum(bool(re.search(rf"(?<![\w-]){w}(?![\w-])", text)) for w in words)


def guess_category(md: Optional[str], languages: List[str]) -> str:
    text = f"{md or ''} {' '.join(languages)}".lower()
    # Diller biliniyorsa README'de geçen "Flutter" kelimesi tek başına yetmez
    if "Dart" in languages or (not languages and _score(text, ["flutter"]) and not _score(text, ["react", "fastapi", "django"])):
        return "mobile"
    ai = _score(text, ["yolo", r"yolov\d+", "tensorflow", "pytorch", "keras", "scikit-learn", "machine learning", "deep learning", "derin öğrenme", "computer vision", "bilgisayarlı görü", "segmentation", "segmentasyon", "opencv", "görüntü işleme", "langchain", "openai", "llm", "nlp", "rag", "yapay zeka", "yapay zekâ"])
    ai += 1 if "makine öğren" in text else 0
    mobile = _score(text, ["android", "ios", "swift", "kotlin", "react native", "expo go"])
    web = _score(text, ["react", r"next\.?js", "vue", "nuxt", "vite", "tailwind", "fastapi", "django", "express", r"node\.?js", "typescript", "javascript", "blazor", r"asp\.net"])
    if ai and ai >= mobile and ai >= web:
        return "ai-ml"
    if mobile and mobile >= web:
        return "mobile"
    return "web-cloud" if web else "software-algo"


def is_english(text: Optional[str]) -> bool:
    words = re.findall(r"[a-zçğıöşü]+", (text or "").lower())
    turkish = sum(w in {"ve", "bir", "bu", "ile", "için", "olarak", "olan", "gibi", "daha"} or bool(re.search("[çğışöü]", w)) for w in words)
    english = sum(w in {"the", "and", "a", "of", "to", "is", "for", "with", "in", "that", "an", "using", "this", "by", "from"} for w in words)
    return english > turkish


def extract(md: Optional[str], repo_name: str = "", owner: str = "", homepage: Optional[str] = None, languages: Optional[List[str]] = None, has_pages: bool = False) -> ReadmeMeta:
    source = _clean_source(md)
    blocks = _blocks(source)
    title, description = _title(blocks), _description(blocks)
    return ReadmeMeta(
        title=title,
        description=description,
        demo_urls=find_demo_urls(md, repo_name, owner, homepage, has_pages, title),
        tags=_tags(source, blocks, languages or []),
        features=_features(blocks),
        images=find_images(md, owner, repo_name),
        category=guess_category(source, languages or []),
        english=is_english(description),
    )

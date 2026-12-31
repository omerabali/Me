"""README ayırıcının testleri: örnek yazım biçimleri ve depodaki gerçek README'ler. Ağa çıkmaz."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.readme_meta import extract, find_demo_urls, guess_category, normalize_url, pretty_repo_name  # noqa: E402

SITE = "https://otel-app.vercel.app"


@pytest.mark.parametrize("md", [
    f"[Canlı Demo]({SITE})",
    f"[**🌐 Live Demo**]({SITE}) · [Docs](https://otel-docs.com)",
    f"🔗 **Canlı Link:** {SITE}",
    f"Demo: <{SITE}>",
    f"**Live:** `{SITE}`",
    f"## 🌐 Canlı Demo\n\n{SITE}\n",
    f"### Live Demo\n👉 [{SITE[8:]}]({SITE})",
    f"[![Live Demo](https://img.shields.io/badge/Live-Demo-green)]({SITE})",
    f"[![](https://img.shields.io/badge/demo-online-brightgreen)]({SITE})",
    f'<a href="{SITE}" target="_blank"><img src="https://img.shields.io/badge/x-y" alt="Canlı Site"></a>',
    f'<p align="center"><a href="{SITE}">Siteyi Görüntüle</a></p>',
    f"[Canlı Demo][demo]\n\n[demo]: {SITE} \"Demo\"",
    f"| Ortam | Adres |\n|---|---|\n| Production | {SITE} |",
    f"Uygulama yayında: {SITE}.",
    f"Canlı site:\n{SITE}",
    f"Projeyi {SITE} adresinden inceleyebilirsiniz.",
    f"- Frontend: {SITE}\n- Backend API: https://otel-api.onrender.com",
    f"- API: https://otel-api.onrender.com/docs\n- Web: [Open the app]({SITE})",
    f"[Canlı Demo]({SITE}/?utm_source=github)",
])
def test_live_link_styles(md):
    assert find_demo_urls("# Otel\n\n" + md, "otel-app")[0] == SITE


@pytest.mark.parametrize("md", [
    "[Canlı Demo](https://your-demo-link.com)", "[Demo](#)", "[Live Demo](http://localhost:3000)", "[Demo](http://192.168.1.5:8080)",
    "[Canlı Demo](https://linkedin.com/in/username)", "[Demo Video](https://youtu.be/abc)", "[Demo](https://github.com/x/y)", "[Live Demo](https://example.com)",
    "```\nLive demo: https://otel-app.vercel.app\n```", "<!-- [Canlı Demo](https://otel-app.vercel.app) -->",
    "![Demo](https://otel-app.vercel.app/ekran.png)", "[React](https://react.dev) ile yazıldı.", "Swagger: https://otel-api.onrender.com/docs",
    "[Demo](https://abc.ngrok-free.app)", "[Demo](javascript:alert(1))", "[Canlı Demo](https://<kullanici>.vercel.app)",
])
def test_not_a_live_link(md):
    assert find_demo_urls(md, "otel-app") == []


SHOP = "https://kuaforum.com"  # README'deki adresin tanınan bir yayın hizmetinde olmadığı durum


@pytest.mark.parametrize("line", [
    "The app is live at {}.", "Live on [kuaforum.com]({})", "[Canlıya Git]({})", "[CANLI SİTE]({})", "Projenin canlı hali: {}", "[Demoya git →]({})",
    "[Siteye Git]({})", "Yayın adresi: {}", "**Site:** {}", "- Adres: {}", "URL: {}", "🌐 {}", "🔗 [kuaforum.com]({})", "{}", "Check it out: {}",
    "[Try it here]({})", "Siteye buradan ulaşabilirsiniz: {}", "Uygulamaya {} adresinden ulaşabilirsiniz.", "Deployed on Vercel: {}", "Canlı: kuaforum.com",
    "## İletişim\n\nWeb: {}", "## Bağlantılar\n\n- Site: {}\n- Tasarım: https://figma.com/x",
])
def test_live_link_on_own_domain(line):
    assert find_demo_urls("# Kuaför\n\n" + line.replace("{}", SHOP), "kuafor-randevu", "omerabali")[:1] == [SHOP]


@pytest.mark.parametrize("md, expected", [
    # README sonundaki kişisel site, projenin canlı linki değildir
    ("## Geliştirici\n\n[Ömer Abalı](https://omerabali.vercel.app)", []),
    ("## İletişim\n\n- Portfolyo: https://omerabali.vercel.app", []),
    ("Made by [Ömer](https://omerabali.vercel.app)", []),
    ("## Contact\n\n[Website](https://omerabali.com)", []),
    ("## Ekip\n\n- [Murat](https://murat.vercel.app)", []),
    ("[Canlı Demo](https://kuafor.vercel.app) | [Portfolyo](https://omerabali.vercel.app)", ["https://kuafor.vercel.app"]),
    # Arka uç, yönetici girişi ve deneme ortamı
    ("- https://kuafor-api.onrender.com\n- https://kuafor.vercel.app", ["https://kuafor.vercel.app"]),
    ("Backend (Render): https://kuafor.onrender.com", []),
    ("- Yönetici: https://kuafor.vercel.app/admin/giris\n- Vitrin: https://kuafor.vercel.app", ["https://kuafor.vercel.app"]),
    ("Staging: https://staging.kuaforum.com", []),
    # Alt alan adları ve Hugging Face
    ("[Canlı Demo](https://demo.kuaforum.com)", ["https://demo.kuaforum.com"]),
    ("[Canlı Demo](https://dashboard.kuaforum.com)", ["https://dashboard.kuaforum.com"]),
    ("https://huggingface.co/spaces/x/kuafor", ["https://huggingface.co/spaces/x/kuafor"]),
    ("[Demo](https://demo.com) [Demo](https://site.netlify.app)", []),
    # Konu dışı linkler
    ("## Kaynaklar\n\nLink: https://veri.org", []),
    ("https://react.dev", []),
    ("Canlı skor verisi: https://skor.org", []),
    ("Canlı bildirimler: socket.io ile gönderilir", []),
])
def test_which_link_belongs_to_the_project(md, expected):
    assert find_demo_urls("# Kuaför\n\n" + md, "kuafor-randevu", "omerabali") == expected


def test_portfolio_repo_keeps_its_own_link():
    assert find_demo_urls("# Ben\n\n[Canlı Demo](https://omerabali.vercel.app)", "Me", "omerabali") == ["https://omerabali.vercel.app"]
    assert find_demo_urls("# ProofCV\n\nhttps://proofcv.com", "bitirme", "omerabali") == ["https://proofcv.com"]


def test_website_field_comes_first_and_pages_last():
    urls = find_demo_urls(f"[Demo]({SITE})", "Otel", "Someone", "otel.com", True)
    assert urls == ["https://otel.com", SITE, "https://someone.github.io/Otel/"]
    assert find_demo_urls(None, "someone.github.io", "Someone", "", True) == ["https://someone.github.io"]


def test_normalize_url():
    assert normalize_url("HTTPS://Otel.com/A?ref=x&y=1") == "https://otel.com/A?y=1"
    assert normalize_url("https://kullanici:sifre@otel.com") is None and normalize_url("https://[::1]/") is None and normalize_url("") is None


def test_card_fields():
    md = "![rozet](x)\n```sh\n# yorum\n```\n# [Ad](u) ✨\n\nDers: Web Programlama, bu satır uzun bir künye satırıdır.\n\nBu uygulama kuaför randevularını tek yerden yönetir ve hatırlatır."
    meta = extract(md)
    assert meta.title == "Ad" and meta.description.startswith("Bu uygulama") and not meta.english
    empty = extract(None)
    assert (empty.title, empty.description, empty.demo_urls, empty.tags, empty.features, empty.images) == (None, None, [], [], [], [])
    vite = extract("# React + TypeScript + Vite\n\nThis template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.")
    assert vite.title is None and vite.description is None
    assert pretty_repo_name("rice_leaf") == "Rice Leaf" and pretty_repo_name("Farm-Ai") == "Farm Ai"


def test_readme_pasted_without_heading_marks():
    meta = extract("""🏨 Otel Rezervasyon Sistemi

Bu proje, otel odalarını ve rezervasyonları tek ekrandan yönetmeyi sağlayan bir web uygulamasıdır.

🚀 Özellikler

Oda durumunu anlık gösterir

Fatura Oluşturma: Çıkışta faturayı kendisi hazırlar.

🛠️ Kullanılan Teknolojiler

Django

PostgreSQL

Kurulum

git clone https://github.com/x/otel
""")
    assert meta.title == "Otel Rezervasyon Sistemi" and meta.description.startswith("Bu proje, otel")
    assert meta.features == ["Oda durumunu anlık gösterir", "Fatura Oluşturma: Çıkışta faturayı kendisi hazırlar."]
    assert meta.tags == ["Django", "PostgreSQL"]
    # İlk satır cümle ya da bölüm adıysa başlık sayılmaz
    for first in ("Alışveriş listesi tutmaya yarayan küçük bir uygulama.", "Kurulum", "Hızlı • Sade • Ücretsiz"):
        assert extract(first + "\n\nBu uygulama HTML ve CSS ile yazılmıştır.").title is None


def test_tags_come_from_the_stack_table():
    md = "# Mağaza\n\n## Yığın\n\n| Katman | Teknoloji |\n| --- | --- |\n| Vitrin | React 18, Vite, Tailwind |\n| API | Node.js, Express |\n\n## Kurulum\n\nDocker gerekmez."
    assert extract(md, languages=["TypeScript", "CSS"]).tags == ["React", "Vite", "Tailwind CSS", "Node.js", "Express", "TypeScript", "CSS"]


def test_category():
    assert guess_category("PyTorch ile sınıflandırma", ["Python"]) == "ai-ml"
    assert guess_category("", ["Dart"]) == "mobile"
    assert guess_category(None, ["TypeScript"]) == "web-cloud"
    assert guess_category(None, ["Java"]) == "software-algo"


def test_real_readmes():
    def read(name):
        return extract((ROOT / "src/data/readmes" / f"{name}.md").read_text(encoding="utf8"), name, "omerabali")

    links = {f.stem: urls for f in (ROOT / "src/data/readmes").glob("*.md") if (urls := read(f.stem).demo_urls)}
    assert links["STAJ22001"] == ["https://staj-22001.vercel.app"]
    # terrawatch-demo.com biçimce gerçek bir adres; açılmadığını live_links bulur
    assert set(links) <= {"STAJ22001", "Me", "TerraWatch"}
    assert read("Chatter-Stream").title == "ARGUS" and read("QUIZ-APP").title == "QUIZ HUB"
    assert read("Skill-Identity-Engine").title == "Skill Identity Engine"
    assert read("Farm-Ai").description.startswith("Farm Pal, geleneksel")
    assert read("Lexis-app").category == "mobile" and read("yolov8-object-counter").category == "ai-ml"
    assert {"React", "Supabase", "Vite"} <= set(read("TerraWatch").tags)


def test_hostile_readme_is_fast():
    import time
    start = time.time()
    for junk in ("[" * 20000, "[![" * 8000, "<a href='" * 8000, "**" * 20000, "(" * 20000, "| " * 20000, "https://a.b(" * 5000, "<!--" * 8000, "# " + "a " * 20000, "```\n" * 8000):
        extract(junk, "x")
    assert time.time() - start < 20

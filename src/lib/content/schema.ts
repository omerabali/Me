/**
 * Panelden düzenlenebilen içerik. Bir alanı panele eklemek için buraya yazmak yeterlidir:
 * form, kaydetme ve sitede gösterme bu tanımdan üretilir.
 *
 * `path`: `t.` ile başlayan yollar translations.ts'teki metin, `site.` ile başlayanlar constants/site.ts'teki bilgidir.
 * Bölüm anahtarları sunucuda da tanımlıdır: backend/app/services/content.py (PUBLIC_KEYS).
 */
export type FieldKind = 'text' | 'long' | 'lines' | 'url' | 'pdf' | 'image' | 'project' | 'toggle' | 'id';

export interface Field {
  /** Tekil alanda tam yol (t.hero.bio), listede öğenin alan adı (title) */
  path: string;
  label: string;
  kind: FieldKind;
  /** Türkçe ve İngilizce için aynı değer kullanılır */
  shared?: boolean;
  hint?: string;
  required?: boolean;
}

export interface Section {
  key: string;
  label: string;
  group: string;
  fields?: Field[];
  list?: { path: string; itemLabel: string; titleField: string; fields: Field[]; max?: number };
}

const text = (path: string, label: string, extra: Partial<Field> = {}): Field => ({ path, label, kind: 'text', ...extra });
const long = (path: string, label: string, extra: Partial<Field> = {}): Field => ({ path, label, kind: 'long', ...extra });
const lines = (path: string, label: string, extra: Partial<Field> = {}): Field => ({ path, label, kind: 'lines', hint: 'Her satıra bir tane', ...extra });
const shared = { shared: true };
const image = (path: string, label: string, hint: string): Field => ({ path, label, kind: 'image', shared: true, hint });
const toggle = (path: string, label: string): Field => ({ path, label, kind: 'toggle', shared: true });

export const SECTIONS: Section[] = [
  {
    key: 'identity',
    label: 'Ad, fotoğraf, logo',
    group: 'Genel',
    fields: [
      text('site.name', 'Ad soyad', { shared: true, required: true }),
      image('site.heroImage', 'Giriş ekranındaki portre', 'Arka planı şeffaf, kare görsel en iyi durur'),
      image('site.avatar', 'Hakkımda sayfasındaki fotoğraf', 'Kare görsel'),
      image('site.logo', 'Logo', 'Boşsa şimdiki logo kullanılır'),
      image('site.favicon', 'Tarayıcı sekmesindeki simge', 'Küçük, kare görsel'),
      text('t.seo.title', 'Tarayıcı sekmesindeki başlık'),
      long('t.seo.description', 'Arama sonuçlarındaki açıklama'),
    ],
  },
  {
    key: 'visibility',
    label: 'Göster / gizle',
    group: 'Genel',
    fields: [
      toggle('site.showMarquee', 'Ana sayfa: kayan yazı'),
      toggle('site.showIntro', 'Ana sayfa: tanıtım ve sayılar'),
      toggle('site.showRepoCount', 'Ana sayfa: GitHub repo sayısı'),
      toggle('site.showFeatured', 'Ana sayfa: öne çıkan projeler'),
      toggle('site.showServices', 'Ana sayfa: neler yapıyorum'),
      toggle('site.showWhy', 'Ana sayfa: neden birlikte çalışmalıyız'),
      toggle('site.showFinalCta', 'Ana sayfa: sondaki büyük çağrı'),
      toggle('site.showAbout', 'Hakkımda sayfası'),
      toggle('site.showSkills', 'Hakkımda: yetenekler'),
      toggle('site.showEducation', 'Hakkımda: eğitim'),
      toggle('site.showCertificates', 'Hakkımda: sertifikalar'),
      toggle('site.showExperience', 'Deneyim sayfası'),
      toggle('site.showContactForm', 'İletişim: mesaj formu'),
      toggle('site.showEnglish', 'İngilizce'),
      toggle('site.showGerman', 'Almanca'),
    ],
  },
  {
    key: 'menu',
    label: 'Menü ve düğmeler',
    group: 'Genel',
    fields: [
      text('t.nav.home', 'Menü: ana sayfa'),
      text('t.nav.about', 'Menü: hakkımda'),
      text('t.nav.experience', 'Menü: deneyim'),
      text('t.nav.projects', 'Menü: projeler'),
      text('t.nav.contact', 'Menü: iletişim'),
      text('t.nav.cvDownload', 'CV düğmesi'),
      text('t.hero.ctaProjects', 'Giriş: projeler düğmesi'),
      text('t.hero.ctaContact', 'Giriş: iletişim düğmesi'),
      text('t.home.readJourney', 'Tanıtım altındaki bağlantı'),
      text('t.home.viewAllRepos', 'Tüm projeler bağlantısı'),
      text('t.featured.architectureReadme', 'Öne çıkan proje: README düğmesi'),
      text('t.featured.liveDemo', 'Öne çıkan proje: canlı site düğmesi'),
      text('t.featured.liveProduction', 'Öne çıkan proje: canlı rozeti'),
      text('t.featured.readmeMissing', 'Öne çıkan proje: README yoksa'),
      text('t.home.sendMessage', 'Sondaki mesaj düğmesi'),
      text('t.home.copied', 'E-posta kopyalanınca'),
    ],
  },
  {
    key: 'featured',
    label: 'Öne çıkan projeler',
    group: 'Ana sayfa',
    fields: [text('t.home.featuredHeading', 'Bölüm başlığı')],
    list: {
      path: 'featured',
      itemLabel: 'Proje',
      titleField: 'project',
      max: 6,
      fields: [
        { path: 'project', label: 'Proje', kind: 'project', shared: true },
        { path: 'image', label: 'Görsel', kind: 'image', shared: true, hint: 'Boşsa projenin kendi görseli kullanılır' },
        lines('highlights', 'Maddeler', { hint: 'Her satıra bir tane, ilk üçü görünür. Boşsa hazır maddeler kullanılır' }),
      ],
    },
  },
  {
    key: 'hero',
    label: 'Giriş ekranı',
    group: 'Ana sayfa',
    fields: [
      text('t.hero.greetingBadge', 'Üst satır'),
      text('t.hero.titleMain', 'Başlık, ilk satır'),
      text('t.hero.titleAccent', 'Başlık, renkli satır'),
      long('t.hero.bio', 'Kısa tanıtım', { hint: 'Hakkımda sayfasındaki kartta da görünür' }),
    ],
  },
  {
    key: 'intro',
    label: 'Kayan yazı, tanıtım, sayılar',
    group: 'Ana sayfa',
    fields: [
      lines('t.home.marqueeItems', 'Kayan yazı', { hint: 'Her satıra bir tane. Boş bırakırsan bölüm gizlenir' }),
      long('t.home.manifestoTitle', 'Tanıtım başlığı'),
      long('t.home.manifestoBio', 'Tanıtım metni'),
      text('t.home.statRepos', 'Repo sayısının etiketi'),
      text('site.gpa', 'Not ortalaması', { shared: true, hint: 'Boş bırakırsan sayı gizlenir' }),
      text('t.home.statHonors', 'Not ortalamasının etiketi'),
      text('site.algorithmCount', 'Algoritma sayısı', { shared: true, hint: 'Boş bırakırsan sayı gizlenir' }),
      text('t.home.statAlgorithms', 'Algoritma sayısının etiketi'),
    ],
  },
  {
    key: 'services',
    label: 'Neler yapıyorum',
    group: 'Ana sayfa',
    fields: [text('t.home.servicesTitle', 'Bölüm başlığı'), long('t.home.servicesSubtitle', 'Alt metin')],
    list: {
      path: 't.home.services',
      itemLabel: 'Alan',
      titleField: 'title',
      fields: [text('title', 'Başlık'), long('desc', 'Açıklama'), lines('tags', 'Etiketler')],
    },
  },
  {
    key: 'why',
    label: 'Neden birlikte çalışmalıyız',
    group: 'Ana sayfa',
    fields: [text('t.home.whyWorkTitle', 'Bölüm başlığı'), text('t.home.finalCtaTitle', 'Sayfa sonundaki büyük çağrı')],
    list: {
      path: 't.home.whyWorkItems',
      itemLabel: 'Madde',
      titleField: 'title',
      fields: [text('title', 'Başlık'), long('desc', 'Açıklama')],
    },
  },
  {
    key: 'about',
    label: 'Hakkımda yazısı',
    group: 'Hakkımda',
    fields: [
      text('t.about.title', 'Sayfa başlığı'),
      text('t.about.roleBadge', 'Unvan'),
      text('t.hero.statusBadge', 'Fotoğraftaki yeşil noktanın açıklaması'),
      long('t.about.bioP1', '1. paragraf'),
      long('t.about.bioP2', '2. paragraf'),
      long('t.about.bioP3', '3. paragraf'),
      long('t.about.quote', 'Alıntı'),
    ],
  },
  {
    key: 'skills',
    label: 'Yetenekler',
    group: 'Hakkımda',
    fields: [text('t.about.skillsTitle', 'Bölüm başlığı')],
    list: {
      path: 't.about.skillCategories',
      itemLabel: 'Yetenek grubu',
      titleField: 'title',
      fields: [text('title', 'Başlık'), lines('skills', 'Yetenekler')],
    },
  },
  {
    key: 'education',
    label: 'Eğitim',
    group: 'Hakkımda',
    fields: [text('t.about.educationTitle', 'Bölüm başlığı')],
    list: {
      path: 't.about.educationItems',
      itemLabel: 'Eğitim',
      titleField: 'degree',
      fields: [text('degree', 'Bölüm'), text('school', 'Okul'), text('period', 'Yıllar'), text('gpa', 'Not ortalaması'), long('description', 'Açıklama')],
    },
  },
  {
    key: 'certificates',
    label: 'Sertifikalar',
    group: 'Hakkımda',
    fields: [
      text('t.about.certificatesTitle', 'Bölüm başlığı'),
      text('t.about.viewCertificate', 'Belge bağlantısı'),
      text('t.about.verifiedBadge', 'Onay yazısı'),
    ],
    list: {
      path: 't.about.certificateItems',
      itemLabel: 'Sertifika',
      titleField: 'title',
      fields: [
        text('title', 'Ad'),
        text('issuer', 'Veren kurum'),
        text('period', 'Yıl', shared),
        long('description', 'Açıklama'),
        { path: 'file', label: 'Belge (PDF)', kind: 'pdf', shared: true },
      ],
    },
  },
  {
    key: 'experience',
    label: 'Deneyimler',
    group: 'Deneyim',
    fields: [
      text('t.experience.eyebrow', 'Üst satır'),
      text('t.experience.title', 'Sayfa başlığı'),
      long('t.experience.description', 'Sayfanın alt metni'),
    ],
    list: {
      path: 't.experience.items',
      itemLabel: 'Deneyim',
      titleField: 'role',
      fields: [
        text('role', 'Görev'),
        text('company', 'Şirket'),
        text('period', 'Tarih'),
        text('duration', 'Tür (Staj, Aktif...)'),
        text('location', 'Yer'),
        long('description', 'Açıklama'),
        lines('achievements', 'Yaptıklarım'),
        lines('skills', 'Teknolojiler'),
      ],
    },
  },
  {
    key: 'projects',
    label: 'Projeler sayfası yazıları',
    group: 'Projeler',
    fields: [
      text('t.projects.titlePrefix', 'Başlık'),
      text('t.projects.titleHighlight', 'Başlığın renkli kısmı'),
      long('t.projects.subtitle', 'Alt metin'),
      text('t.projects.allFilter', 'Filtre: tümü'),
      text('t.projects.searchPlaceholder', 'Arama kutusu'),
      text('t.projects.noResults', 'Sonuç yoksa'),
      text('t.projects.noResultsHint', 'Sonuç yoksa, alt satır'),
      text('t.projects.clearFilters', 'Filtreleri temizle düğmesi'),
      text('t.projects.code', 'Kart: kod bağlantısı'),
      text('t.projects.readme', 'Kart: README bağlantısı'),
      text('t.projects.demo', 'Kart: canlı site bağlantısı'),
    ],
  },
  {
    key: 'categories',
    label: 'Proje kategorileri',
    group: 'Projeler',
    list: {
      path: 't.categories',
      itemLabel: 'Kategori',
      titleField: 'title',
      fields: [{ path: 'id', label: 'Anahtar', kind: 'id', shared: true }, text('title', 'Ad')],
    },
  },
  {
    key: 'project_page',
    label: 'Proje sayfası yazıları',
    group: 'Projeler',
    fields: [
      text('t.projectPage.back', 'Geri bağlantısı'),
      text('t.projectPage.share', 'Paylaş düğmesi'),
      text('t.projectPage.shared', 'Bağlantı kopyalanınca'),
      text('t.projectPage.code', 'GitHub düğmesi'),
      text('t.projectPage.demo', 'Canlı site düğmesi'),
      text('t.projectPage.stars', 'Yıldız'),
      text('t.projectPage.forks', 'Fork'),
      text('t.projectPage.contents', 'İçindekiler başlığı'),
      text('t.projectPage.loading', 'Yüklenirken'),
      text('t.projectPage.noReadme', 'README yoksa'),
      text('t.projectPage.copyCode', 'Kod kutusu: kopyala'),
      text('t.projectPage.codeCopied', 'Kod kutusu: kopyalanınca'),
      text('t.projectPage.imageError', 'README görseli yüklenemezse'),
      text('t.projectPage.diagramError', 'README diyagramı çizilemezse'),
      text('t.projectPage.notFoundTitle', 'Proje yoksa, başlık'),
      text('t.projectPage.notFoundDesc', 'Proje yoksa, açıklama'),
      text('t.projectPage.loadError', 'Yüklenemezse'),
    ],
  },
  {
    key: 'contact',
    label: 'İletişim, CV ve bağlantılar',
    group: 'İletişim',
    fields: [
      text('site.email', 'E-posta', { shared: true, required: true }),
      text('site.phone', 'Telefon', { shared: true, hint: 'Boş bırakılan telefon, CV ve bağlantılar sitede gösterilmez' }),
      { path: 'site.cv', label: 'CV (PDF)', kind: 'pdf', shared: true },
      { path: 'site.github', label: 'GitHub adresi', kind: 'url', shared: true, hint: 'Projeler de her gün bu hesaptan çekilir' },
      { path: 'site.linkedin', label: 'LinkedIn adresi', kind: 'url', shared: true },
      text('t.contact.title', 'İletişim sayfası başlığı'),
      long('t.contact.subtitle', 'İletişim sayfası alt metni'),
      long('t.footer.description', 'Sayfa altındaki tanıtım'),
    ],
  },
  {
    key: 'contact_form',
    label: 'İletişim formu yazıları',
    group: 'İletişim',
    fields: [
      text('t.contact.emailCardTitle', 'E-posta kartı'),
      text('t.contact.phoneCardTitle', 'Telefon kartı'),
      text('t.contact.linkedinCardTitle', 'LinkedIn kartı'),
      text('t.contact.copy', 'Kopyala'),
      text('t.contact.copied', 'Kopyalanınca'),
      text('t.contact.callNow', 'Ara'),
      text('t.contact.viewProfile', 'Profili gör'),
      text('t.contact.nameLabel', 'Ad alanı'),
      text('t.contact.namePlaceholder', 'Ad alanı, örnek'),
      text('t.contact.nameRequired', 'Ad boşsa'),
      text('t.contact.emailLabel', 'E-posta alanı'),
      text('t.contact.emailPlaceholder', 'E-posta alanı, örnek'),
      text('t.contact.emailRequired', 'E-posta boşsa'),
      text('t.contact.emailInvalid', 'E-posta hatalıysa'),
      text('t.contact.messageLabel', 'Mesaj alanı'),
      text('t.contact.messagePlaceholder', 'Mesaj alanı, örnek'),
      text('t.contact.messageRequired', 'Mesaj boşsa'),
      text('t.contact.messageMin', 'Mesaj kısaysa'),
      text('t.contact.sendButton', 'Gönder düğmesi'),
      text('t.contact.sending', 'Gönderilirken'),
      text('t.contact.successTitle', 'Gönderilince, başlık'),
      text('t.contact.successDesc', 'Gönderilince, açıklama'),
      text('t.contact.saveFailed', 'Gönderilemezse'),
      text('t.contact.sendAnother', 'Yeni mesaj düğmesi'),
      text('t.contact.mailSubject', 'Açılan e-postanın konusu'),
    ],
  },
  {
    key: 'footer',
    label: 'Sayfa altı ve hata sayfası',
    group: 'Genel',
    fields: [
      text('t.footer.quickLinks', 'Sayfa altı: bağlantılar başlığı'),
      text('t.footer.connect', 'Sayfa altı: iletişim başlığı'),
      text('t.footer.rights', 'Sayfa altı: telif yazısı'),
      text('t.notFound.eyebrow', 'Hata sayfası: üst satır'),
      text('t.notFound.title', 'Hata sayfası: başlık'),
      text('t.notFound.desc', 'Hata sayfası: açıklama'),
      text('t.notFound.back', 'Hata sayfası: düğme'),
      text('t.pageError.title', 'Sayfa yüklenemezse: başlık'),
      text('t.pageError.desc', 'Sayfa yüklenemezse: açıklama'),
      text('t.pageError.retry', 'Sayfa yüklenemezse: düğme'),
    ],
  },
];

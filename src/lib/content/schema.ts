/**
 * Panelden düzenlenebilen içerik. Bir alanı panele eklemek için buraya yazmak yeterlidir:
 * form, kaydetme ve sitede gösterme bu tanımdan üretilir.
 *
 * `path`: `t.` ile başlayan yollar translations.ts'teki metin, `site.` ile başlayanlar constants/site.ts'teki bilgidir.
 * Bölüm anahtarları sunucuda da tanımlıdır: backend/app/services/content.py (PUBLIC_KEYS).
 */
export type FieldKind = 'text' | 'long' | 'lines' | 'url' | 'pdf' | 'image' | 'project';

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

export const SECTIONS: Section[] = [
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
      text('t.about.roleBadge', 'Unvan'),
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
    fields: [long('t.experience.description', 'Sayfanın alt metni')],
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
      { path: 'site.github', label: 'GitHub adresi', kind: 'url', shared: true },
      { path: 'site.linkedin', label: 'LinkedIn adresi', kind: 'url', shared: true },
      text('t.contact.title', 'İletişim sayfası başlığı'),
      long('t.contact.subtitle', 'İletişim sayfası alt metni'),
      long('t.footer.description', 'Sayfa altındaki tanıtım'),
    ],
  },
];

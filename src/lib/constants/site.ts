/** Hazır kimlik bilgileri. Sayfalar bunu değil, panelde değiştirilenleri de içeren `useTranslation().site`ı kullanır. */
export const SITE = {
  name: 'Ömer Abalı',
  initials: 'ÖA',
  role: 'AI Engineer · Mobile & Full-Stack Developer',
  titleBadge: 'AI ENGINEER · MOBILE & FULL-STACK',
  statusBadge: 'YENİ PROJELER İÇİN UYGUN',
  bio: 'Machine Learning ve Derin Öğrenme modellerini Flutter ile akıcı mobil uygulamalara, React ve FastAPI ile modern Full-Stack web platformlarına dönüştüren; AI Engineering ve Full-Stack Developer olarak ilerlemeyi hedefleyen Yazılım Mühendisi.',
  shortBio: 'Machine Learning, Derin Öğrenme, Flutter ve React / FastAPI mimarileriyle AI Engineering & Full-Stack geliştirmede uzmanlaşan yazılım mühendisi.',
  email: 'omerabali09@gmail.com',
  phone: '+90 533 378 17 34',
  phoneHref: '+905333781734',
  location: 'Kırklareli / İstanbul',
  /** Güncel CV dosyası (public/Ömer Abalı Cv.pdf) */
  cv: '/Ömer Abalı Cv.pdf',
  cvDownloadName: 'Ömer Abalı Cv.pdf',
  github: 'https://github.com/omerabali',
  linkedin: 'https://linkedin.com/in/omerabali',
  gpa: '3.62',
  algorithmCount: '400+',
} as const;

export const NAV_ITEMS = [
  { label: 'Ana Sayfa', path: '/' },
  { label: 'Hakkımda', path: '/about' },
  { label: 'Deneyim', path: '/experience' },
  { label: 'Projeler', path: '/projects' },
  { label: 'İletişim', path: '/contact' },
] as const;


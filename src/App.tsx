import React, { Suspense, useEffect } from 'react';
import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { LanguageProvider, useTranslation } from './lib/i18n/LanguageContext';
import { fileUrl } from './lib/apiClient';
import { setPageIcon, setPageMeta } from './lib/pageMeta';
import { lazyPage } from './lib/lazyPage';
import { Navbar } from './components/layout/Navbar';
import { Footer } from './components/layout/Footer';
import { HomePage } from './pages/HomePage';
import { AboutPage } from './pages/AboutPage';
import { ExperiencePage } from './pages/ExperiencePage';
import { ProjectsPage } from './pages/ProjectsPage';
import { ContactPage } from './pages/ContactPage';
import { NotFoundPage } from './pages/NotFoundPage';

// README çizen iki sayfa, sitenin geri kalanından daha çok kod ister; yalnızca açılınca indirilir
const loadProjectDetailPage = () => import('./pages/ProjectDetailPage').then((m) => m.ProjectDetailPage);
const ProjectDetailPage = lazyPage(loadProjectDetailPage);
const AdminPage = lazyPage(() => import('./pages/AdminPage').then((m) => m.AdminPage));

/** Rota değişiminde sayfayı başa alır. */
const ScrollToTop: React.FC = () => {
  const { pathname } = useLocation();

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior });
  }, [pathname]);

  return null;
};

const AppContent: React.FC = () => {
  const { t, site } = useTranslation();
  const location = useLocation();
  const isAdmin = location.pathname.startsWith('/admin');

  // Sekme başlığı ve arama açıklaması; proje sayfası ile panel kendi başlığını yazar
  const ownsTitle = isAdmin || /^\/projects\/./.test(location.pathname);
  useEffect(() => {
    if (!ownsTitle) setPageMeta(t.seo.title, t.seo.description);
  }, [ownsTitle, t.seo.title, t.seo.description]);

  useEffect(() => {
    if (site.favicon) setPageIcon(fileUrl(site.favicon));
  }, [site.favicon]);

  // İlk sayfa çizildikten sonra proje sayfasını arka planda indir: tıklayan beklemesin
  useEffect(() => {
    const timer = setTimeout(() => loadProjectDetailPage().catch(() => {}), 3000);
    return () => clearTimeout(timer);
  }, []);

  return (
    <div className={`flex min-h-screen flex-col bg-paper text-ink selection:bg-accent-solid selection:text-white transition-colors duration-200 ${isAdmin ? '' : 'site'}`}>
      {/* Klavye ve ekran okuyucu kullanıcıları için içeriğe atlama */}
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-60 focus:rounded-full focus:bg-ink focus:px-5 focus:py-2.5 focus:text-paper"
      >
        {t.nav.skipToContent}
      </a>

      {/* Admin rotasında normal site navbar ve footer'ı gizle */}
      {!isAdmin && <Navbar />}

      <main id="main" className="flex-1">
        {/* key: tıklanınca bekleme göstergesi hemen çıksın; yoksa sayfa inene kadar eskisi ekranda kalır */}
        <Suspense
          key={location.pathname}
          fallback={<Loader2 className="mx-auto my-20 h-8 w-8 animate-spin text-accent" />}
        >
          <Routes>
            <Route path="/" element={<HomePage />} />
            {site.showAbout === 'on' && <Route path="/about" element={<AboutPage />} />}
            {site.showExperience === 'on' && <Route path="/experience" element={<ExperiencePage />} />}
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/projects/:slug" element={<ProjectDetailPage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route path="/contact" element={<ContactPage />} />
            {/* Eski stack yolunu Hakkımda sayfasına yönlendir veya göster */}
            {site.showAbout === 'on' && <Route path="/stack" element={<AboutPage />} />}
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </Suspense>
      </main>

      {!isAdmin && <Footer />}
    </div>
  );
};

function App() {
  return (
    <LanguageProvider>
      <BrowserRouter basename={import.meta.env.BASE_URL}>
        <ScrollToTop />
        <AppContent />
      </BrowserRouter>
    </LanguageProvider>
  );
}

export default App;

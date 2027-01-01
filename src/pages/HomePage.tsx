import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Copy,
  Mail,
} from 'lucide-react';
import { API_BASE } from '../lib/apiClient';
import { useProjects } from '../lib/hooks/useProjects';
import { pickFeatured } from '../lib/content/content';
import { useTranslation } from '../lib/i18n/LanguageContext';
import { CountUp } from '../components/ui/CountUp';
import { Reveal } from '../components/ui/Reveal';
import { Skeleton } from '../components/ui/Skeleton';
import { Hero } from '../components/ui/Hero';
import { Marquee } from '../components/ui/Marquee';
import { FeaturedProjectCard } from '../components/ui/ProjectCards';

export const HomePage: React.FC = () => {
  const { projects, loading, total } = useProjects();
  const { t, site, featured: picks, contentReady, language } = useTranslation();
  const [copiedEmail, setCopiedEmail] = useState(false);

  // Ana sayfa açılır açılmaz API'yi uyandır (Render cold start)
  useEffect(() => {
    const ctrl = new AbortController();
    const url = `${API_BASE}/api/health`;
    fetch(url, { signal: ctrl.signal, headers: { Accept: 'application/json' } }).catch(() => {});
    return () => ctrl.abort();
  }, []);

  const handleCopyEmail = (e: React.MouseEvent) => {
    e.preventDefault();
    navigator.clipboard.writeText(site.email);
    setCopiedEmail(true);
    setTimeout(() => setCopiedEmail(false), 2500);
  };

  const featured = useMemo(() => pickFeatured(projects, picks, language), [projects, picks, language]);
  const gpa = Number(site.gpa.replace(',', '.'));

  return (
    <div className="flex flex-col gap-24 sm:gap-32 pb-16 w-full overflow-x-hidden">
      {/* -------------------------------------------------------------------
          1. GİRİŞ EKRANI
      ------------------------------------------------------------------- */}
      <section className="w-full">
        <Hero />
      </section>

      {/* -------------------------------------------------------------------
          2. KAYAN YAZI (MARQUEE) — GERÇEK TEKNİK ALTYAPI (DİNAMİK ÇEVİRİ)
      ------------------------------------------------------------------- */}
      {site.showMarquee === 'on' && t.home.marqueeItems.length > 0 && (
        <section className="w-full -my-8">
          <Marquee items={t.home.marqueeItems} />
        </section>
      )}

      {/* -------------------------------------------------------------------
          3. HAKKIMDA & MÜHENDİSLİK FELSEFESİ (ÖMER ABALI KİMLİĞİ)
      ------------------------------------------------------------------- */}
      {site.showIntro === 'on' && (<section className="shell">
        <Reveal>
          <div className="border-t border-rule pt-12">
            <div className="grid grid-cols-1 gap-12 lg:grid-cols-12 lg:gap-16 items-start">
              {/* Sol Kolon: Manifesto Cümlesi */}
              <div className="lg:col-span-6">
                <h2 className="font-display text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-ink">
                  {t.home.manifestoTitle}
                </h2>
                {site.showAbout === 'on' && <div className="mt-8">
                  <Link
                    to="/about"
                    className="group inline-flex items-center gap-2 font-mono text-xs font-bold uppercase tracking-wider text-ink hover:text-accent transition-colors"
                  >
                    <span>{t.home.readJourney}</span>
                    <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-1" />
                  </Link>
                </div>}
              </div>

              {/* Sağ Kolon: Anlatı + Saf Tipografik İstatistikler */}
              <div className="lg:col-span-6 flex flex-col justify-between">
                <p className="text-base sm:text-lg leading-relaxed text-ink-2 font-normal">
                  {t.home.manifestoBio}
                </p>

                {/* Temiz Tipografik Sayılar */}
                <div className="mt-12 grid grid-cols-3 gap-6 sm:gap-10 border-t border-rule pt-8">
                  {site.showRepoCount === 'on' && <div>
                    <div className="font-display text-3xl sm:text-5xl font-black text-ink tracking-tight">
                      {total === null ? <Skeleton className="h-10 w-16" /> : <CountUp end={total} />}
                    </div>
                    <span className="font-mono text-[11px] text-ink-3 uppercase tracking-wider block mt-1 font-semibold">
                      {/* Türkçe sayfada büyük harfe çevrilirken "GİTHUB" olmasın */}
                      {t.home.statRepos.split(/(GitHub)/).map((part) => (part === 'GitHub' ? <span key={part} lang="en">{part}</span> : part))}
                    </span>
                  </div>}

                  {site.gpa && (
                    <div>
                      <div className="font-display text-3xl sm:text-5xl font-black text-ink tracking-tight">
                        {Number.isFinite(gpa) ? <CountUp end={gpa} decimals={2} /> : site.gpa}
                      </div>
                      <span className="font-mono text-[11px] text-ink-3 uppercase tracking-wider block mt-1 font-semibold">
                        {t.home.statHonors}
                      </span>
                    </div>
                  )}

                  {site.algorithmCount && (
                    <div>
                      <div className="font-display text-3xl sm:text-5xl font-black text-ink tracking-tight">
                        {site.algorithmCount}
                      </div>
                      <span className="font-mono text-[11px] text-ink-3 uppercase tracking-wider block mt-1 font-semibold">
                        {t.home.statAlgorithms}
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </Reveal>
      </section>)}

      {/* -------------------------------------------------------------------
          4. SEÇİLMİŞ ÇALIŞMALAR (PROJELER)
      ------------------------------------------------------------------- */}
      {site.showFeatured === 'on' && (featured.length > 0 || loading || !contentReady) && (
        <section className="shell">
          <Reveal>
            <div className="border-t border-rule pt-12">
              <div className="flex flex-wrap items-end justify-between gap-4 mb-12">
                <div>
                  <h2 className="font-display text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-ink">
                    {t.home.featuredHeading}
                  </h2>
                </div>

                <Link
                  to="/projects"
                  className="group inline-flex items-center gap-2 font-mono text-xs font-bold uppercase tracking-wider text-ink hover:text-accent transition-colors"
                >
                  <span>{t.home.viewAllRepos}{total !== null && ` (${total})`}</span>
                  <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-1" />
                </Link>
              </div>

              {/* Üç sütunlu proje kartları */}
              <div className="grid grid-cols-1 gap-8 md:grid-cols-2 lg:grid-cols-3">
                {loading || !contentReady
                  ? Array.from({ length: 3 }).map((_, i) => (
                      <div key={i} className="neo-card min-h-[380px] p-6">
                        <Skeleton className="h-48 w-full" />
                        <Skeleton className="mt-6 h-6 w-2/3" />
                        <Skeleton className="mt-3 h-16 w-full" />
                      </div>
                    ))
                  : featured.map((project) => <FeaturedProjectCard key={project.slug || project.name} project={project} />)}
              </div>
            </div>
          </Reveal>
        </section>
      )}

      {/* -------------------------------------------------------------------
          5. UZMANLIK ALANLARI VE HİZMETLER
      ------------------------------------------------------------------- */}
      {site.showServices === 'on' && t.home.services.length > 0 && (
        <section className="shell">
          <Reveal>
            <div className="border-t border-rule pt-12">
              <h2 className="font-display text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-ink">
                {t.home.servicesTitle}
              </h2>
              <p className="mt-3 max-w-xl text-sm sm:text-base text-ink-2">
                {t.home.servicesSubtitle}
              </p>

              {/* Numaralandırılmış Editoryal Izgara */}
              <div className="mt-12 grid grid-cols-1 md:grid-cols-2 gap-x-16 gap-y-12 border-t border-rule pt-10">
                {t.home.services.map((service, sIdx) => (
                  <div key={sIdx} className="flex flex-col justify-between border-b border-rule/50 pb-8">
                    <div>
                      <h3 className="font-display text-2xl font-bold text-ink">
                        {service.title}
                      </h3>
                      <p className="mt-3 text-sm leading-relaxed text-ink-2">
                        {service.desc}
                      </p>
                    </div>
                    <div className="mt-6 flex flex-wrap gap-2">
                      {service.tags.map((tag) => (
                        <span key={tag} lang="en" className="font-mono text-[11px] text-ink-3 uppercase tracking-wider font-semibold">
                          #{tag}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </Reveal>
        </section>
      )}

      {/* -------------------------------------------------------------------
          6. NEDEN BİRLİKTE ÇALIŞMALIYIZ (ÇALIŞMA PRENSİPLERİ)
      ------------------------------------------------------------------- */}
      {site.showWhy === 'on' && t.home.whyWorkItems.length > 0 && (
        <section className="shell">
          <Reveal>
            <div className="border-t border-rule pt-12">
              <h2 className="font-display text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-ink">
                {t.home.whyWorkTitle}
              </h2>

              <div className="mt-12 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-8">
                {t.home.whyWorkItems.map((item, i) => (
                  <div key={i} className="border-l border-rule pl-5">
                    <span className="font-mono text-xs text-ink-3 font-bold">{String(i + 1).padStart(2, '0')}</span>
                    <h4 className="mt-2 font-display text-lg font-semibold text-ink">
                      {item.title}
                    </h4>
                    <p className="mt-2 text-xs leading-relaxed text-ink-2">
                      {item.desc}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </Reveal>
        </section>
      )}

      {/* -------------------------------------------------------------------
          7. BÜYÜK FİNAL ÇAĞRISI (İLETİŞİM)
      ------------------------------------------------------------------- */}
      {site.showFinalCta === 'on' && (<section className="shell">
        <Reveal>
          <div className="border-t border-rule pt-16 sm:pt-24 pb-16">
            {/* Büyük Tipografik Çağrı */}
            <div>
              <h2 className="font-display text-4xl sm:text-6xl lg:text-7xl xl:text-8xl font-black text-ink tracking-tighter uppercase">
                {t.home.finalCtaTitle}
              </h2>
            </div>

            {/* Tek Tıkla E-posta Kopyalama & Aksiyonlar */}
            <div className="mt-10 sm:mt-12 flex flex-wrap items-center gap-4">
              <button
                type="button"
                onClick={handleCopyEmail}
                className="group relative inline-flex items-center gap-3 rounded-2xl border border-rule bg-surface px-6 py-4 font-mono text-sm sm:text-base font-bold text-ink shadow-md hover:border-ink hover:bg-surface-hover active:scale-98 transition-all cursor-pointer"
              >
                <Mail className="h-4 w-4 text-accent" />
                <span>{site.email}</span>
                {copiedEmail ? (
                  <span className="inline-flex items-center gap-1 text-xs text-emerald-600 font-semibold">
                    <Check className="h-3.5 w-3.5" /> {t.home.copied}
                  </span>
                ) : (
                  <Copy className="h-3.5 w-3.5 text-ink-3 group-hover:text-ink transition-colors" />
                )}
              </button>

              <Link
                to="/contact"
                className="inline-flex items-center gap-2 rounded-2xl bg-ink px-8 py-4 font-display text-sm sm:text-base font-bold text-paper shadow-xl hover:opacity-90 active:scale-98 transition-all"
              >
                <span>{t.home.sendMessage}</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </Reveal>
      </section>)}
    </div>
  );
};

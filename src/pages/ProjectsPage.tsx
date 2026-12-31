import React, { useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import { useProjects } from '../lib/hooks/useProjects';
import { Reveal } from '../components/ui/Reveal';
import { Skeleton } from '../components/ui/Skeleton';
import { ProjectCard } from '../components/ui/ProjectCards';
import { useTranslation } from '../lib/i18n/LanguageContext';
import { findCategory, getLocalizedProject } from '../lib/i18n/projectLocalizer';
const ALL = 'all';

export const ProjectsPage: React.FC = () => {
  const { projects, loading } = useProjects();
  const { t, language } = useTranslation();
  const [category, setCategory] = useState<string>(ALL);
  const [query, setQuery] = useState('');
  const localizedProjects = useMemo(() => {
    return projects.map((p) => getLocalizedProject(p, language));
  }, [projects, language]);

  const filtered = useMemo(() => {
    const q = query.trim().toLocaleLowerCase(language === 'tr' ? 'tr' : 'en');

    const result = localizedProjects.filter((p) => {
      // 1. Kategori Kontrolü
      const projectCategory = findCategory(p.category, t.categories);
      if (category !== ALL && projectCategory?.id !== category) {
        return false;
      }

      if (!q) return true;

      // 2. Akıllı Arama Kontrolü
      const name = (p.name || '').toLocaleLowerCase('en');
      const displayName = (p.display_name || '').toLocaleLowerCase(language === 'tr' ? 'tr' : 'en');
      const slug = (p.slug || '').toLocaleLowerCase('en');
      const tech = (p.tech_stack || []).map((x) => x.toLocaleLowerCase('en'));
      const catLocalized = (projectCategory?.title || '').toLocaleLowerCase(language === 'tr' ? 'tr' : 'en');

      // A) İsim veya Başlık doğrudan eşleşmesi (örn: "me" yazınca repo adı "Me" olan proje anında eşleşir)
      if (name === q || slug === q || displayName === q) return true;
      if (name.includes(q) || slug.includes(q) || displayName.includes(q)) return true;

      // B) Teknoloji veya Kategori eşleşmesi (örn: "react", "dart", "python")
      if (tech.some((t) => t.includes(q)) || catLocalized.includes(q)) return true;

      // C) Sadece 3 harften uzun aramalarda açıklama/README metnine bak
      // (Böylece 2 harfli "me" arandığında "değerlendirme" veya "geliştirme" gibi kelimeler yanlışlıkla eşleşmez!)
      if (q.length > 2) {
        const desc = (p.description || '').toLocaleLowerCase(language === 'tr' ? 'tr' : 'en');
        const readme = (p.readme_summary || '').toLocaleLowerCase(language === 'tr' ? 'tr' : 'en');
        if (desc.includes(q) || readme.includes(q)) return true;
      }

      return false;
    });

    return result.sort((a, b) => {
      // Arama yapılıyorsa tam isim eşleşenleri (örn: "Me") listenin en tepesine al
      if (q) {
        const aExact = a.name?.toLowerCase() === q || a.slug?.toLowerCase() === q;
        const bExact = b.name?.toLowerCase() === q || b.slug?.toLowerCase() === q;
        if (aExact && !bExact) return -1;
        if (!aExact && bExact) return 1;

        const aStarts = a.name?.toLowerCase().startsWith(q) || a.display_name?.toLowerCase().startsWith(q);
        const bStarts = b.name?.toLowerCase().startsWith(q) || b.display_name?.toLowerCase().startsWith(q);
        if (aStarts && !bStarts) return -1;
        if (!aStarts && bStarts) return 1;
      }

      const orderA = a.sort_order ?? 9999;
      const orderB = b.sort_order ?? 9999;
      if (orderA !== orderB) return orderA - orderB;
      const timeA = new Date(a.updated_at || a.created_at || 0).getTime();
      const timeB = new Date(b.updated_at || b.created_at || 0).getTime();
      return timeB - timeA;
    });
  }, [localizedProjects, t.categories, category, query, language]);

  return (
    <div className="shell py-12 md:py-16">
      {/* -------------------------------------------------------------------
          BAŞLIK & AÇIKLAMA (i18n Destekli Başlık)
      ------------------------------------------------------------------- */}
      <div className="mx-auto max-w-2xl text-center">
        <Reveal>
          <h1 className="font-display text-4xl font-extrabold tracking-tight text-ink md:text-5xl">
            {t.projects.titlePrefix}{' '}
            <span className="text-accent">{t.projects.titleHighlight}</span>
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-ink-2 md:text-base">
            {t.projects.subtitle}
          </p>
        </Reveal>
      </div>

      {/* -------------------------------------------------------------------
          FİLTRE & ARAMA ÇUBUĞU
      ------------------------------------------------------------------- */}
      <div className="mt-12 flex flex-col items-center justify-between gap-4 border-b border-rule pb-6 sm:flex-row sm:flex-wrap lg:flex-nowrap">
        {/* Kategori Butonları */}
        <div
          role="group"
          aria-label="Kategori filtresi"
          className="flex flex-wrap items-center gap-2"
        >
          {[{ id: ALL, title: t.projects.allFilter }, ...t.categories].map(({ id: cat, title: label }) => {
            const active = category === cat;
            return (
              <button
                key={cat}
                type="button"
                aria-pressed={active}
                onClick={() => setCategory(cat)}
                className={`rounded-xl px-4 py-2 text-xs font-semibold transition-all cursor-pointer ${
                  active
                    ? 'bg-accent-solid text-white shadow-xs'
                    : 'border border-rule bg-surface text-ink-2 hover:border-ink hover:text-ink'
                }`}
              >
                {label}
              </button>
            );
          })}
        </div>

        {/* Arama Kutusu */}
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-3" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t.projects.searchPlaceholder}
            aria-label={t.projects.searchPlaceholder}
            className="w-full rounded-xl border border-rule bg-surface py-2 pl-10 pr-4 text-xs text-ink placeholder:text-ink-3 transition-colors focus:border-accent focus:outline-none"
          />
        </div>
      </div>

      {/* -------------------------------------------------------------------
          PROJE KARTLARI IZGARASI
      ------------------------------------------------------------------- */}
      <div className="mt-10">
        {loading ? (
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="neo-card p-6">
                <Skeleton className="h-6 w-3/4" />
                <Skeleton className="mt-3 h-16 w-full" />
                <Skeleton className="mt-8 h-5 w-1/2" />
              </div>
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <div className="neo-card p-12 text-center">
            <p className="text-base font-bold text-ink">{t.projects.noResults}</p>
            <p className="mt-1 text-xs text-ink-2">{t.projects.noResultsHint}</p>
            <button
              onClick={() => {
                setCategory(ALL);
                setQuery('');
              }}
              className="mt-4 rounded-xl border border-rule bg-surface px-4 py-2 text-xs font-semibold text-ink"
            >
              {t.projects.clearFilters}
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((project) => (
              <ProjectCard key={project.slug || project.name} project={project} />
            ))}
          </div>
        )}
      </div>

    </div>
  );
};

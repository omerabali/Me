import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { fileUrl } from '../../lib/apiClient';
import { useTranslation } from '../../lib/i18n/LanguageContext';

/** Giriş ekranı: solda unvan ve düğmeler, sağda portre. */
export const Hero: React.FC = () => {
  const { t, site } = useTranslation();

  return (
    <div className="relative flex min-h-[calc(100svh-5rem)] w-full flex-col justify-center overflow-hidden px-6 py-8 sm:px-10 lg:px-16">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(closest-side,color-mix(in_srgb,var(--color-accent)_7%,transparent),transparent)]" />

      <div className="relative z-10 mx-auto grid w-full max-w-[1520px] grid-cols-1 items-center gap-8 lg:grid-cols-12 lg:gap-12">
        <div className="flex flex-col items-start lg:col-span-7">
          <div className="mb-4 inline-flex items-center gap-2.5 rounded-full border border-rule-strong/70 bg-surface/90 px-3.5 py-1.5 text-ink">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            <span className="font-mono text-[11px] font-semibold uppercase tracking-wider sm:text-xs">{t.hero.greetingBadge}</span>
          </div>

          <h1 className="font-display text-4xl font-black uppercase tracking-tighter text-ink sm:text-6xl lg:text-7xl xl:text-8xl">
            {t.hero.titleMain}
            <br />
            <span className="bg-linear-to-r from-ink via-accent to-accent-deep bg-clip-text text-transparent dark:via-[#ab5c71] dark:to-accent">
              {t.hero.titleAccent}
            </span>
          </h1>

          <p className="mt-4 max-w-xl text-sm font-medium leading-relaxed text-ink-2 sm:mt-6 sm:text-base">{t.hero.bio}</p>

          <div className="mt-6 flex flex-wrap items-center gap-2.5 sm:mt-8 sm:gap-4">
            <Link
              to="/projects"
              className="inline-flex items-center gap-2 rounded-full bg-ink px-4 py-3 font-display text-xs font-bold text-paper shadow-xl transition-opacity hover:opacity-90 sm:px-7 sm:py-3.5 sm:text-sm"
            >
              <span>{t.hero.ctaProjects}</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/contact"
              className="inline-flex items-center rounded-full border border-rule-strong bg-surface/70 px-4 py-3 font-display text-xs font-bold text-ink shadow-xs transition-colors hover:border-ink sm:px-6 sm:py-3.5 sm:text-sm"
            >
              {t.hero.ctaContact}
            </Link>
          </div>
        </div>

        {site.heroImage && (
          <div className="flex justify-center lg:col-span-5 lg:justify-end">
            <div className="portrait relative aspect-square h-[260px] sm:h-[360px] lg:h-[480px] xl:h-[520px]">
              <img
                src={fileUrl(site.heroImage)}
                alt={site.name}
                width={1040}
                height={1040}
                decoding="async"
                fetchPriority="high"
                className="h-full w-full object-contain object-bottom"
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

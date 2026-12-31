import React, { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { fetchSiteContent } from '../apiClient';
import { buildSite, type ContentDocs, type SiteModel } from '../content/content';
import { FALLBACK_AFTER_MS } from '../showWithFallback';
import type { Language } from './translations';

interface LanguageContextType extends SiteModel {
  language: Language;
  setLanguage: (lang: Language) => void;
  /** Panel içeriği geldi ya da beklemekten vazgeçildi */
  contentReady: boolean;
  /** Panelde kaydedilen içeriği sayfaya hemen yansıtır */
  setContent: (docs: ContentDocs) => void;
}

const LanguageContext = createContext<LanguageContextType | undefined>(undefined);

const STORAGE_KEY = 'omerabali_portfolio_lang';
const CONTENT_KEY = 'omerabali_portfolio_content';

/** Son görülen içerik: tekrar gelen ziyaretçi, sunucu uyurken de güncel metni görür. */
function readSavedContent(): ContentDocs {
  try {
    const saved = JSON.parse(localStorage.getItem(CONTENT_KEY) || '{}');
    return saved && typeof saved === 'object' ? saved : {};
  } catch {
    return {};
  }
}

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [chosen, setLanguageState] = useState<Language>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === 'tr' || saved === 'en' || saved === 'de') {
        return saved;
      }
    } catch {
      // Ignore localStorage errors
    }
    return 'tr';
  });

  const [docs, setDocs] = useState<ContentDocs>(readSavedContent);
  const [contentReady, setContentReady] = useState(false);

  const setContent = (next: ContentDocs) => {
    setDocs(next);
    try {
      localStorage.setItem(CONTENT_KEY, JSON.stringify(next));
    } catch {
      // Ignore localStorage errors
    }
  };

  useEffect(() => {
    let active = true;
    const giveUp = setTimeout(() => setContentReady(true), FALLBACK_AFTER_MS);
    fetchSiteContent()
      .then((next) => active && setContent(next))
      .catch((err) => console.warn('Panel içeriği alınamadı, son bilinen içerik gösteriliyor:', err))
      .finally(() => active && setContentReady(true));
    return () => {
      active = false;
      clearTimeout(giveUp);
    };
  }, []);

  const setLanguage = (lang: Language) => {
    setLanguageState(lang);
    try {
      localStorage.setItem(STORAGE_KEY, lang);
      document.documentElement.lang = lang;
    } catch {
      // Ignore localStorage errors
    }
  };

  // Panelden kapatılan dili seçmiş ziyaretçi Türkçe görür
  const language = useMemo<Language>(() => {
    const { site } = buildSite(docs, 'tr');
    return (chosen === 'en' && site.showEnglish === 'off') || (chosen === 'de' && site.showGerman === 'off') ? 'tr' : chosen;
  }, [docs, chosen]);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const model = useMemo(() => buildSite(docs, language), [docs, language]);

  const value: LanguageContextType = {
    ...model,
    contentReady,
    setContent,
    language,
    setLanguage,
  };

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
};

export const useTranslation = (): LanguageContextType => {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error('useTranslation must be used within a LanguageProvider');
  }
  return context;
};

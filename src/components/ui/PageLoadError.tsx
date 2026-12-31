import React from 'react';
import { useTranslation } from '../../lib/i18n/LanguageContext';
import { buttonStyles } from '../../lib/utils/buttonStyles';

/** Sayfanın kodu indirilemediğinde gösterilir (bkz. lib/lazyPage.ts). */
export const PageLoadError: React.FC = () => {
  const { t } = useTranslation();

  return (
    <div role="alert" className="shell flex min-h-[60vh] flex-col items-start justify-center py-24">
      <h1 className="text-h1 text-ink">{t.pageError.title}</h1>
      <p className="measure mt-5 text-lead text-ink-2">{t.pageError.desc}</p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className={`mt-10 ${buttonStyles('primary', 'md')}`}
      >
        {t.pageError.retry}
      </button>
    </div>
  );
};

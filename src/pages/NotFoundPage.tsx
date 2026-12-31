import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { useTranslation } from '../lib/i18n/LanguageContext';
import { buttonStyles } from '../lib/utils/buttonStyles';

export const NotFoundPage: React.FC = () => {
  const text = useTranslation().t.notFound;

  return (
    <div className="shell flex min-h-[60vh] flex-col justify-center py-24">
      <p className="font-mono text-micro uppercase text-ink-3">{text.eyebrow}</p>

      <h1 className="mt-5 text-h1 text-ink">{text.title}</h1>

      <p className="measure mt-5 text-lead text-ink-2">
        {text.desc}
      </p>

      <div className="mt-10">
        <Link to="/" className={buttonStyles('primary', 'md')}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>{text.back}</span>
        </Link>
      </div>
    </div>
  );
};

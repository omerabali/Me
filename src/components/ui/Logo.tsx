import React from 'react';
import { fileUrl } from '../../lib/apiClient';
import { useTranslation } from '../../lib/i18n/LanguageContext';
// public/logo-3d-transparent.png'nin küçültülmüş hâli (160 px): ekranda en fazla ~44 px çizilir
import logo from '../../assets/logo.webp';

interface LogoProps {
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export const Logo: React.FC<LogoProps> = ({ size = 'md', className = '' }) => {
  const { site } = useTranslation();
  const dimensions = {
    sm: 'h-6 w-6',
    md: 'h-8 w-8',
    lg: 'h-10 w-10',
  }[size];

  return (
    <div
      className={`group relative flex items-center justify-center select-none perspective-500 cursor-pointer ${className}`}
      style={{ perspective: 600 }}
    >
      {/* 360 Derece Kendi Etrafında Dönen Şeffaf 3D Monogram Logo */}
      <img
        src={site.logo ? fileUrl(site.logo) : logo}
        alt="Logo"
        className={`${dimensions} object-contain filter drop-shadow-xs transition-all duration-700 ease-in-out group-hover:[transform:rotateY(360deg)_scale(1.1)] group-hover:drop-shadow-md`}
        style={{ transformStyle: 'preserve-3d' }}
      />
    </div>
  );
};

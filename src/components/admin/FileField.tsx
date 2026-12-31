import React, { useId, useRef, useState } from 'react';
import { ExternalLink, Upload, X } from 'lucide-react';
import { fileUrl, uploadFile } from '../../lib/apiClient';
import { inputClass } from './styles';

const MAX_BYTES = 4 * 1024 * 1024;
const MAX_WIDTH = 1600;

/** Büyük ekran görüntüleri sayfayı yavaşlatmasın diye küçültülüp WebP yapılır. */
async function shrinkImage(file: File): Promise<Blob> {
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, MAX_WIDTH / bitmap.width);
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/webp', 0.88));
    return blob && blob.size < file.size ? blob : file;
  } catch {
    return file;
  }
}

interface Props {
  kind: 'pdf' | 'image';
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
}

export const FileField: React.FC<Props> = ({ kind, label, hint, value, onChange }) => {
  const id = useId();
  const picker = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const upload = async (file: File) => {
    setBusy(true);
    setError('');
    try {
      const blob = kind === 'image' ? await shrinkImage(file) : file;
      if (blob.size > MAX_BYTES) throw new Error('Dosya 4 MB’tan büyük olamaz.');
      onChange(await uploadFile(blob, file.name));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Dosya yüklenemedi.');
    } finally {
      setBusy(false);
    }
  };

  const button = 'inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-rule bg-surface px-3 py-2 text-xs font-semibold text-ink hover:border-ink cursor-pointer disabled:opacity-50';
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-semibold text-ink-2">{label}</label>
      <div className="flex flex-wrap items-center gap-2">
        <input
          id={id}
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value.trim())}
          placeholder="Dosya yükle ya da https:// adresi yapıştır"
          className={`${inputClass} min-w-40 flex-1`}
        />
        <button type="button" disabled={busy} onClick={() => picker.current?.click()} className={button}>
          <Upload className="h-3.5 w-3.5" aria-hidden="true" />
          {busy ? 'Yükleniyor...' : 'Dosya yükle'}
        </button>
        {value && (
          <>
            {kind === 'pdf' && (
              <a href={fileUrl(value)} target="_blank" rel="noopener noreferrer" className={button}>
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                Aç
              </a>
            )}
            <button type="button" onClick={() => onChange('')} className={button}>
              <X className="h-3.5 w-3.5" aria-hidden="true" />
              Kaldır
            </button>
          </>
        )}
      </div>
      <input
        ref={picker}
        type="file"
        hidden
        aria-label={`${label}: dosya seç`}
        accept={kind === 'pdf' ? 'application/pdf' : 'image/png,image/jpeg,image/webp'}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          if (file) upload(file);
        }}
      />
      {kind === 'image' && value && <img src={fileUrl(value)} alt="" className="mt-2 max-h-32 rounded-lg border border-rule" />}
      {error && <p role="alert" className="mt-1 text-xs font-medium text-rose-600">{error}</p>}
      {hint && <p className="mt-1 text-[11px] text-ink-2">{hint}</p>}
    </div>
  );
};

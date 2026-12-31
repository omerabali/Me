import React, { useEffect, useState } from 'react';
import { Mail, Trash2 } from 'lucide-react';
import { deleteMessage, fetchMessages, markMessage, type AdminMessage } from '../../lib/apiClient';
import { buttonClass, dangerClass } from './styles';

export const Messages: React.FC<{ onUnread: (count: number) => void }> = ({ onUnread }) => {
  const [messages, setMessages] = useState<AdminMessage[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchMessages().then(setMessages).catch((err: Error) => setError(err.message));
  }, []);
  useEffect(() => {
    if (messages) onUnread(messages.filter((m) => !m.is_read).length);
  }, [messages, onUnread]);

  const run = async (action: () => Promise<unknown>, next: AdminMessage[]) => {
    setError('');
    try {
      await action();
      setMessages(next);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {error && <p role="alert" className="text-xs font-medium text-rose-600">{error}</p>}
      {!messages && !error && <p className="text-xs text-ink-2">Mesajlar yükleniyor...</p>}
      {messages?.length === 0 && <p className="text-xs text-ink-2">Henüz mesaj yok. İletişim formundan yazılanlar buraya düşer.</p>}
      {messages?.map((m) => (
        <article key={m.id} className={`neo-card p-5 ${m.is_read ? '' : 'border-accent/50'}`}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-sm font-bold text-ink">
              {m.name}
              {!m.is_read && <span className="ml-2 text-xs font-semibold text-accent">Yeni</span>}
            </h2>
            <time className="text-[11px] text-ink-2">{new Date(m.created_at).toLocaleString('tr-TR', { dateStyle: 'medium', timeStyle: 'short' })}</time>
          </div>
          <p className="mt-0.5 break-all text-xs text-ink-2">{m.email}</p>
          <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-relaxed text-ink">{m.message}</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <a href={`mailto:${encodeURIComponent(m.email)}`} className={buttonClass}>
              <Mail className="h-3.5 w-3.5" aria-hidden="true" />
              Yanıtla
            </a>
            <button
              type="button"
              className={buttonClass}
              onClick={() => run(() => markMessage(m.id, !m.is_read), messages.map((x) => (x.id === m.id ? { ...x, is_read: !m.is_read } : x)))}
            >
              {m.is_read ? 'Okunmadı yap' : 'Okundu yap'}
            </button>
            <button
              type="button"
              className={dangerClass}
              onClick={() => window.confirm(`${m.name} adlı kişinin mesajı kalıcı olarak silinsin mi?`) && run(() => deleteMessage(m.id), messages.filter((x) => x.id !== m.id))}
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Sil
            </button>
          </div>
        </article>
      ))}
    </div>
  );
};

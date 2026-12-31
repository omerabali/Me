import React, { useEffect, useId, useRef, useState } from 'react';
import { ArrowDown, ArrowUp, ChevronDown, Plus, Trash2 } from 'lucide-react';
import { resetContentSection, saveContentSection } from '../../lib/apiClient';
import { defaultDoc, emptyItem, prepareDoc, sectionDoc, sectionError, type ContentDocs, type Item, type SectionDoc, type Value } from '../../lib/content/content';
import { SECTIONS, type Field, type Section } from '../../lib/content/schema';
import type { AdminProject } from '../../types/project';
import { FileField } from './FileField';
import { buttonClass, inputClass, primaryClass } from './styles';

type Text = string | string[];
const asText = (v: Text) => (Array.isArray(v) ? v.join('\n') : v);
const findProject = (projects: AdminProject[], name: string) =>
  projects.find((p) => p.repo_name.toLowerCase() === name.toLowerCase() || p.slug.toLowerCase() === name.toLowerCase());

const TextInput: React.FC<{ field: Field; label: string; value: Text; onChange: (v: Text) => void }> = ({ field, label, value, onChange }) => {
  const id = useId();
  const multiline = field.kind === 'long' || field.kind === 'lines';
  return (
    <div className="min-w-0 flex-1">
      <label htmlFor={id} className="mb-1 block text-xs font-semibold text-ink-2">{label}</label>
      {multiline ? (
        <textarea
          id={id}
          rows={field.kind === 'lines' ? 5 : 3}
          value={asText(value)}
          onChange={(e) => onChange(field.kind === 'lines' ? e.target.value.split('\n') : e.target.value)}
          className={`${inputClass} leading-relaxed`}
        />
      ) : (
        <input id={id} type="text" value={asText(value)} onChange={(e) => onChange(e.target.value)} className={inputClass} />
      )}
    </div>
  );
};

const FieldInput: React.FC<{ field: Field; value: Value; projects: AdminProject[]; onChange: (v: Value) => void }> = ({ field, value, projects, onChange }) => {
  const id = useId();
  if (field.kind === 'pdf' || field.kind === 'image') {
    return <FileField kind={field.kind} label={field.label} hint={field.hint} value={value as string} onChange={onChange} />;
  }
  if (field.kind === 'id') return null; // kendiliğinden verilir
  if (field.kind === 'toggle') {
    return (
      <label className="flex items-center gap-2.5 text-xs font-semibold text-ink cursor-pointer">
        <input type="checkbox" checked={value === 'on'} onChange={(e) => onChange(e.target.checked ? 'on' : 'off')} className="h-4 w-4 accent-accent" />
        {field.label}
      </label>
    );
  }
  if (field.kind === 'project') {
    const current = findProject(projects, value as string);
    return (
      <div>
        <label htmlFor={id} className="mb-1 block text-xs font-semibold text-ink-2">{field.label}</label>
        <select id={id} value={current?.repo_name ?? (value as string)} onChange={(e) => onChange(e.target.value)} className={inputClass}>
          <option value="">Proje seç</option>
          {value && !current && <option value={value as string}>{value as string} (artık yok)</option>}
          {projects.map((p) => (
            <option key={p.id} value={p.repo_name}>
              {p.title_tr || p.repo_name}{p.is_published ? '' : ' (taslak, sitede görünmez)'}
            </option>
          ))}
        </select>
      </div>
    );
  }
  const hint = field.hint && <p className="mt-1 text-[11px] text-ink-2">{field.hint}</p>;
  if (field.shared) {
    return (
      <div>
        <TextInput field={field} label={field.label} value={value as Text} onChange={onChange} />
        {hint}
      </div>
    );
  }
  const both = value as { tr: Text; en: Text };
  return (
    <div>
      <div className="flex flex-col gap-2 sm:flex-row sm:gap-3">
        <TextInput field={field} label={`${field.label} (Türkçe)`} value={both.tr} onChange={(tr) => onChange({ ...both, tr } as Value)} />
        <TextInput field={field} label={`${field.label} (İngilizce)`} value={both.en} onChange={(en) => onChange({ ...both, en } as Value)} />
      </div>
      {hint}
    </div>
  );
};

interface Props {
  docs: ContentDocs;
  projects: AdminProject[];
  onSaved: (docs: ContentDocs) => void;
  onDirty: (dirty: boolean) => void;
  /** Kaydedilmemiş değişiklik varsa sorar */
  canLeave: () => boolean;
}

export const ContentEditor: React.FC<Props> = ({ docs, projects, onSaved, onDirty, canLeave }) => {
  const [section, setSection] = useState<Section>(SECTIONS[0]);
  const [doc, setDoc] = useState<SectionDoc>(() => sectionDoc(SECTIONS[0], docs[SECTIONS[0].key]));
  const [open, setOpen] = useState<number | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const form = useRef<HTMLElement>(null);
  const customized = section.key in docs;
  const list = section.list;

  useEffect(() => {
    onDirty(dirty);
    return () => onDirty(false);
  }, [dirty, onDirty]);

  const show = (next: Section, source: ContentDocs) => {
    setSection(next);
    setDoc(sectionDoc(next, source[next.key]));
    setOpen(null);
    setDirty(false);
  };
  const change = (next: SectionDoc) => {
    setDoc(next);
    setDirty(true);
    setMessage(null);
  };
  const setItems = (items: Item[]) => change({ ...doc, items });
  const move = (from: number, to: number) => {
    const items = [...doc.items];
    items.splice(to, 0, ...items.splice(from, 1));
    setItems(items);
    setOpen(open === from ? to : open === to ? from : open);
  };
  const titleOf = (item: Item): string => {
    const raw = item[list!.titleField];
    const text = typeof raw === 'string' ? raw : asText((raw as { tr: Text }).tr);
    return findProjectTitle(text) || `Yeni ${list!.itemLabel.toLocaleLowerCase('tr-TR')}`;
  };
  const findProjectTitle = (text: string) => (list!.titleField === 'project' && findProject(projects, text)?.title_tr) || text;

  const save = async () => {
    const problem = sectionError(section, doc);
    if (problem) {
      if (problem.item !== undefined) setOpen(problem.item);
      setMessage({ ok: false, text: problem.text });
      return;
    }
    setBusy(true);
    try {
      const value = prepareDoc(doc);
      await saveContentSection(section.key, value);
      onSaved({ ...docs, [section.key]: value });
      setDoc(value);
      setDirty(false);
      setMessage({ ok: true, text: 'Kaydedildi, sitede görünüyor.' });
    } catch (err) {
      setMessage({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const reset = async () => {
    if (!window.confirm(`"${section.label}" bölümünde panelden yaptığın bütün değişiklikler silinip ilk hali geri gelecek. Emin misin?`)) return;
    setBusy(true);
    try {
      await resetContentSection(section.key);
      const { [section.key]: _removed, ...rest } = docs;
      onSaved(rest);
      setDoc(defaultDoc(section));
      setOpen(null);
      setDirty(false);
      setMessage({ ok: true, text: 'Bölüm ilk haline döndü.' });
    } catch (err) {
      setMessage({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const groups = [...new Set(SECTIONS.map((s) => s.group))];
  const full = list?.max !== undefined && doc.items.length >= list.max;
  const icon = 'rounded-lg p-2 text-ink-2 hover:bg-paper-sunk hover:text-ink cursor-pointer disabled:cursor-default disabled:opacity-30';

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <nav aria-label="Site bölümleri" className="neo-card h-fit p-3 lg:sticky lg:top-4 lg:col-span-3">
        {groups.map((group) => (
          <div key={group} className="mb-3 last:mb-0">
            <p className="px-3 py-1 text-[11px] font-semibold text-ink-2">{group}</p>
            {SECTIONS.filter((s) => s.group === group).map((s) => (
              <button
                key={s.key}
                type="button"
                aria-current={s.key === section.key ? 'true' : undefined}
                onClick={() => {
                  if (s.key === section.key || !canLeave()) return;
                  show(s, docs);
                  setMessage(null);
                  // Telefonda form listenin altında kalır
                  if (!window.matchMedia('(min-width: 1024px)').matches) form.current?.scrollIntoView({ behavior: 'instant' });
                }}
                className={`block w-full rounded-xl px-3 py-2 text-left text-xs font-semibold cursor-pointer ${
                  s.key === section.key ? 'bg-accent/10 text-accent' : 'text-ink hover:bg-paper-sunk'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        ))}
      </nav>

      <section ref={form} aria-label={section.label} className="neo-card scroll-mt-4 p-4 sm:p-6 lg:col-span-9">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4">
          <h2 className="font-display text-base font-bold text-ink">{section.label}</h2>
          <div className="flex flex-wrap items-center gap-2">
            {customized && (
              <button type="button" onClick={reset} disabled={busy} className={buttonClass}>İlk haline döndür</button>
            )}
            <button type="button" onClick={save} disabled={busy || !dirty} className={primaryClass}>
              {busy ? 'Kaydediliyor...' : 'Kaydet'}
            </button>
          </div>
          <p role="status" className={`w-full text-xs font-medium empty:hidden ${message?.ok === false ? 'text-rose-600' : 'text-emerald-700'}`}>
            {message?.text}
          </p>
        </div>

        <div className="space-y-5">
          {(section.fields ?? []).map((f) => (
            <FieldInput
              key={`${section.key}-${f.path}`}
              field={f}
              value={doc.fields[f.path]}
              projects={projects}
              onChange={(v) => change({ ...doc, fields: { ...doc.fields, [f.path]: v } })}
            />
          ))}

          {list && (
            <div className="space-y-2">
              {doc.items.map((item, i) => (
                <div key={i} className="rounded-xl border border-rule">
                  <div className="flex items-center gap-1 p-1.5">
                    <button
                      type="button"
                      aria-expanded={open === i}
                      onClick={() => setOpen(open === i ? null : i)}
                      className="flex min-w-0 flex-1 items-center gap-2 rounded-lg px-2 py-1.5 text-left text-xs font-semibold text-ink cursor-pointer hover:bg-paper-sunk"
                    >
                      <ChevronDown className={`h-3.5 w-3.5 shrink-0 ${open === i ? '' : '-rotate-90'}`} aria-hidden="true" />
                      <span className="truncate">{titleOf(item)}</span>
                    </button>
                    <button type="button" className={icon} disabled={i === 0} onClick={() => move(i, i - 1)} aria-label={`${titleOf(item)}: yukarı taşı`}>
                      <ArrowUp className="h-3.5 w-3.5" />
                    </button>
                    <button type="button" className={icon} disabled={i === doc.items.length - 1} onClick={() => move(i, i + 1)} aria-label={`${titleOf(item)}: aşağı taşı`}>
                      <ArrowDown className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      className={`${icon} hover:text-rose-600`}
                      onClick={() => {
                        setItems(doc.items.filter((_, j) => j !== i));
                        setOpen(null);
                      }}
                      aria-label={`${titleOf(item)}: sil`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  {open === i && (
                    <div className="space-y-4 border-t border-rule p-3 sm:p-4">
                      {list.fields.map((f) => (
                        <FieldInput
                          key={f.path}
                          field={f}
                          value={item[f.path]}
                          projects={projects}
                          onChange={(v) => setItems(doc.items.map((it, j) => (j === i ? { ...it, [f.path]: v } : it)))}
                        />
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {doc.items.length === 0 && <p className="py-3 text-xs text-ink-2">Liste boş. Böyle kaydedersen bu bölüm sitede görünmez.</p>}
              <button
                type="button"
                disabled={full}
                onClick={() => {
                  setItems([...doc.items, emptyItem(section)]);
                  setOpen(doc.items.length);
                }}
                className={buttonClass}
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                {full ? `En fazla ${list.max}` : `${list.itemLabel} ekle`}
              </button>
            </div>
          )}
        </div>
        <p className="mt-6 border-t border-rule pt-3 text-[11px] text-ink-2">
          İngilizcesi boş bırakılan yerde Türkçesi görünür. Silme ve sıralama da Kaydet’e basınca siteye yansır.
        </p>
      </section>
    </div>
  );
};


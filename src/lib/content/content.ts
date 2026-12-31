import { CERTIFICATE_FILES } from '../constants/certificates';
import { SITE } from '../constants/site';
import { getLocalizedProject } from '../i18n/projectLocalizer';
import { translations, type Language, type Translations } from '../i18n/translations';
import { FEATURED_PRIORITY_SLUGS } from '../staticProjects';
import type { Project } from '../../types/project';
import { SECTIONS, type Field, type Section } from './schema';

type Text = string | string[];
/** Ortak alan düz değer, çevrilen alan {tr, en} tutar */
export type Value = Text | { tr: Text; en: Text };
export type Item = Record<string, Value>;
export interface SectionDoc {
  fields: Record<string, Value>;
  items: Item[];
}
/** Sunucudan gelen, panelde değiştirilmiş bölümler */
export type ContentDocs = Record<string, unknown>;

export interface FeaturedItem {
  /** Repo adı */
  project: string;
  image: string;
  highlights: string[];
}
export type SiteInfo = { -readonly [K in keyof typeof SITE]: string };
export interface SiteModel {
  t: Translations;
  site: SiteInfo;
  /** null: panelden seçim yapılmamış */
  featured: FeaturedItem[] | null;
}

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);

/** Sunucudaki kayıt bozuk olsa bile sayfa çökmesin: her değer alanın türüne çevrilir. */
function clean(field: Field, raw: unknown): Text {
  if (field.kind === 'lines') {
    return Array.isArray(raw) ? raw.filter((s): s is string => typeof s === 'string' && s.trim() !== '') : [];
  }
  const text = typeof raw === 'string' ? raw : '';
  if (field.kind === 'toggle') return text === 'off' ? 'off' : 'on';
  return isLinkField(field) && !isValidLink(text) ? '' : text;
}

const isValidLink = (text: string) => /^(https?:\/\/|\/(?!\/))/i.test(text);
const isLinkField = (field: Field) => field.kind === 'url' || field.kind === 'pdf' || field.kind === 'image';

function pick(field: Field, raw: unknown, lang: Language): Text {
  if (field.shared || !isObject(raw)) return clean(field, raw);
  const own = clean(field, raw[lang === 'tr' ? 'tr' : 'en']);
  // İngilizcesi yazılmadıysa Türkçesi görünür
  return own.length || lang === 'tr' ? own : clean(field, raw.tr);
}

function getPath(root: unknown, path: string): unknown {
  return path.split('.').reduce<unknown>((o, k) => (isObject(o) ? o[k] : undefined), root);
}

/** Yolu kopyalayarak yazar; koddaki hazır metinler değişmez. */
function setPath<T>(root: T, path: string, value: unknown): T {
  const [head, ...rest] = path.split('.');
  const obj = root as Record<string, unknown>;
  return { ...obj, [head]: rest.length ? setPath(obj[head], rest.join('.'), value) : value } as T;
}

function builtIn(lang: Language): SiteModel {
  const t = translations[lang];
  return {
    t: {
      ...t,
      about: { ...t.about, certificateItems: t.about.certificateItems.map((c, i) => ({ ...c, file: CERTIFICATE_FILES[i] })) },
    },
    site: { ...SITE },
    featured: null,
  };
}

/** Koddaki hazır içeriğin üzerine panelden kaydedilenleri koyar. */
export function buildSite(docs: ContentDocs, lang: Language): SiteModel {
  let model = builtIn(lang);
  for (const section of SECTIONS) {
    const doc = docs[section.key];
    if (!isObject(doc)) continue;
    for (const field of section.fields ?? []) {
      const raw = isObject(doc.fields) ? doc.fields[field.path] : undefined;
      if (raw !== undefined) model = setPath(model, field.path, pick(field, raw, lang));
    }
    if (section.list && Array.isArray(doc.items)) {
      const items = doc.items
        .filter(isObject)
        .map((item) => Object.fromEntries(section.list!.fields.map((f) => [f.path, pick(f, item[f.path], lang)])));
      model = setPath(model, section.list.path, items);
    }
  }
  const { phone, name } = model.site;
  model.site = { ...model.site, phoneHref: phone.replace(/[^+\d]/g, ''), cvDownloadName: `${name} Cv.pdf` };
  return model;
}

/** Panelde henüz değiştirilmemiş bölümün formunu, sitede şu an görünen içerikle doldurur. */
export function defaultDoc(section: Section): SectionDoc {
  const tr = builtIn('tr');
  const en = builtIn('en');
  const read = (a: unknown, b: unknown, field: Field): Value =>
    field.shared ? clean(field, a) : { tr: clean(field, a), en: clean(field, b) };

  const fields = Object.fromEntries((section.fields ?? []).map((f) => [f.path, read(getPath(tr, f.path), getPath(en, f.path), f)]));
  if (section.key === 'featured') {
    const items = FEATURED_PRIORITY_SLUGS.map((project) => ({ project, image: '', highlights: { tr: [], en: [] } }));
    return { fields, items };
  }
  const list = section.list;
  if (!list) return { fields, items: [] };
  const a = getPath(tr, list.path) as Record<string, unknown>[];
  const b = getPath(en, list.path) as Record<string, unknown>[];
  return {
    fields,
    items: a.map((item, i) => Object.fromEntries(list.fields.map((f) => [f.path, read(item[f.path], b[i]?.[f.path], f)]))),
  };
}

/** Formda kullanılacak hali: kayıt varsa o, eksik alanlar hazır içerikten. */
export function sectionDoc(section: Section, saved: unknown): SectionDoc {
  const base = defaultDoc(section);
  if (!isObject(saved)) return base;
  const normalize = (f: Field, raw: unknown): Value =>
    f.shared ? clean(f, raw) : { tr: clean(f, isObject(raw) ? raw.tr : raw), en: clean(f, isObject(raw) ? raw.en : '') };
  const savedFields = isObject(saved.fields) ? saved.fields : {};
  return {
    fields: Object.fromEntries((section.fields ?? []).map((f) => [f.path, f.path in savedFields ? normalize(f, savedFields[f.path]) : base.fields[f.path]])),
    items: Array.isArray(saved.items)
      ? saved.items.filter(isObject).map((item) => Object.fromEntries((section.list?.fields ?? []).map((f) => [f.path, normalize(f, item[f.path])])))
      : base.items,
  };
}

export function emptyItem(section: Section): Item {
  return Object.fromEntries(
    (section.list?.fields ?? []).map((f) => {
      const blank: Text = f.kind === 'lines' ? [] : f.kind === 'id' ? `ozel-${Date.now().toString(36)}` : '';
      return [f.path, f.shared ? blank : { tr: blank, en: blank }];
    })
  );
}

/** Kaydetmeden önce baştaki ve sondaki boşlukları, boş satırları atar. */
export function prepareDoc(doc: SectionDoc): SectionDoc {
  const tidy = (v: Text): Text => (Array.isArray(v) ? v.map((s) => s.trim()).filter(Boolean) : v.trim());
  const value = (v: Value): Value =>
    (typeof v === 'string' || Array.isArray(v) ? tidy(v) : { tr: tidy(v.tr), en: tidy(v.en) }) as Value;
  const all = (o: Record<string, Value>) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, value(v)]));
  return { fields: all(doc.fields), items: doc.items.map(all) };
}

/** Kaydı engelleyen ilk sorun. */
export function sectionError(section: Section, doc: SectionDoc): { text: string; item?: number } | null {
  const main = (v: Value) => (typeof v === 'string' || Array.isArray(v) ? v : v.tr);
  const isEmpty = (v: Value) => ([] as string[]).concat(main(v)).join('').trim() === '';
  const badLink = (f: Field, v: Value) => isLinkField(f) && !isEmpty(v) && !isValidLink(v as string);

  for (const f of section.fields ?? []) {
    if (f.required && isEmpty(doc.fields[f.path])) return { text: `${f.label} boş olamaz.` };
    if (badLink(f, doc.fields[f.path])) return { text: `${f.label} https:// ile başlamalı.` };
  }
  const list = section.list;
  for (const [i, item] of (list ? doc.items : []).entries()) {
    const name = `${i + 1}. ${list!.itemLabel.toLocaleLowerCase('tr-TR')}`;
    const title = list!.fields.find((f) => f.path === list!.titleField)!;
    if (isEmpty(item[title.path])) return { item: i, text: `${name}: "${title.label}" boş olamaz.` };
    const link = list!.fields.find((f) => badLink(f, item[f.path]));
    if (link) return { item: i, text: `${name}: "${link.label}" https:// ile başlamalı.` };
  }
  return null;
}

/** Ana sayfadaki projeler: panelde seçilenler; seçim yoksa koddaki üçlü. */
export function pickFeatured(projects: Project[], featured: FeaturedItem[] | null, lang: Language): Project[] {
  const items: FeaturedItem[] = featured ?? FEATURED_PRIORITY_SLUGS.map((project) => ({ project, image: '', highlights: [] }));
  const out: Project[] = [];
  for (const item of items) {
    const key = item.project.toLowerCase();
    const found = key && projects.find((p) => p.name.toLowerCase() === key || p.slug.toLowerCase() === key);
    if (!found || out.some((p) => p.slug === found.slug)) continue;
    const project = getLocalizedProject(found, lang);
    out.push({
      ...project,
      image_url: item.image || project.image_url,
      // Kartta yalnızca panelden yazılmış maddeler görünür, koddaki hazır maddeler değil
      features: item.highlights.length ? item.highlights : project.own_texts ? project.features : [],
    });
  }
  return out;
}

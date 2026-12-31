import { describe, expect, it } from 'vitest';
import { CERTIFICATE_FILES } from '../constants/certificates';
import { SITE } from '../constants/site';
import { translations } from '../i18n/translations';
import { STATIC_PROJECTS } from '../staticProjects';
import { buildSite, defaultDoc, emptyItem, pickFeatured, prepareDoc, sectionDoc, sectionError } from './content';
import { SECTIONS } from './schema';

const section = (key: string) => SECTIONS.find((s) => s.key === key)!;

describe('panel içeriği', () => {
  it('hiç kayıt yokken sitede koddaki içerik görünür', () => {
    for (const lang of ['tr', 'en'] as const) {
      const { t, site, featured } = buildSite({}, lang);
      const certificateItems = translations[lang].about.certificateItems.map((c, i) => ({ ...c, file: CERTIFICATE_FILES[i] }));
      expect(t).toEqual({ ...translations[lang], about: { ...translations[lang].about, certificateItems } });
      expect(site).toEqual(SITE);
      expect(featured).toBeNull();
    }
  });

  it.each(SECTIONS.map((s) => s.key))('%s: hiç değiştirmeden kaydetmek sitede bir şey değiştirmez', (key) => {
    const doc = JSON.parse(JSON.stringify(defaultDoc(section(key))));
    for (const lang of ['tr', 'en'] as const) {
      const before = buildSite({}, lang);
      const after = buildSite({ [key]: doc }, lang);
      const strip = (m: typeof before) => ({
        ...m,
        featured: null,
        // Sıra numarasını sayfa kendisi yazar
        t: { ...m.t, home: { ...m.t.home, whyWorkItems: m.t.home.whyWorkItems.map(({ title, desc }) => ({ title, desc })) } },
      });
      expect(strip(after)).toEqual(strip(before));
      expect(pickFeatured(STATIC_PROJECTS, after.featured, lang)).toEqual(pickFeatured(STATIC_PROJECTS, null, lang));
    }
  });

  it('göster / gizle ve kategoriler', () => {
    const { site } = buildSite({ visibility: { fields: { 'site.showWhy': 'off', 'site.showIntro': 'bozuk' } } }, 'tr');
    expect([site.showWhy, site.showIntro, site.showFeatured]).toEqual(['off', 'on', 'on']);
    const added = { ...emptyItem(section('categories')), title: { tr: 'Oyun', en: '' } };
    const en = buildSite({ categories: { items: [added] } }, 'en').t.categories;
    expect(en).toEqual([{ id: (added as Record<string, unknown>).id, title: 'Oyun' }]);
    expect((added as Record<string, unknown>).id).toMatch(/^ozel-/);
  });

  it('formdaki her alan koddaki bir içeriğe karşılık gelir', () => {
    for (const s of SECTIONS) {
      const doc = defaultDoc(s);
      for (const [path, v] of Object.entries(doc.fields)) if (path !== 'site.logo') expect(typeof v === 'string' ? v : (v as { tr: string }).tr, `${s.key} ${path}`).not.toHaveLength(0);
      if (s.list && s.key !== 'featured') for (const f of s.list.fields) expect(JSON.stringify(doc.items[0][f.path]), `${s.key} ${f.path}`).not.toMatch(/^(""|\{"tr":(""|\[\]))/);
    }
  });

  it('eklenen, silinen ve sırası değişen öğeler sitede görünür; İngilizcesi yoksa Türkçesi çıkar', () => {
    const doc = defaultDoc(section('certificates'));
    const added = { ...emptyItem(section('certificates')), title: { tr: 'Yeni', en: '' }, file: '/api/files/a/b.pdf' };
    const docs = { certificates: { ...doc, items: [added, doc.items[2]] } };
    const en = buildSite(docs, 'en').t.about.certificateItems;
    expect(en.map((c) => c.title)).toEqual(['Yeni', translations.en.about.certificateItems[2].title]);
    expect(en[0].file).toBe('/api/files/a/b.pdf');
    expect(buildSite({ certificates: { items: [] } }, 'tr').t.about.certificateItems).toEqual([]);
  });

  it('iletişim bilgileri her yerde kullanılan kayda yazılır, tehlikeli adresler atılır', () => {
    const { site } = buildSite({ contact: { fields: { 'site.phone': '+90 (555) 000 11 22', 'site.github': 'javascript:alert(1)', 'site.cv': '//evil.test/x' } } }, 'tr');
    expect(site.phoneHref).toBe('+905550001122');
    expect(site.github).toBe('');
    expect(site.cv).toBe('');
    expect(site.email).toBe(SITE.email);
  });

  it('bozuk kayıt sayfayı çökertmez', () => {
    const junk = { featured: { items: [null, 3, { project: 5 }] }, experience: { items: [{ skills: 'x' }] }, hero: [], skills: 'x', intro: { fields: { 't.home.marqueeItems': 7 } } };
    const { t, featured } = buildSite(junk, 'tr');
    expect(t.experience.items[0].skills).toEqual([]);
    expect(t.home.marqueeItems).toEqual([]);
    expect(pickFeatured(STATIC_PROJECTS, featured, 'tr')).toEqual([]);
    for (const s of SECTIONS) expect(sectionDoc(s, (junk as Record<string, unknown>)[s.key]).items).toBeInstanceOf(Array);
  });

  it('ana sayfada panelde seçilen projeler, seçilen sırayla çıkar', () => {
    const [a, b] = STATIC_PROJECTS;
    const { featured } = buildSite(
      { featured: { items: [{ project: b.name, image: '/x.png', highlights: { tr: ['bir'], en: [] } }, { project: 'yok' }, { project: a.name }, { project: b.name }] } },
      'tr'
    );
    const out = pickFeatured(STATIC_PROJECTS, featured, 'tr');
    expect(out.map((p) => p.name)).toEqual([b.name, a.name]);
    expect(out[0].image_url).toBe('/x.png');
    expect(out[0].features).toEqual(['bir']);
    // Hazır maddeler karta çıkmaz; projeye panelden yazılanlar çıkar
    expect(out[1].features).toEqual([]);
    const own = { ...a, own_texts: true, features_tr: ['iki'] };
    expect(pickFeatured([own], [{ project: a.name, image: '', highlights: [] }], 'tr')[0].features).toEqual(['iki']);
  });

  it('hazır içerik kaydedilebilir; eksik başlık ve bozuk adres kaydı engeller', () => {
    for (const s of SECTIONS) expect(sectionError(s, defaultDoc(s)), s.key).toBeNull();
    const certs = section('certificates');
    const doc = defaultDoc(certs);
    expect(sectionError(certs, { ...doc, items: [...doc.items, emptyItem(certs)] })).toMatchObject({ item: 7 });
    expect(sectionError(certs, { ...doc, items: [{ ...doc.items[0], file: 'belge.pdf' }] })).toMatchObject({ item: 0 });
    const contact = section('contact');
    const info = defaultDoc(contact);
    expect(sectionError(contact, { ...info, fields: { ...info.fields, 'site.email': ' ' } })).not.toBeNull();
    expect(sectionError(contact, { ...info, fields: { ...info.fields, 'site.phone': '' } })).toBeNull();
  });

  it('kaydederken boş satırlar atılır', () => {
    expect(prepareDoc({ fields: { a: { tr: ['x ', '', ' y'], en: [''] }, b: ' z ' }, items: [] }).fields).toEqual({ a: { tr: ['x', 'y'], en: [] }, b: 'z' });
  });
});

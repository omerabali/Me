import { describe, expect, it } from 'vitest';
import type { Project } from '../../types/project';
import { STATIC_PROJECTS } from '../staticProjects';
import { translations } from './translations';
import { findCategory, getLocalizedProject } from './projectLocalizer';

/** API'den gelen satır: katalogdan aktarılan ham değerler + admin'de değiştirilen alanlar. */
function fromApi(
  repo: string,
  imported: { description: string | null; tags: string[] },
  edits: Partial<Project> = {}
): Project {
  const row: Project = {
    slug: repo.toLowerCase(),
    name: repo,
    title_tr: repo,
    title_en: repo,
    description: null,
    description_tr: imported.description,
    description_en: imported.description,
    category: 'web-cloud',
    tech_stack: imported.tags,
    tags: imported.tags,
    topics: [],
    github_url: '',
    homepage: null,
    stars: 0,
    forks: 0,
    updated_at: '',
    ...edits,
  };
  // apiClient.ts'teki eşleme
  return { ...row, display_name: row.title_tr, description: row.description_tr ?? null, tech_stack: row.tags ?? [] };
}

const ME = { description: 'My portfoli websites', tags: ['TypeScript', 'Python', 'CSS', 'HTML'] };

describe('getLocalizedProject', () => {
  it('uses the built-in texts while the admin fields still hold the imported values', () => {
    const me = fromApi('Me', ME);

    expect(getLocalizedProject(me, 'tr').display_name).toContain('Kişisel Portfolyo');
    expect(getLocalizedProject(me, 'en').display_name).toContain('Personal Portfolio');
    expect(getLocalizedProject(me, 'de').description).toContain('Modernes');
    expect(getLocalizedProject(me, 'tr').tech_stack).toContain('React 19');
  });

  it('shows what was typed in the admin panel', () => {
    const me = fromApi('Me', ME, { title_tr: 'Portfolyom', description_tr: 'Yeni açıklama', tags: ['Rust'] });
    const tr = getLocalizedProject(me, 'tr');

    expect(tr).toMatchObject({ display_name: 'Portfolyom', description: 'Yeni açıklama', tech_stack: ['Rust'] });
    // İngilizce alanlara dokunulmadı
    expect(getLocalizedProject(me, 'en').display_name).toContain('Personal Portfolio');
  });

  it('uses an English edit for German too, because the panel has no German field', () => {
    const me = fromApi('Me', ME, { title_en: 'My Site', description_en: 'New text' });

    for (const lang of ['en', 'de'] as const) {
      expect(getLocalizedProject(me, lang)).toMatchObject({ display_name: 'My Site', description: 'New text' });
    }
    expect(getLocalizedProject(me, 'tr').display_name).toContain('Kişisel Portfolyo');
  });

  it('does not mistake a copy of the Turkish description for an English one', () => {
    const copied = 'Açıklama README’den dolduruldu';
    const me = fromApi('Me', ME, { description_tr: copied, description_en: copied });

    expect(getLocalizedProject(me, 'tr').description).toBe(copied);
    expect(getLocalizedProject(me, 'en').description).toContain('portfolio built with React 19');
  });

  it('never shows the text of another project with a similar name', () => {
    const htmlQuiz = fromApi('Quiz_app', { description: 'html Css ve javascipt ile yazılmıştır', tags: [] });
    const flutterQuiz = fromApi('QUIZ-APP', { description: 'Flutter', tags: [] });

    expect(getLocalizedProject(htmlQuiz, 'tr').display_name).toBe('Quiz_app');
    expect(getLocalizedProject(flutterQuiz, 'tr').display_name).toContain('Flutter');
  });

  it('keeps the texts of a project whose address was changed', () => {
    const renamed = fromApi('Health_Insurance_Pricing', { description: null, tags: [] }, { slug: 'fiyat-tahmini' });

    expect(getLocalizedProject(renamed, 'tr').display_name).toBe('Health Insurance Pricing AI');
  });

  it('shows a project that exists only in the database', () => {
    const fresh = fromApi('Yeni-Repo', { description: null, tags: [] }, {
      title_tr: 'Yeni proje',
      title_en: null,
      description_tr: 'Açıklama',
    });

    expect(getLocalizedProject(fresh, 'tr')).toMatchObject({ display_name: 'Yeni proje', description: 'Açıklama' });
    expect(getLocalizedProject(fresh, 'en')).toMatchObject({ display_name: 'Yeni proje', description: 'Açıklama' });
  });

  it('does not treat the bundled catalog as admin edits when the API is down', () => {
    const terrawatch = STATIC_PROJECTS.find((p) => p.name === 'TerraWatch')!;

    expect(getLocalizedProject(terrawatch, 'en').display_name).toContain('Satellite');
  });
});

describe('panelden kaydedilen proje', () => {
  it('yalnızca paneldeki metni gösterir, boşaltılan alana hazır metin geri gelmez', () => {
    const me = fromApi('Me', ME, { title_tr: 'Me', title_en: null, description_tr: null, description_en: null, own_texts: true, features_tr: ['bir'] });
    const tr = getLocalizedProject(me, 'tr');
    expect(tr).toMatchObject({ display_name: 'Me', description: null, features: ['bir'], tech_stack: ME.tags });
    expect(getLocalizedProject(me, 'en')).toMatchObject({ display_name: 'Me', features: ['bir'] });
  });
});

describe('findCategory', () => {
  const { categories } = translations.tr;
  it('panelde ve eski kayıtlarda yazan değerleri tanır', () => {
    for (const c of categories) expect(findCategory(c.id, categories)).toBe(c);
    expect(findCategory('Yapay Zeka', categories)?.id).toBe('ai-ml');
    expect(findCategory('Web / Bulut', categories)?.id).toBe('web-cloud');
    expect(findCategory(null, categories)?.id).toBe('software-algo');
  });
  it('panelden eklenen kategoriyi bulur, silineni göstermez', () => {
    const own = { id: 'ozel-1', title: 'Oyun' };
    expect(findCategory('ozel-1', [...categories, own])).toBe(own);
    expect(findCategory('ozel-1', categories)).toBeUndefined();
    expect(findCategory('mobile', categories.filter((c) => c.id !== 'mobile'))).toBeUndefined();
  });
});

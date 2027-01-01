import type { Project, ProjectDetail } from '../types/project';
import { PROJECT_OVERRIDES } from '../config/portfolioProjects';
import staticCatalog from '../data/projects.json';

/** Ana sayfa öne çıkan öncelik sırası */
export const FEATURED_PRIORITY_SLUGS = [
  'skill-identity-engine',
  'ai-medium-design',
  'staj22001',
] as const;

/** README'ler ana dosyaya girmez; yalnızca yedek gerekince, yalnızca o projeninki indirilir. */
const README_LOADERS = import.meta.glob<string>('../data/readmes/*.md', {
  query: '?raw',
  import: 'default',
});

function normalizeKey(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]/g, '');
}

type StaticRow = {
  slug: string;
  name: string;
  display_name?: string;
  description?: string | null;
  category?: string;
  url: string;
  homepage?: string | null;
  languages?: string[];
  stars?: number;
  forks?: number;
  updatedAt?: string;
  hasReadme?: boolean;
};

function mapCategory(overrideCategory?: string): string {
  const c = (overrideCategory || '').toLowerCase();
  if (c.includes('yapay') || c.includes('ai')) return 'ai-ml';
  if (c.includes('mobil') || c.includes('mobile')) return 'mobile';
  if (c.includes('web') || c.includes('bulut') || c.includes('cloud')) return 'web-cloud';
  return 'software-algo';
}

function mapStaticRow(row: StaticRow, index: number): Project {
  const key = row.slug.toLowerCase();
  const override = PROJECT_OVERRIDES[key] || PROJECT_OVERRIDES[row.name.toLowerCase()];
  const display = override?.display_name || row.display_name || row.name;
  const description = override?.description || row.description || null;
  const tags = row.languages || [];

  return {
    id: `static-${index}-${row.slug}`,
    slug: row.slug,
    name: row.name,
    repo_name: row.name,
    display_name: display,
    title_tr: display,
    title_en: display,
    description,
    description_tr: description,
    description_en: description,
    category: override ? mapCategory(override.category) : row.category || 'software-algo',
    tech_stack: tags,
    tags,
    topics: [],
    features: [],
    github_url: row.url,
    demo_url: row.homepage || null,
    homepage: row.homepage || null,
    cover_image_url: override?.image_url || null,
    image_url: override?.image_url || null,
    stars: row.stars || 0,
    forks: row.forks || 0,
    has_readme: Boolean(row.hasReadme),
    is_featured: Boolean(override?.is_featured),
    is_published: true,
    sort_order: index + 1,
    updated_at: row.updatedAt || new Date().toISOString(),
  };
}

/** Build-time gömülü katalog — API/DB düşünce fallback */
export const STATIC_PROJECTS: Project[] = (staticCatalog as StaticRow[]).map(mapStaticRow);

export function getStaticFeaturedProjects(limit = 3): Project[] {
  const selected: Project[] = [];
  for (const slug of FEATURED_PRIORITY_SLUGS) {
    const found = STATIC_PROJECTS.find(
      (p) =>
        p.slug.toLowerCase() === slug ||
        p.name.toLowerCase() === slug ||
        p.slug.toLowerCase().includes(slug),
    );
    if (found && !selected.some((s) => s.slug === found.slug)) {
      selected.push(found);
    }
  }
  if (selected.length < limit) {
    for (const p of STATIC_PROJECTS) {
      if (!selected.some((s) => s.slug === p.slug)) selected.push(p);
      if (selected.length >= limit) break;
    }
  }
  return selected.slice(0, limit);
}

export function findStaticProject(slug: string): Project | undefined {
  const needle = slug.toLowerCase();
  const key = normalizeKey(slug);
  return (
    STATIC_PROJECTS.find((p) => p.slug.toLowerCase() === needle || p.name.toLowerCase() === needle) ??
    // Yalnızca noktalaması farklı adresler (new-quiz-app / new_quiz_app). Birebir eşleşme önce gelir:
    // "quiz_app" ile "quiz-app" ayrı projelerdir.
    STATIC_PROJECTS.find((p) => normalizeKey(p.slug) === key || normalizeKey(p.name) === key)
  );
}

export async function getStaticProjectDetail(slug: string): Promise<ProjectDetail | null> {
  const project = findStaticProject(slug);
  if (!project) return null;

  // Dosya adı repo adıyla birebir aynıdır
  const load = README_LOADERS[`../data/readmes/${project.name}.md`];
  const readme = load ? await load().catch(() => null) : null;
  return {
    ...project,
    has_readme: Boolean(readme),
    readme_markdown: readme,
    readme_raw: readme,
  };
}

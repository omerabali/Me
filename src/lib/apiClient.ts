import { findStaticProject } from './staticProjects';
import type { AdminProject, Project, ProjectDetail } from '../types/project';

/** Markdown/yanlış yapıştırma temizliği: sadece https://host kökü kalsın. */
function normalizeApiBase(raw: string): string {
  let s = (raw || '').trim();
  if (!s) return '';
  // `[text](https://...)` veya `https://...](https://...)` gibi hatalı yapıştırmalar
  const markdownHref = s.match(/\]\((https?:\/\/[^)\s]+)\)/i);
  if (markdownHref) {
    s = markdownHref[1];
  } else {
    const broken = s.match(/^(https?:\/\/[^\]\s]+)\]\(/i);
    if (broken) s = broken[1];
  }
  s = s.replace(/\/$/, '');
  return s;
}

/**
 * API'nin kök adresi. Vercel'de ve dev'de boştur: istekler sitenin kendi `/api` adresine gider,
 * oradan API'ye iletilir (vercel.json / Vite proxy). Böylece admin çerezleri sitenin kendi çerezi olur.
 * Yalnızca GitHub Pages build'inde doludur (örn. https://me-vkjy.onrender.com).
 */
export const API_BASE = normalizeApiBase(import.meta.env.VITE_API_BASE_URL || '');

/**
 * Site ile API farklı adresteyken (GitHub Pages) `admin_csrf` çerezi okunamaz;
 * o durumda giriş yanıtındaki değer kullanılır. Sayfa yenilenince silinir.
 */
let csrfFromLogin = '';

function getCsrfToken(): string {
  const cookies = typeof document === 'undefined' ? '' : document.cookie;
  const match = cookies.match(/(?:^|;\s*)admin_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : csrfFromLogin;
}

export function adminJsonHeaders(): HeadersInit {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  };
  const csrf = getCsrfToken();
  if (csrf) {
    headers['X-CSRF-Token'] = csrf;
  }
  return headers;
}

/** API'deki kaydı sitenin kullandığı biçime çevirir. */
export function toProject(p: any): Project {
  return {
    id: p.id,
    slug: p.slug,
    name: p.repo_name || p.slug,
    repo_name: p.repo_name,
    display_name: p.title_tr,
    title_tr: p.title_tr,
    title_en: p.title_en,
    description: p.description_tr,
    description_tr: p.description_tr,
    description_en: p.description_en,
    category: p.category,
    tech_stack: p.tags || [],
    tags: p.tags || [],
    features: [],
    features_tr: p.features_tr || [],
    features_en: p.features_en || [],
    own_texts: p.own_texts === true,
    github_url: p.github_url,
    demo_url: p.demo_url,
    homepage: p.demo_url,
    cover_image_url: p.cover_image_url,
    image_url: p.cover_image_url,
    stars: p.stars || 0,
    forks: p.forks || 0,
    topics: p.tags || [],
    has_readme: p.has_readme,
    sort_order: p.sort_order,
    is_published: true,
    updated_at: p.updated_at,
    created_at: p.updated_at,
  };
}

/**
 * Public: Yayındaki tüm projeleri listeler (README gövdesi hariç, has_readme dahil)
 */
export async function fetchPublicProjects(): Promise<Project[]> {
  const url = `${API_BASE}/api/projects`;
  const res = await fetch(url, {
    headers: { Accept: 'application/json' },
  });

  if (!res.ok) {
    throw new Error(`API hatası: ${res.status}`);
  }

  const rawList = await res.json();
  if (!Array.isArray(rawList) || rawList.length === 0) {
    throw new Error('API proje döndürmedi');
  }
  return rawList.map(toProject);
}

/**
 * Public: Belirli bir projenin detayını ve tam ham README içeriğini getirir
 */
export async function fetchPublicProjectDetail(slug: string): Promise<ProjectDetail | null> {
  const url = `${API_BASE}/api/projects/${encodeURIComponent(slug.toLowerCase())}`;
  const res = await fetch(url, {
    headers: { Accept: 'application/json' },
  });

  if (res.status === 404) {
    return null;
  }
  if (!res.ok) {
    throw new Error(`Detay alınamadı: ${res.status}`);
  }

  const p = await res.json();
  return {
    ...toProject(p),
    readme_markdown: p.readme_markdown,
    readme_raw: p.readme_markdown,
    readme_updated_at: p.readme_updated_at,
  };
}

/**
 * Public: Bir proje sayfasının içeriğini getirir. Projenin adresi değişmişse eski adresten de bulur.
 * Yayında değilse null döner.
 */
export async function fetchProjectPage(slug: string): Promise<ProjectDetail | null> {
  const detail = await fetchPublicProjectDetail(slug);
  const repo = findStaticProject(slug)?.name;
  if (detail || !repo) return detail;

  const current = (await fetchPublicProjects()).find((p) => p.name === repo);
  return current ? fetchPublicProjectDetail(current.slug) : null;
}

/** Panelden yüklenen dosyalar API'dedir; API başka adresteyse (GitHub Pages) yol ona göre tamamlanır. */
export function fileUrl(path: string): string {
  const encoded = /%[0-9a-f]{2}/i.test(path) ? path : encodeURI(path);
  if (path.startsWith('/api/files/')) return API_BASE + encoded;
  // GitHub Pages'te site /Me/ altında durur
  return path.startsWith('/') ? import.meta.env.BASE_URL + encoded.slice(1) : encoded;
}

/**
 * Public: Panelden değiştirilmiş bölümler
 */
export async function fetchSiteContent(): Promise<Record<string, unknown>> {
  const res = await fetch(`${API_BASE}/api/content`, { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new Error(`İçerik alınamadı: ${res.status}`);
  return res.json();
}

// ---------------- Admin API ----------------

/**
 * Admin: Oturum durumunu sorgular. Sunucudan yanıt alınamazsa hata fırlatır.
 */
export async function checkAdminAuth(): Promise<{ authenticated: boolean; username: string }> {
  const res = await fetch(`${API_BASE}/api/admin/auth/me`, {
    credentials: 'include',
    headers: { Accept: 'application/json' },
  });
  if (res.status === 401) {
    return { authenticated: false, username: '' };
  }
  if (!res.ok) {
    throw new Error(`Oturum sorgulanamadı: ${res.status}`);
  }
  const data = await res.json();
  // CSRF değeri yoksa hiçbir kayıt yapılamaz; oturumu yok sayıp yeniden giriş iste
  return { authenticated: data.authenticated && getCsrfToken() !== '', username: data.username };
}

/**
 * Admin: Giriş yap
 */
export async function loginAdmin(password: string): Promise<boolean> {
  const res = await fetch(`${API_BASE}/api/admin/auth/login`, {
    method: 'POST',
    credentials: 'include',
    headers: adminJsonHeaders(),
    body: JSON.stringify({ password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Giriş başarısız' }));
    throw new Error(err.detail || 'Giriş başarısız.');
  }
  const data = await res.json();
  csrfFromLogin = data.csrf_token || '';
  return true;
}

/**
 * Admin: Çıkış yap
 */
export async function logoutAdmin(): Promise<void> {
  const res = await fetch(`${API_BASE}/api/admin/auth/logout`, {
    method: 'POST',
    credentials: 'include',
    headers: adminJsonHeaders(),
  });
  // 401: oturum zaten kapanmış
  if (!res.ok && res.status !== 401) {
    throw new Error('Çıkış yapılamadı, oturum hâlâ açık. Lütfen tekrar deneyin.');
  }
  csrfFromLogin = '';
}

/**
 * Admin: Tüm projeleri listele
 */
export async function fetchAdminProjects(): Promise<AdminProject[]> {
  const res = await fetch(`${API_BASE}/api/admin/projects`, {
    credentials: 'include',
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    throw new Error(`Admin projeleri yüklenemedi: ${res.status}`);
  }
  return res.json();
}

/**
 * Admin: Proje oluştur
 */
export async function createAdminProject(data: Partial<AdminProject> & { readme_from_github?: boolean }): Promise<AdminProject> {
  const res = await fetch(`${API_BASE}/api/admin/projects`, {
    method: 'POST',
    credentials: 'include',
    headers: adminJsonHeaders(),
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Oluşturulamadı' }));
    throw new Error(err.detail || 'Proje oluşturulamadı.');
  }
  return res.json();
}

/**
 * Admin: Proje güncelle
 */
export async function updateAdminProject(id: number, data: Partial<AdminProject>): Promise<AdminProject> {
  const res = await fetch(`${API_BASE}/api/admin/projects/${id}`, {
    method: 'PUT',
    credentials: 'include',
    headers: adminJsonHeaders(),
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Güncellenemedi' }));
    throw new Error(err.detail || 'Proje güncellenemedi.');
  }
  return res.json();
}

/**
 * Admin: Proje sil
 */
export async function deleteAdminProject(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/api/admin/projects/${id}`, {
    method: 'DELETE',
    credentials: 'include',
    headers: adminJsonHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Silinemedi' }));
    throw new Error(err.detail || 'Proje silinemedi.');
  }
}

/**
 * Admin: Sıralama güncelle
 */
export async function reorderAdminProjects(items: { id: number; sort_order: number }[]): Promise<void> {
  const res = await fetch(`${API_BASE}/api/admin/projects/reorder`, {
    method: 'PUT',
    credentials: 'include',
    headers: adminJsonHeaders(),
    body: JSON.stringify({ items }),
  });
  if (!res.ok) {
    throw new Error('Sıralama güncellenemedi.');
  }
}

export interface GitHubSyncResult {
  finished_at: string;
  ok: boolean;
  error?: string;
  total?: number;
  added?: string[];
  updated?: string[];
  /** Panelden elle değiştirildiği için korunan README'ler */
  kept?: string[];
  failed?: string[];
  /** GitHub'da artık açık olmadığı için taslağa alınanlar */
  hidden?: string[];
  /** Canlı linki bulunan veya değişenler */
  linked?: string[];
  /** Sitedeki canlı linki açılmayanlar */
  dead_links?: string[];
  /** GitHub sunucuya yanıt vermediyse kullanılan, gece hazırlanmış listenin zamanı */
  list_time?: string;
}

export interface DemoCandidate {
  url: string;
  status: 'live' | 'dead' | 'unknown';
}

/** README'den (ve GitHub'dan) çıkarılan form alanları */
export interface ReadmeCard {
  title_tr: string | null;
  description_tr: string | null;
  description_en: string | null;
  category: string;
  tags: string[];
  cover_image_url: string | null;
  features_tr: string[];
  features_en: string[];
  /** Açıldığı denenmiş canlı link */
  demo_url: string | null;
  demo_candidates: DemoCandidate[];
  repo_name?: string;
  github_url?: string;
  stars?: number;
  forks?: number;
  readme_markdown?: string | null;
}

/**
 * Admin: Günlük GitHub eşitlemesinin son sonucu. `run` verilirse beklemeden şimdi eşitler.
 */
export async function githubSync(run = false): Promise<GitHubSyncResult | null> {
  const res = await fetch(`${API_BASE}/api/admin/projects/github-sync`, {
    method: run ? 'POST' : 'GET',
    credentials: 'include',
    headers: adminJsonHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Eşitleme yanıt vermedi. Birazdan tekrar deneyin.');
  }
  return (await res.json()).last;
}

async function adminRequest<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}/api/admin/${path}`, {
    method,
    credentials: 'include',
    headers: adminJsonHeaders(),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(typeof err.detail === 'string' ? err.detail : 'Sunucu yanıt vermedi. Birazdan tekrar deneyin.');
  }
  return res.json();
}

export interface GitHubSettings {
  auto: boolean;
  new_repos: 'publish' | 'draft';
}

export interface AdminContent {
  content: Record<string, unknown>;
  github: GitHubSettings;
  /** README'si elle yönetilen projelerin id'leri */
  manual_readmes: number[];
}

export interface AdminMessage {
  id: number;
  name: string;
  email: string;
  subject: string | null;
  message: string;
  created_at: string;
  is_read: boolean;
}

/** Repoyu ve README'sini GitHub'dan okuyup form alanlarını çıkarır; hiçbir şey kaydetmez. */
export const importGitHubMeta = (repo: string) =>
  adminRequest<ReadmeCard>(`projects/import-github-meta/${encodeURIComponent(repo.trim())}`, 'POST');
/** Yapıştırılan README'den form alanlarını çıkarır; hiçbir şey kaydetmez. */
export const parseReadme = (markdown: string, repoName: string) =>
  adminRequest<ReadmeCard>('projects/parse-readme', 'POST', { markdown, repo_name: repoName });
export const fetchAdminContent = () => adminRequest<AdminContent>('content');
export const saveContentSection = (key: string, value: unknown) => adminRequest<unknown>(`content/${key}`, 'PUT', value);
export const resetContentSection = (key: string) => adminRequest<unknown>(`content/${key}`, 'DELETE');
export const saveGitHubSettings = (value: GitHubSettings) => adminRequest<GitHubSettings>('github-settings', 'PUT', value);
export const setReadmeSource = (projectId: number, manual: boolean) =>
  adminRequest<{ manual: boolean; readme_markdown: string | null }>(`projects/${projectId}/readme-source`, 'PUT', { manual });
export const fetchMessages = () => adminRequest<AdminMessage[]>('messages');
export const markMessage = (id: number, isRead: boolean) => adminRequest<unknown>(`messages/${id}`, 'PUT', { is_read: isRead });
export const deleteMessage = (id: number) => adminRequest<unknown>(`messages/${id}`, 'DELETE');

/** Dosyayı yükler, sitede kullanılacak adresini döndürür. */
export async function uploadFile(file: Blob, name: string): Promise<string> {
  const res = await fetch(`${API_BASE}/api/admin/files?name=${encodeURIComponent(name)}`, {
    method: 'POST',
    credentials: 'include',
    headers: { ...(adminJsonHeaders() as Record<string, string>), 'Content-Type': 'application/octet-stream' },
    body: file,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Dosya yüklenemedi. Birazdan tekrar deneyin.');
  }
  return (await res.json()).url;
}

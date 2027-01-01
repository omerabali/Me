import React, { useEffect, useRef, useState, useMemo, useCallback } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Eye,
  FileText,
  Key,
  LogOut,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from 'lucide-react';
import { GithubIcon } from '../components/ui/Icons';
import { ReadmeView } from '../components/ui/ReadmeView';
import { ContentEditor } from '../components/admin/ContentEditor';
import { FileField } from '../components/admin/FileField';
import { buttonClass, primaryClass } from '../components/admin/styles';
import { Messages } from '../components/admin/Messages';
import {
  checkAdminAuth,
  createAdminProject,
  deleteAdminProject,
  fetchAdminContent,
  fetchAdminProjects,
  fetchMessages,
  importGitHubMeta,
  parseReadme,
  githubSync,
  loginAdmin,
  logoutAdmin,
  reorderAdminProjects,
  saveGitHubSettings,
  setReadmeSource,
  toProject,
  updateAdminProject,
} from '../lib/apiClient';
import { moveVisible } from '../lib/moveVisible';
import { repoOwner } from '../lib/urlResolver';
import { buildSite } from '../lib/content/content';
import { findCategory, projectTexts } from '../lib/i18n/projectLocalizer';
import type { AdminProject } from '../types/project';
import { useTranslation } from '../lib/i18n/LanguageContext';
import type { AdminContent, DemoCandidate, GitHubSettings, GitHubSyncResult, ReadmeCard } from '../lib/apiClient';

const DEMO_STATUS: Record<DemoCandidate['status'], string> = {
  live: 'açılıyor',
  dead: 'ziyaretçiye açılmıyor',
  unknown: 'şu an yanıt vermiyor',
};

const toLines = (text: string) => text.split('\n').map((line) => line.trim()).filter(Boolean);

function slugify(text: string): string {
  const trMap: Record<string, string> = {
    ç: 'c',
    ğ: 'g',
    ı: 'i',
    ö: 'o',
    ş: 's',
    ü: 'u',
    Ç: 'c',
    Ğ: 'g',
    İ: 'i',
    Ö: 'o',
    Ş: 's',
    Ü: 'u',
  };
  const cleaned = text
    .split('')
    .map((c) => trMap[c] || c)
    .join('')
    .toLowerCase()
    // Alt çizgi korunur: "quiz_app" gibi mevcut adresler kaydederken değişmesin
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '');
  return cleaned || 'proje';
}

function describeSync(last: GitHubSyncResult): string {
  const format = (iso: string) => new Date(iso).toLocaleString('tr-TR', { dateStyle: 'medium', timeStyle: 'short' });
  const when = format(last.finished_at);
  if (!last.ok) return `${when} · Eşitlenemedi: ${last.error} Sitedeki projeler olduğu gibi duruyor, yarım saat sonra yeniden denenecek.`;
  const parts = (
    [
      ['Yeni eklendi', last.added],
      ['README güncellendi', last.updated],
      ['Canlı linki bulundu', last.linked],
      ['Canlı linki açılmıyor, kontrol et', last.dead_links],
      ['Elle düzenlediğin için korundu', last.kept],
      ['README alınamadı, yeniden denenecek', last.failed],
      ['GitHub’da artık açık değil, taslağa alındı', last.hidden],
    ] as const
  )
    .filter(([, names]) => names?.length)
    .map(([label, names]) => `${label}: ${names!.join(', ')}`);
  if (!parts.length) parts.push('Değişiklik yoktu');
  if (last.list_time) {
    const stale = Date.now() - Date.parse(last.list_time) > 2 * 24 * 60 * 60 * 1000;
    // GitHub, 60 gün hiç commit atılmayan repoda zamanlanmış işleri durdurur
    parts.push(
      `GitHub listesi ${format(last.list_time)} tarihli, ` +
        (stale ? 'yenilenmiyor: Me reposunun Actions sayfasında “Deploy to GitHub Pages” işini yeniden aç' : 'sonrasında yaptıkların bu gece gelir'),
    );
  }
  return `${when} · ${parts.join(' · ')}`;
}

export const AdminPage: React.FC = () => {
  useEffect(() => {
    const robots = document.querySelector('meta[name="robots"]');
    if (robots) {
      robots.setAttribute('content', 'noindex, nofollow');
    } else {
      const meta = document.createElement('meta');
      meta.name = 'robots';
      meta.content = 'noindex, nofollow';
      document.head.appendChild(meta);
    }
    document.title = 'Yönetim Paneli';
    return () => {
      const r = document.querySelector('meta[name="robots"]');
      if (r) r.setAttribute('content', 'index, follow');
    };
  }, []);

  // Auth state
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [authLoading, setAuthLoading] = useState(false);

  // Üst sekmeler, site içeriği ve mesajlar
  const { setContent } = useTranslation();
  const [view, setView] = useState<'projects' | 'content' | 'messages'>('projects');
  const [siteContent, setSiteContent] = useState<AdminContent | null>(null);
  const [contentError, setContentError] = useState<string | null>(null);
  const [unread, setUnread] = useState(0);
  const contentDirty = useRef(false);
  const markDirty = useCallback((dirty: boolean) => {
    contentDirty.current = dirty;
  }, []);
  const canLeave = () => !contentDirty.current || window.confirm('Kaydetmediğin değişiklikler silinecek. Devam edilsin mi?');

  // Projects state
  const [projects, setProjects] = useState<AdminProject[]>([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedId, setSelectedId] = useState<number | 'new' | null>(null);

  // Editor form state
  const [formSlug, setFormSlug] = useState('');
  const [formRepoName, setFormRepoName] = useState('');
  const [formTitleTr, setFormTitleTr] = useState('');
  const [formTitleEn, setFormTitleEn] = useState('');
  const [formDescTr, setFormDescTr] = useState('');
  const [formDescEn, setFormDescEn] = useState('');
  const [formCategory, setFormCategory] = useState('software-algo');
  const [formTagsStr, setFormTagsStr] = useState('');
  const [formGithubUrl, setFormGithubUrl] = useState('');
  const [formDemoUrl, setFormDemoUrl] = useState('');
  const [demoCandidates, setDemoCandidates] = useState<DemoCandidate[] | null>(null);
  const [formFeaturesTr, setFormFeaturesTr] = useState('');
  const [formFeaturesEn, setFormFeaturesEn] = useState('');
  const [formCoverImageUrl, setFormCoverImageUrl] = useState('');
  const [formStars, setFormStars] = useState(0);
  const [formForks, setFormForks] = useState(0);
  const [formIsPublished, setFormIsPublished] = useState(false);
  const [formReadmeMarkdown, setFormReadmeMarkdown] = useState('');
  const [formSortOrder, setFormSortOrder] = useState(0);

  // Editor tabs & UI
  const [editorTab, setEditorTab] = useState<'write' | 'preview' | 'split'>('write');
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccessMsg, setSaveSuccessMsg] = useState<string | null>(null);
  const [saveErrorMsg, setSaveErrorMsg] = useState<string | null>(null);
  const [isImportingGh, setIsImportingGh] = useState(false);
  const [autofillHint, setAutofillHint] = useState<string | null>(null);

  // GitHub eşitlemesi
  const [syncMsg, setSyncMsg] = useState<string | null>(null);
  const [isSyncing, setIsSyncing] = useState(false);

  // Initial Auth Check
  useEffect(() => {
    checkAdminAuth()
      .then((res) => {
        setAuthenticated(res.authenticated);
        if (res.authenticated) {
          loadProjectsList();
        }
      })
      .catch(() => {
        setAuthenticated(false);
        setAuthError('Sunucuya ulaşılamadı. Uykudan uyanıyor olabilir; bir dakika sonra tekrar deneyin.');
      });
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    githubSync()
      .then((last) => setSyncMsg(last ? describeSync(last) : 'Henüz eşitleme yapılmadı.'))
      .catch(() => setSyncMsg('Son eşitleme bilgisi alınamadı.'));
    loadContent();
    fetchMessages()
      .then((messages) => setUnread(messages.filter((m) => !m.is_read).length))
      .catch(() => {});
  }, [authenticated]);

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => contentDirty.current && e.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, []);

  const loadContent = async () => {
    setContentError(null);
    try {
      setSiteContent(await fetchAdminContent());
    } catch (err: any) {
      setContentError(err.message);
    }
  };

  const changeGitHubSettings = async (github: GitHubSettings) => {
    try {
      await saveGitHubSettings(github);
      setSiteContent((c) => c && { ...c, github });
    } catch (err: any) {
      setSyncMsg(err.message);
    }
  };

  const panelSite = useMemo(() => buildSite(siteContent?.content ?? {}, 'tr'), [siteContent]);
  const categories = panelSite.t.categories;
  const githubBase = (panelSite.site.github || 'https://github.com/omerabali').replace(/\/$/, '');

  const isManualReadme = typeof selectedId === 'number' && !!siteContent?.manual_readmes.includes(selectedId);
  const changeReadmeSource = async (manual: boolean) => {
    if (typeof selectedId !== 'number') return;
    if (!manual && formReadmeMarkdown.trim() && !window.confirm('Buradaki README silinip GitHub’daki hali gelecek. Devam edilsin mi?')) return;
    setIsSaving(true);
    setSaveSuccessMsg(null);
    setSaveErrorMsg(null);
    try {
      const result = await setReadmeSource(selectedId, manual);
      if (!manual) setFormReadmeMarkdown(result.readme_markdown || '');
      await Promise.all([loadContent(), loadProjectsList()]);
      setSaveSuccessMsg(manual ? '✓ Bu README artık sende, eşitleme dokunmaz.' : '✓ README GitHub’dan alındı, her gün güncellenecek.');
    } catch (err: any) {
      setSaveErrorMsg(err.message);
    } finally {
      setIsSaving(false);
    }
  };

  const handleSync = async () => {
    setIsSyncing(true);
    try {
      const last = await githubSync(true);
      if (last) setSyncMsg(describeSync(last));
      await Promise.all([loadProjectsList(), loadContent()]);
    } catch (err: any) {
      setSyncMsg(err.message);
    } finally {
      setIsSyncing(false);
    }
  };

  const loadProjectsList = async () => {
    setLoading(true);
    setListError(null);
    try {
      const data = await fetchAdminProjects();
      setProjects(data);
      if (data.length > 0 && selectedId === null) {
        loadProjectIntoForm(data[0]);
      }
    } catch (err: any) {
      console.error('Admin projeleri getirilemedi:', err);
      setListError(err.message || 'Projeler yüklenemedi.');
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    setAuthLoading(true);
    try {
      await loginAdmin(password);
      setAuthenticated(true);
      await loadProjectsList();
    } catch (err: any) {
      setAuthError(err.message || 'Giriş yapılamadı.');
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = async () => {
    try {
      await logoutAdmin();
      setAuthenticated(false);
      setPassword('');
    } catch (err: any) {
      alert(`Hata: ${err.message}`);
    }
  };

  const loadProjectIntoForm = (p: AdminProject) => {
    setSelectedId(p.id);
    setFormSlug(p.slug);
    setFormRepoName(p.repo_name);
    // Form, sitede şu an görünen metinle açılır (hazır metinler dahil); kaydedince panele geçer
    const tr = projectTexts(toProject(p), 'tr');
    const en = projectTexts(toProject(p), 'en');
    setFormTitleTr(tr.title);
    setFormTitleEn(en.title);
    setFormDescTr(tr.description);
    setFormDescEn(en.description);
    setFormFeaturesTr(tr.features.join('\n'));
    setFormFeaturesEn(en.features.join('\n'));
    setDemoCandidates(null);
    setFormCategory(p.category || 'software-algo');
    setFormTagsStr(tr.tags.join(', '));
    setFormGithubUrl(p.github_url || '');
    setFormDemoUrl(p.demo_url || '');
    setFormCoverImageUrl(p.cover_image_url || '');
    setFormStars(p.stars || 0);
    setFormForks(p.forks || 0);
    setFormIsPublished(p.is_published);
    setFormReadmeMarkdown(p.readme_markdown || '');
    setFormSortOrder(p.sort_order || 0);
    setSaveSuccessMsg(null);
    setSaveErrorMsg(null);
    setAutofillHint(null);
  };

  const handleNewProject = () => {
    setSelectedId('new');
    setFormSlug('');
    setFormRepoName('');
    setFormTitleTr('');
    setFormTitleEn('');
    setFormDescTr('');
    setFormDescEn('');
    setFormFeaturesTr('');
    setFormFeaturesEn('');
    setDemoCandidates(null);
    setFormCategory('software-algo');
    setFormTagsStr('');
    setFormGithubUrl('');
    setFormDemoUrl('');
    setFormCoverImageUrl('');
    setFormStars(0);
    setFormForks(0);
    setFormIsPublished(false);
    setFormReadmeMarkdown('');
    setFormSortOrder(0); // sunucu en başa koyar
    setSaveSuccessMsg(null);
    setSaveErrorMsg(null);
    setAutofillHint(null);
  };

  // Başlık yazıldığında slug otomatik doldurulsun (eğer henüz elle düzenlenmediyse)
  const handleTitleTrChange = (val: string) => {
    setFormTitleTr(val);
    if (selectedId === 'new' || !formSlug) {
      setFormSlug(slugify(val));
    }
  };

  const editing = useRef(selectedId);
  editing.current = selectedId;
  /** Yeni projenin formuna GitHub'dan konan README */
  const importedReadme = useRef<string | null>(null);

  /** Çıkarılan bilgileri forma yazar. overwrite=false: yalnızca boş alanları doldurur. */
  const applyCard = (card: ReadmeCard, overwrite: boolean) => {
    const fill = (set: React.Dispatch<React.SetStateAction<string>>, value?: string | null) =>
      value && set((old) => (overwrite || !old.trim() ? value : old));
    fill(setFormTitleTr, card.title_tr);
    fill(setFormDescTr, card.description_tr);
    fill(setFormDescEn, card.description_en);
    fill(setFormTagsStr, card.tags.join(', '));
    fill(setFormFeaturesTr, card.features_tr.join('\n'));
    fill(setFormFeaturesEn, card.features_en.join('\n'));
    fill(setFormGithubUrl, card.github_url);
    // Panelden konmuş görsel ve link, düğmeye basılsa da değişmez; bulunan linkler alanın altında listelenir
    setFormCoverImageUrl((old) => old || card.cover_image_url || '');
    setFormDemoUrl((old) => old || card.demo_url || '');
    setDemoCandidates(card.demo_candidates);
    if (overwrite || (selectedId === 'new' && formCategory === 'software-algo')) setFormCategory(card.category);
    // Mevcut projenin adresi README başlığına göre değişmesin
    if (selectedId === 'new' && card.title_tr) fill(setFormSlug, slugify(card.title_tr));
  };

  const fillFromReadme = async (md: string, overwrite: boolean) => {
    const target = selectedId;
    setAutofillHint('README okunuyor, canlı link deneniyor...');
    try {
      const card = await parseReadme(md, formRepoName.trim());
      if (editing.current !== target) return;
      applyCard(card, overwrite);
      setAutofillHint(`✓ ${overwrite ? 'Alanlar README’den dolduruldu' : 'Boş alanlar README’den dolduruldu'}. Kaydetmeden önce kontrol et.`);
    } catch (err: any) {
      if (editing.current === target) setAutofillHint(`README okunamadı: ${err.message}`);
    }
  };

  const handleReadmeChange = (value: string) => {
    // Tek seferde çok metin gelmesi yapıştırma demektir
    if (value.trim().length - formReadmeMarkdown.trim().length > 40) fillFromReadme(value, false);
    setFormReadmeMarkdown(value);
  };

  // Repo bilgilerini ve README'yi GitHub'dan okuyup formu doldurur. onlyDemo: yalnızca canlı linki arar.
  const handleImportMeta = async (onlyDemo = false) => {
    if (!formRepoName.trim()) {
      setSaveErrorMsg('Önce GitHub repo adını yaz (örnek: Farm-Ai).');
      return;
    }
    const target = selectedId;
    setIsImportingGh(true);
    setSaveErrorMsg(null);
    try {
      const card = await importGitHubMeta(formRepoName);
      if (editing.current !== target) return;
      if (onlyDemo) {
        setDemoCandidates(card.demo_candidates);
        setFormDemoUrl((old) => old || card.demo_url || '');
      } else {
        applyCard(card, false);
        if (selectedId === 'new' && !formReadmeMarkdown.trim() && card.readme_markdown) {
          importedReadme.current = card.readme_markdown;
          setFormReadmeMarkdown(card.readme_markdown);
        }
        setFormStars(card.stars ?? 0);
        setFormForks(card.forks ?? 0);
        setAutofillHint('✓ Boş alanlar GitHub’dan dolduruldu. Kaydetmeden önce kontrol et.');
      }
    } catch (err: any) {
      if (editing.current === target) setSaveErrorMsg(err.message);
    } finally {
      setIsImportingGh(false);
    }
  };

  // Kaydet & Doğrula
  const handleSave = async (publishedStatus?: boolean) => {
    if (!formTitleTr.trim()) {
      setSaveErrorMsg('Türkçe Proje Başlığı zorunludur.');
      return;
    }
    if (!formRepoName.trim()) {
      setSaveErrorMsg('Gerçek GitHub repo adı zorunludur (resim çözümlemesi için).');
      return;
    }
    const finalSlug = slugify(formSlug || formTitleTr);
    const isPub = publishedStatus !== undefined ? publishedStatus : formIsPublished;

    // Normalizasyon: BOM kaldır, CRLF -> LF
    const normalizedMarkdown = formReadmeMarkdown
      ? formReadmeMarkdown.replace(/^\ufeff/, '').replace(/\r\n/g, '\n')
      : null;

    // README değişmediyse gönderilmez: form açıkken eşitleme güncellediyse eski metin geri yazılmasın
    const original = projects.find((p) => p.id === selectedId);
    const readmeChanged = !original || (normalizedMarkdown || '') !== (original.readme_markdown || '');

    const payload = {
      slug: finalSlug,
      repo_name: formRepoName.trim(),
      title_tr: formTitleTr.trim(),
      title_en: formTitleEn.trim() || null,
      description_tr: formDescTr.trim() || null,
      description_en: formDescEn.trim() || null,
      category: formCategory,
      tags: formTagsStr
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean),
      features_tr: toLines(formFeaturesTr),
      features_en: toLines(formFeaturesEn),
      github_url: formGithubUrl.trim() || `${githubBase}/${formRepoName.trim()}`,
      // Değişmediyse gönderilmez: form açıkken eşitlemenin bulduğu link silinmesin
      demo_url: !original || formDemoUrl.trim() !== (original.demo_url || '') ? formDemoUrl.trim() || null : undefined,
      cover_image_url: formCoverImageUrl.trim() || null,
      stars: Number(formStars) || 0,
      forks: Number(formForks) || 0,
      // Mevcut projenin sırası oklarla değişir; formdaki eski değer o sırayı geri almasın
      sort_order: selectedId === 'new' ? Number(formSortOrder) || 0 : undefined,
      is_published: isPub,
      readme_markdown: readmeChanged ? normalizedMarkdown : undefined,
    };

    setIsSaving(true);
    setSaveSuccessMsg(null);
    setSaveErrorMsg(null);

    try {
      let savedProject: AdminProject;
      if (selectedId === 'new') {
        const fromGitHub = !!normalizedMarkdown && formReadmeMarkdown === importedReadme.current;
        savedProject = await createAdminProject({ ...payload, readme_from_github: fromGitHub });
        setSelectedId(savedProject.id);
      } else {
        savedProject = await updateAdminProject(selectedId as number, payload);
      }

      // DOĞRULAMA (Kabul Kriteri 3):
      // Sunucudan dönen README uzunluğunu karşılaştır, kesilme olmadığını doğrula
      const returnedLength = savedProject.readme_markdown ? savedProject.readme_markdown.length : 0;
      const sentLength = readmeChanged ? normalizedMarkdown?.length ?? 0 : returnedLength;

      setFormIsPublished(savedProject.is_published);
      const pubLabel = savedProject.is_published
        ? 'Yayında — sitede görünür'
        : 'Taslak — sitede görünmez';

      if (sentLength === returnedLength) {
        setSaveSuccessMsg(
          `✓ Eksiksiz kaydedildi (${returnedLength.toLocaleString('tr-TR')} karakter) · ${pubLabel}`
        );
      } else {
        setSaveErrorMsg(
          `⚠️ Karakter uyuşmazlığı tespit edildi! Gönderilen: ${sentLength}, Kaydedilen: ${returnedLength}`
        );
      }

      // Proje listesini ve README kaynaklarını güncelle
      await Promise.all([loadProjectsList(), loadContent()]);
      setSelectedId(savedProject.id);
    } catch (err: any) {
      setSaveErrorMsg(err.message || 'Kayıt sırasında hata oluştu.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    if (selectedId === 'new' || selectedId === null) return;
    const confirmDelete = window.confirm(
      `"${formTitleTr}" projesini ve README dokümanını kalıcı olarak silmek istediğinizden emin misiniz?`
    );
    if (!confirmDelete) return;

    try {
      await deleteAdminProject(selectedId);
      alert('Proje başarıyla silindi.');
      setSelectedId(null);
      await loadProjectsList();
    } catch (err: any) {
      alert(`Silme hatası: ${err.message}`);
    }
  };

  const handleMoveOrder = async (id: number, direction: 'up' | 'down') => {
    const newProjects = moveVisible(projects, filteredProjects, id, direction);
    if (newProjects === projects) return;

    // sort_order değerlerini yeniden ata
    const reorderPayload = newProjects.map((p, idx) => ({
      id: p.id,
      sort_order: idx + 1,
    }));

    setProjects(newProjects);
    try {
      await reorderAdminProjects(reorderPayload);
    } catch (err) {
      console.error('Sıralama kaydedilemedi:', err);
      loadProjectsList();
    }
  };

  // Karakter & Bayt Sayacı
  const readmeCharCount = formReadmeMarkdown.length;
  const readmeByteCount = new TextEncoder().encode(formReadmeMarkdown).length;

  const filteredProjects = useMemo(() => {
    if (!searchQuery.trim()) return projects;
    const q = searchQuery.toLowerCase();
    return projects.filter(
      (p) =>
        projectTexts(toProject(p), 'tr').title.toLowerCase().includes(q) ||
        p.repo_name.toLowerCase().includes(q) ||
        p.slug.toLowerCase().includes(q)
    );
  }, [projects, searchQuery]);

  // LOGIN EKRANI
  if (authenticated === false) {
    return (
      <div className="flex min-h-[80vh] items-center justify-center p-4">
        <div className="neo-card w-full max-w-md p-8">
          <div className="text-center space-y-2 mb-6">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/10 text-accent">
              <Key className="h-6 w-6" />
            </div>
            <h1 className="font-display text-xl font-bold text-ink">Portfolyo Admin Girişi</h1>
            <p className="text-xs text-ink-2">
              Yalnızca yönetici şifresi · JWT oturum · SHA-256
            </p>
          </div>

          <form onSubmit={handleLogin} className="space-y-4" autoComplete="off">
            <div>
              <label className="block text-xs font-semibold text-ink-2 mb-1.5">
                Yönetici Şifresi
              </label>
              <input
                type="password"
                name="admin_password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Şifrenizi girin..."
                required
                autoComplete="current-password"
                autoFocus
                className="w-full rounded-xl border border-rule bg-surface px-4 py-2.5 text-sm text-ink placeholder:text-ink-3 focus:border-accent focus:outline-none"
              />
            </div>

            {authError && (
              <div className="flex items-center gap-2 rounded-xl bg-rose-500/10 border border-rose-500/20 p-3 text-xs text-rose-500 font-medium">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>{authError}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={authLoading}
              className="w-full rounded-xl bg-accent-solid px-4 py-2.5 text-sm font-semibold text-white transition-opacity hover:opacity-90 disabled:opacity-50 cursor-pointer"
            >
              {authLoading ? 'Doğrulanıyor...' : 'Giriş Yap'}
            </button>
          </form>
        </div>
      </div>
    );
  }

  if (authenticated === null) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <RefreshCw className="h-6 w-6 animate-spin text-accent" />
      </div>
    );
  }

  // YÖNETİM PANELİ (İKİ SÜTUNLU MASAÜSTÜ ARAYÜZÜ)
  return (
    <div className="mx-auto max-w-[1600px] px-4 py-6 sm:px-6">
      {/* Üst Bar */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-4 border-b border-rule pb-4">
        <div>
          <h1 className="font-display text-xl font-bold text-ink">Yönetim Paneli</h1>
          <nav aria-label="Panel" className="mt-3 flex flex-wrap gap-1">
            {(
              [
                ['projects', 'Projeler ve README'],
                ['content', 'Site içeriği'],
                ['messages', unread ? `Mesajlar (${unread} yeni)` : 'Mesajlar'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-current={view === id ? 'page' : undefined}
                onClick={() => view !== id && canLeave() && setView(id)}
                className={`rounded-xl px-3 py-2 text-xs font-semibold cursor-pointer ${
                  view === id ? 'bg-accent/10 text-accent' : 'text-ink-2 hover:bg-paper-sunk hover:text-ink'
                }`}
              >
                {label}
              </button>
            ))}
          </nav>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <a href={import.meta.env.BASE_URL} target="_blank" rel="noopener noreferrer" className={buttonClass}>
            <Eye className="h-3.5 w-3.5" />
            <span>Siteyi aç</span>
          </a>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rule bg-surface px-3 py-2 text-xs font-medium text-ink-2 hover:border-ink hover:text-ink cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Çıkış</span>
          </button>
        </div>
      </div>

      {view === 'content' &&
        (siteContent ? (
          <ContentEditor
            docs={siteContent.content}
            projects={projects}
            onSaved={(content) => {
              setSiteContent({ ...siteContent, content });
              setContent(content);
            }}
            onDirty={markDirty}
            canLeave={canLeave}
          />
        ) : (
          <div className="flex items-center gap-3 text-xs text-ink-2">
            <span role="status">{contentError ? `İçerik yüklenemedi: ${contentError}` : 'İçerik yükleniyor...'}</span>
            {contentError && (
              <button type="button" onClick={loadContent} className={buttonClass}>Tekrar dene</button>
            )}
          </div>
        ))}

      {view === 'messages' && <Messages onUnread={setUnread} />}

      {view === 'projects' && (
        <>
      {/* GitHub eşitlemesi */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 space-y-2">
          {siteContent && (
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-ink">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={siteContent.github.auto}
                  onChange={(e) => changeGitHubSettings({ ...siteContent.github, auto: e.target.checked })}
                  className="h-4 w-4 accent-accent"
                />
                Her gün GitHub’dan kendiliğinden güncelle
              </label>
              <label className="flex items-center gap-2">
                Yeni repolar
                <select
                  value={siteContent.github.new_repos}
                  onChange={(e) => changeGitHubSettings({ ...siteContent.github, new_repos: e.target.value as GitHubSettings['new_repos'] })}
                  className="rounded-lg border border-rule bg-surface px-2 py-1 text-xs text-ink"
                >
                  <option value="publish">hemen yayınlansın</option>
                  <option value="draft">taslak olarak beklesin</option>
                </select>
              </label>
            </div>
          )}
          <p role="status" className="max-w-3xl text-xs text-ink-2">
            {projects.length} proje
            {isSyncing ? ' · GitHub’dan çekiliyor, bir dakika sürebilir...' : syncMsg && ` · Son eşitleme: ${syncMsg}`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={handleSync} disabled={isSyncing} className={buttonClass}>
            <RefreshCw className={`h-3.5 w-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
            <span>Şimdi eşitle</span>
          </button>
          <button type="button" onClick={handleNewProject} className={primaryClass}>
            <Plus className="h-4 w-4" />
            <span>Yeni proje ekle</span>
          </button>
        </div>
      </div>

      {/* İki Sütunlu Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* SOL SÜTUN: Proje Listesi (lg:col-span-4) */}
        <div className="lg:col-span-4 neo-card flex flex-col h-[85vh]">
          {/* Arama */}
          <div className="p-4 border-b border-rule">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-3" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Projelerde ara..."
                className="w-full rounded-xl border border-rule bg-surface py-2 pl-9 pr-3 text-xs text-ink placeholder:text-ink-3 focus:border-accent focus:outline-none"
              />
            </div>
          </div>

          {/* Liste */}
          <div className="flex-1 overflow-y-auto divide-y divide-rule/60 p-2 space-y-1">
            {loading ? (
              <div className="p-8 text-center text-xs text-ink-3">Projeler yükleniyor...</div>
            ) : listError ? (
              <div className="p-8 text-center text-xs text-rose-500">{listError}</div>
            ) : filteredProjects.length === 0 ? (
              <div className="p-8 text-center text-xs text-ink-3">Proje bulunamadı.</div>
            ) : (
              filteredProjects.map((p, index) => {
                const isSelected = selectedId === p.id;
                return (
                  <div
                    key={p.id}
                    onClick={() => loadProjectIntoForm(p)}
                    className={`group flex items-center justify-between rounded-xl p-3 cursor-pointer transition-colors ${
                      isSelected
                        ? 'bg-accent/10 border border-accent/40'
                        : 'hover:bg-surface border border-transparent'
                    }`}
                  >
                    <div className="min-w-0 flex-1 pr-2">
                      <div className="flex items-center gap-2">
                        <span className="font-display text-xs font-bold text-ink truncate">
                          {projectTexts(toProject(p), 'tr').title || p.repo_name}
                        </span>
                        {p.is_published ? (
                          <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 text-[9px] font-bold text-emerald-600 dark:text-emerald-400">
                            YAYINDA
                          </span>
                        ) : (
                          <span className="rounded bg-amber-500/10 px-1.5 py-0.5 text-[9px] font-bold text-amber-600 dark:text-amber-400">
                            TASLAK
                          </span>
                        )}
                      </div>

                      <div className="mt-1 flex items-center gap-2 text-[10px] text-ink-2">
                        <span className="font-mono text-ink-2">{p.repo_name}</span>
                        <span className="text-ink-3">·</span>
                        {p.has_readme ? (
                          <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                            README Var
                          </span>
                        ) : (
                          <span className="text-ink-2">README Yok</span>
                        )}
                      </div>
                    </div>

                    {/* Sıralama Butonları */}
                    <div className="flex flex-col gap-0.5 opacity-60 group-hover:opacity-100">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleMoveOrder(p.id, 'up');
                        }}
                        disabled={index === 0}
                        className="rounded p-1 hover:bg-paper disabled:opacity-20 cursor-pointer"
                        title="Yukarı taşı"
                      >
                        <ArrowUp className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleMoveOrder(p.id, 'down');
                        }}
                        disabled={index === filteredProjects.length - 1}
                        className="rounded p-1 hover:bg-paper disabled:opacity-20 cursor-pointer"
                        title="Aşağı taşı"
                      >
                        <ArrowDown className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* SAĞ SÜTUN: Editör & Canlı Önizleme (lg:col-span-8) */}
        <div className="lg:col-span-8 neo-card flex flex-col h-[85vh] overflow-hidden">
          {selectedId === null ? (
            <div className="flex flex-1 items-center justify-center p-8 text-center text-ink-3">
              Sol taraftan bir proje seçin veya "Yeni Proje Ekle" butonuna tıklayın.
            </div>
          ) : (
            <div className="flex flex-col h-full overflow-y-auto p-6 space-y-6">
              {/* Form Üst Bilgi & Aksiyonlar */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4">
                <div className="flex items-center gap-2">
                  <span className="font-display text-base font-bold text-ink">
                    {selectedId === 'new' ? 'Yeni Proje Oluştur' : `Düzenle: ${formTitleTr}`}
                  </span>
                  {selectedId !== 'new' && (
                    <a
                      href={`/projects/${formSlug}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-accent hover:underline ml-2"
                    >
                      <Eye className="h-3 w-3" />
                      <span>Sitede Gör</span>
                    </a>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {selectedId !== 'new' && (
                    <button
                      type="button"
                      onClick={handleDelete}
                      className="inline-flex items-center gap-1 rounded-xl border border-rose-500/20 bg-rose-500/10 px-3 py-1.5 text-xs font-semibold text-rose-500 hover:bg-rose-500/20 cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      <span>Sil</span>
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => handleSave(false)}
                    disabled={isSaving}
                    className="rounded-xl border border-rule bg-surface px-3 py-1.5 text-xs font-semibold text-ink hover:border-ink cursor-pointer disabled:opacity-50"
                  >
                    Taslak Kaydet
                  </button>

                  <button
                    type="button"
                    onClick={() => handleSave(true)}
                    disabled={isSaving}
                    className="rounded-xl bg-accent-solid px-4 py-1.5 text-xs font-semibold text-white hover:opacity-90 cursor-pointer disabled:opacity-50"
                  >
                    {isSaving ? 'Kaydediliyor...' : 'Kaydet & Yayınla'}
                  </button>
                </div>
              </div>

              {/* Bildirim Mesajları (Başarılı / Hata / Oto-dolum) */}
              {saveSuccessMsg && (
                <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/20 p-3 text-xs text-emerald-600 dark:text-emerald-400 font-medium">
                  {saveSuccessMsg}
                </div>
              )}
              {saveErrorMsg && (
                <div className="rounded-xl bg-rose-500/10 border border-rose-500/20 p-3 text-xs text-rose-500 font-medium">
                  {saveErrorMsg}
                </div>
              )}
              {autofillHint && (
                <div className="rounded-xl bg-sky-500/10 border border-sky-500/20 p-3 text-xs text-sky-700 dark:text-sky-300 font-medium">
                  {autofillHint}
                </div>
              )}
              <p className="text-[11px] text-ink-3">
                Durum:{' '}
                <span className={formIsPublished ? 'text-emerald-600 font-semibold' : 'text-amber-600 font-semibold'}>
                  {formIsPublished ? 'Yayında' : 'Taslak'}
                </span>
                {' · '}
                Sitede görünmesi için <strong>Kaydet &amp; Yayınla</strong> kullan.
              </p>

              {/* Temel Proje Form Alanları */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">
                    Başlık (Türkçe) *
                  </label>
                  <input
                    type="text"
                    value={formTitleTr}
                    onChange={(e) => handleTitleTrChange(e.target.value)}
                    placeholder="Örn: Otel Yönetim Sistemi"
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">
                    Başlık (İngilizce)
                  </label>
                  <input
                    type="text"
                    value={formTitleEn}
                    onChange={(e) => setFormTitleEn(e.target.value)}
                    placeholder="Örn: Hotel Management System"
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="block text-xs font-semibold text-ink-2">
                      GitHub Repo Adı *
                    </label>
                    <button
                      type="button"
                      onClick={() => handleImportMeta()}
                      disabled={isImportingGh}
                      className="text-[10px] text-accent hover:underline flex items-center gap-1 whitespace-nowrap cursor-pointer disabled:opacity-50"
                    >
                      <GithubIcon className="h-3 w-3" />
                      <span>{isImportingGh ? 'Çekiliyor...' : 'Bilgileri GitHub’dan doldur'}</span>
                    </button>
                  </div>
                  <input
                    type="text"
                    value={formRepoName}
                    onChange={(e) => setFormRepoName(e.target.value)}
                    placeholder="Örn: Me veya HotelMailBot"
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink font-mono focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">
                    URL Slug * (Otomatik üretilir, düzenlenebilir)
                  </label>
                  <input
                    type="text"
                    value={formSlug}
                    onChange={(e) => setFormSlug(slugify(e.target.value))}
                    placeholder="otel-yonetim-sistemi"
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink font-mono focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">Kategori</label>
                  <select
                    value={findCategory(formCategory, categories)?.id ?? ''}
                    onChange={(e) => setFormCategory(e.target.value)}
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  >
                    {!findCategory(formCategory, categories) && <option value="">Kategorisiz</option>}
                    {categories.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.title}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">
                    Teknoloji Etiketleri (virgülle ayırın)
                  </label>
                  <input
                    type="text"
                    value={formTagsStr}
                    onChange={(e) => setFormTagsStr(e.target.value)}
                    placeholder="React 19, TypeScript, PostgreSQL, Tailwind"
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">GitHub URL</label>
                  <input
                    type="url"
                    value={formGithubUrl}
                    onChange={(e) => setFormGithubUrl(e.target.value)}
                    placeholder={`${githubBase}/...`}
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label htmlFor="demo-url" className="block text-xs font-semibold text-ink-2">
                      Canlı link
                    </label>
                    <button
                      type="button"
                      onClick={() => handleImportMeta(true)}
                      disabled={isImportingGh}
                      className="text-[10px] text-accent hover:underline cursor-pointer disabled:opacity-50"
                    >
                      {isImportingGh ? 'Aranıyor...' : 'GitHub’dan bul'}
                    </button>
                  </div>
                  <input
                    id="demo-url"
                    type="url"
                    value={formDemoUrl}
                    onChange={(e) => setFormDemoUrl(e.target.value)}
                    placeholder="https://..."
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  />
                  {demoCandidates && (
                    <ul role="status" className="mt-1.5 space-y-1 text-[11px] text-ink-2">
                      {demoCandidates.length === 0 && <li>README’de ve GitHub’da canlı link bulunamadı.</li>}
                      {demoCandidates.map((c) => (
                        <li key={c.url} className="flex flex-wrap items-center gap-x-2">
                          <span className="break-all">{c.url}</span>
                          <span className={c.status === 'live' ? 'font-semibold text-emerald-700' : 'font-semibold text-rose-600'}>{DEMO_STATUS[c.status]}</span>
                          {c.url !== formDemoUrl && c.status !== 'dead' && (
                            <button type="button" onClick={() => setFormDemoUrl(c.url)} className="font-semibold text-accent hover:underline cursor-pointer">
                              Bunu kullan
                            </button>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="mt-1 text-[11px] text-ink-2">
                    Boşsa her gün README’den ve GitHub’daki Website alanından bulunur. Yazdığın link değişmez, sildiğin geri gelmez.
                  </p>
                </div>
              </div>

              {/* Açıklamalar */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">
                    Kart Açıklaması (Türkçe)
                  </label>
                  <textarea
                    rows={2}
                    value={formDescTr}
                    onChange={(e) => setFormDescTr(e.target.value)}
                    placeholder="Kart üzerinde görünecek kısa özet..."
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-ink-2 mb-1">
                    Kart Açıklaması (İngilizce)
                  </label>
                  <textarea
                    rows={2}
                    value={formDescEn}
                    onChange={(e) => setFormDescEn(e.target.value)}
                    placeholder="Card summary in English (optional)..."
                    className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                  />
                </div>
              </div>

              {/* Maddeler */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {(
                  [
                    ['features-tr', 'Öne çıkan maddeler (Türkçe)', formFeaturesTr, setFormFeaturesTr],
                    ['features-en', 'Öne çıkan maddeler (İngilizce)', formFeaturesEn, setFormFeaturesEn],
                  ] as const
                ).map(([id, label, value, set]) => (
                  <div key={id}>
                    <label htmlFor={id} className="block text-xs font-semibold text-ink-2 mb-1">{label}</label>
                    <textarea
                      id={id}
                      rows={3}
                      value={value}
                      onChange={(e) => set(e.target.value)}
                      placeholder="Her satıra bir tane"
                      className="w-full rounded-xl border border-rule bg-surface px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none"
                    />
                  </div>
                ))}
              </div>

              <FileField
                kind="image"
                label="Kapak görseli"
                hint="Proje ana sayfada öne çıkarıldığında görünür"
                value={formCoverImageUrl}
                onChange={setFormCoverImageUrl}
              />

              {/* README ALANI (BÖLÜM 6 KRİTİK ALAN) */}
              <div className="border-t border-rule pt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-ink/15 bg-paper-sunk p-3 text-xs text-ink-2">
                  <p className="min-w-0 flex-1 basis-60">
                    {selectedId === 'new'
                      ? 'README’yi elle yazabilir ya da boş bırakabilirsin; boşsa ilk eşitlemede GitHub’dan gelir.'
                      : isManualReadme
                        ? 'Bu README’yi sen yönetiyorsun, günlük eşitleme dokunmaz.'
                        : 'Bu README her gün GitHub’dan geliyor. Burada değiştirip kaydedersen senin yönetimine geçer.'}
                  </p>
                  {selectedId !== 'new' && (
                    <div className="flex flex-wrap gap-2">
                      {!isManualReadme && (
                        <button type="button" disabled={isSaving} onClick={() => changeReadmeSource(true)} className={buttonClass}>
                          Eşitleme dokunmasın
                        </button>
                      )}
                      <button type="button" disabled={isSaving} onClick={() => changeReadmeSource(false)} className={buttonClass}>
                        README’yi GitHub’dan al
                      </button>
                    </div>
                  )}
                </div>

                {/* README İpucu Kutusu */}
                <div className="rounded-xl border border-accent/20 bg-accent/5 p-3.5 text-xs text-ink-2 leading-relaxed">
                  <strong className="text-accent font-semibold block mb-0.5">
                    💡 README Kopyalama İpucu:
                  </strong>
                  GitHub'da README dosyasını açın → sağ üstteki <strong>Copy raw file</strong> (veya{' '}
                  <strong>Raw</strong> sekmesi → tümünü seç) ile <strong>ham markdown'ı</strong>{' '}
                  kopyalayın. Sayfada görünen render halini kopyalamayın, markdown biçimi kaybolur.
                </div>

                {/* Bilinen Sınırlar Notu */}
                <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] text-ink-2">
                  <strong>Not:</strong> Repo private ise göreli resimler herkese açık CDN'den
                  yüklenemez. Public repolarda tüm göreli resimler otomatik jsDelivr CDN ve GitHub
                  Raw fallback zinciri üzerinden çözümlenir.
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => fillFromReadme(formReadmeMarkdown, true)}
                    disabled={!formReadmeMarkdown.trim()}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-accent/30 bg-accent/10 px-3 py-1.5 text-xs font-semibold text-accent hover:bg-accent/20 disabled:opacity-40 cursor-pointer"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    <span>README’den üst alanları doldur</span>
                  </button>
                  <span className="text-[11px] text-ink-3">
                    Yapıştırınca boş alanlar otomatik dolar; bu buton üzerine yazar.
                  </span>
                </div>

                {/* Sekmeler & Sayaç */}
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-2">
                  <div className="flex items-center gap-1 rounded-xl border border-rule bg-surface p-1">
                    <button
                      type="button"
                      onClick={() => setEditorTab('write')}
                      className={`px-3 py-1 text-xs font-semibold rounded-lg transition-colors cursor-pointer ${
                        editorTab === 'write' ? 'bg-paper text-ink shadow-xs' : 'text-ink-3 hover:text-ink'
                      }`}
                    >
                      Yaz
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditorTab('preview')}
                      className={`px-3 py-1 text-xs font-semibold rounded-lg transition-colors cursor-pointer ${
                        editorTab === 'preview' ? 'bg-paper text-ink shadow-xs' : 'text-ink-3 hover:text-ink'
                      }`}
                    >
                      Canlı Önizleme
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditorTab('split')}
                      className={`hidden sm:block px-3 py-1 text-xs font-semibold rounded-lg transition-colors cursor-pointer ${
                        editorTab === 'split' ? 'bg-paper text-ink shadow-xs' : 'text-ink-3 hover:text-ink'
                      }`}
                    >
                      Yan Yana
                    </button>
                  </div>

                  <div className="text-xs font-mono text-ink-3">
                    <span>{readmeCharCount.toLocaleString('tr-TR')} karakter</span>
                    <span className="mx-2">·</span>
                    <span>{(readmeByteCount / 1024).toFixed(1)} KB</span>
                  </div>
                </div>

                {/* Editör / Önizleme Alanı */}
                <div className="min-h-[420px]">
                  {editorTab === 'write' && (
                    <textarea
                      rows={18}
                      value={formReadmeMarkdown}
                      onChange={(e) => handleReadmeChange(e.target.value)}
                      placeholder="# Proje Başlığı&#10;&#10;GitHub'dan kopyaladığınız ham markdown'ı buraya yapıştırın..."
                      className="w-full rounded-2xl border border-rule bg-surface p-4 font-mono text-xs text-ink leading-relaxed focus:border-accent focus:outline-none"
                    />
                  )}

                  {editorTab === 'preview' && (
                    <div className="rounded-2xl border border-rule bg-paper p-6 overflow-y-auto max-h-[600px]">
                      {formReadmeMarkdown ? (
                        <ReadmeView owner={repoOwner(formGithubUrl)} repo={formRepoName || 'Me'} md={formReadmeMarkdown} />
                      ) : (
                        <p className="text-xs text-ink-3 italic">Henüz markdown içeriği girilmedi.</p>
                      )}
                    </div>
                  )}

                  {editorTab === 'split' && (
                    <div className="grid grid-cols-2 gap-4">
                      <textarea
                        rows={18}
                        value={formReadmeMarkdown}
                        onChange={(e) => handleReadmeChange(e.target.value)}
                        placeholder="Ham markdown..."
                        className="w-full rounded-2xl border border-rule bg-surface p-4 font-mono text-xs text-ink leading-relaxed focus:border-accent focus:outline-none"
                      />
                      <div className="rounded-2xl border border-rule bg-paper p-6 overflow-y-auto max-h-[600px]">
                        {formReadmeMarkdown ? (
                          <ReadmeView owner={repoOwner(formGithubUrl)} repo={formRepoName || 'Me'} md={formReadmeMarkdown} />
                        ) : (
                          <p className="text-xs text-ink-3 italic">Henüz markdown içeriği girilmedi.</p>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
        </>
      )}
    </div>
  );
};

export default AdminPage;

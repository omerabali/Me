import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PageLoadError } from '../components/ui/PageLoadError';
import { loadPage } from './lazyPage';

const Page = () => null;
const missingFile = () => Promise.reject(new Error('Failed to fetch dynamically imported module'));
const NOTHING_YET = Symbol('bekliyor');
const settled = <T>(promise: Promise<T>) =>
  Promise.race([promise, new Promise((resolve) => setTimeout(() => resolve(NOTHING_YET), 10))]);

describe('loadPage', () => {
  const reload = vi.fn();
  let storage: Map<string, string>;

  beforeEach(() => {
    storage = new Map();
    vi.stubGlobal('sessionStorage', {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, value: string) => storage.set(key, value),
      removeItem: (key: string) => storage.delete(key),
    });
    vi.stubGlobal('window', { location: { reload } });
    vi.stubGlobal('navigator', { onLine: true });
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    reload.mockReset();
  });

  it('returns the page', async () => {
    expect(await loadPage(async () => Page)).toEqual({ default: Page });
    expect(reload).not.toHaveBeenCalled();
  });

  it('reloads once when the file is gone after a new release', async () => {
    expect(await settled(loadPage(missingFile))).toBe(NOTHING_YET);
    expect(reload).toHaveBeenCalledOnce();

    // Yenilenen sayfada dosya bulunur; sonraki sürümde yeniden yenileyebilsin
    await loadPage(async () => Page);
    expect(await settled(loadPage(missingFile))).toBe(NOTHING_YET);
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it('shows a message instead of reloading forever', async () => {
    await settled(loadPage(missingFile));
    expect(await loadPage(missingFile)).toEqual({ default: PageLoadError });
    expect(reload).toHaveBeenCalledOnce();
  });

  it('does not reload without a connection', async () => {
    vi.stubGlobal('navigator', { onLine: false });
    expect(await loadPage(missingFile)).toEqual({ default: PageLoadError });
    expect(reload).not.toHaveBeenCalled();
  });
});

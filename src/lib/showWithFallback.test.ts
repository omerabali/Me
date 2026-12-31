import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FALLBACK_AFTER_MS, showWithFallback } from './showWithFallback';

/** Yanıtı testin istediği anda gelen istek. */
function pending() {
  let resolve!: (data: string) => void;
  let reject!: (err: Error) => void;
  const promise = new Promise<string>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('showWithFallback', () => {
  const show = vi.fn();
  const onFailure = vi.fn();
  const shown = () => show.mock.calls.map(([data]) => data);

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(console, 'warn').mockImplementation(() => {});
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    show.mockReset();
    onFailure.mockReset();
  });

  it('never shows the backup when the API is quick', async () => {
    const api = pending();
    showWithFallback(api.promise, () => 'backup', show, onFailure);
    api.resolve('live');
    await vi.advanceTimersByTimeAsync(FALLBACK_AFTER_MS * 2);

    expect(shown()).toEqual(['live']);
  });

  it('shows the backup while the API wakes up, then replaces it', async () => {
    const api = pending();
    showWithFallback(api.promise, () => 'backup', show, onFailure);
    await vi.advanceTimersByTimeAsync(FALLBACK_AFTER_MS - 1);
    expect(shown()).toEqual([]);

    await vi.advanceTimersByTimeAsync(1);
    expect(shown()).toEqual(['backup']);

    api.resolve('live');
    await vi.advanceTimersByTimeAsync(0);
    expect(shown()).toEqual(['backup', 'live']);
  });

  it('shows the backup at once when the API fails', async () => {
    const api = pending();
    showWithFallback(api.promise, () => 'backup', show, onFailure);
    api.reject(new Error('502'));
    await vi.advanceTimersByTimeAsync(0);

    expect(shown()).toEqual(['backup']);
    expect(onFailure).not.toHaveBeenCalled();
  });

  it('keeps waiting without a backup and reports the failure only when the API fails', async () => {
    const api = pending();
    showWithFallback(api.promise, () => null, show, onFailure);
    await vi.advanceTimersByTimeAsync(FALLBACK_AFTER_MS);
    expect(onFailure).not.toHaveBeenCalled();

    api.reject(new Error('offline'));
    await vi.advanceTimersByTimeAsync(0);
    expect(onFailure).toHaveBeenCalledOnce();
    expect(shown()).toEqual([]);
  });

  it('does not let a slow backup overwrite the live answer', async () => {
    const api = pending();
    const backup = pending();
    showWithFallback(api.promise, () => backup.promise, show, onFailure);
    await vi.advanceTimersByTimeAsync(FALLBACK_AFTER_MS);
    api.resolve('live');
    await vi.advanceTimersByTimeAsync(0);
    backup.resolve('backup');
    await vi.advanceTimersByTimeAsync(0);

    expect(shown()).toEqual(['live']);
  });

  it('shows nothing after it is cancelled', async () => {
    const api = pending();
    const cancel = showWithFallback(api.promise, () => 'backup', show, onFailure);
    cancel();
    await vi.advanceTimersByTimeAsync(FALLBACK_AFTER_MS);
    api.resolve('live');
    await vi.advanceTimersByTimeAsync(0);

    expect(shown()).toEqual([]);
  });
});

/** API bu sürede yanıt vermezse (uykudaki Render ~20 sn'de uyanır) koddaki yedek gösterilir. */
export const FALLBACK_AFTER_MS = 2500;

/**
 * API yanıtını `show` ile gösterir. Yanıt gecikirse önce yedeği gösterir, yanıt gelince yerine onu koyar.
 * İstek hata verirse yedekte kalır; yedek de yoksa `onFailure` çağrılır.
 * Dönen fonksiyon bundan sonraki bütün gösterimleri iptal eder.
 */
export function showWithFallback<T>(
  request: Promise<T>,
  loadFallback: () => T | null | Promise<T | null>,
  show: (data: T) => void,
  onFailure: () => void = () => {}
): () => void {
  let active = true;

  const showFallback = async (requestFailed: boolean) => {
    const data = await loadFallback();
    if (!active) return;
    if (data !== null) show(data);
    else if (requestFailed) onFailure();
  };
  const timer = setTimeout(() => showFallback(false), FALLBACK_AFTER_MS);

  const stop = () => {
    active = false;
    clearTimeout(timer);
  };

  request.then(
    (data) => {
      if (!active) return;
      stop();
      show(data);
    },
    (err) => {
      if (!active) return;
      clearTimeout(timer);
      console.warn('API yanıt vermedi, koddaki yedek gösteriliyor:', err);
      showFallback(true);
    }
  );

  return stop;
}

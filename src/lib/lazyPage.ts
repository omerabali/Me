import { lazy, type ComponentType } from 'react';
import { PageLoadError } from '../components/ui/PageLoadError';

const RELOADED = 'page-reloaded';

/**
 * Site güncellenince açık sekmenin bildiği eski dosya silinmiş olur; o zaman sayfa bir kez yenilenir.
 * Yine inmezse ya da bağlantı yoksa hata mesajı gösterilir.
 */
export async function loadPage(load: () => Promise<ComponentType>): Promise<{ default: ComponentType }> {
  try {
    const page = await load();
    sessionStorage.removeItem(RELOADED);
    return { default: page };
  } catch (err) {
    if (sessionStorage.getItem(RELOADED) || !navigator.onLine) {
      sessionStorage.removeItem(RELOADED);
      console.error('Sayfa yüklenemedi:', err);
      return { default: PageLoadError };
    }
    sessionStorage.setItem(RELOADED, '1');
    window.location.reload();
    return new Promise(() => {}); // yenilenene kadar bekle
  }
}

/** Kodu ana dosyaya girmeyen, yalnızca açılınca indirilen sayfa. */
export const lazyPage = (load: () => Promise<ComponentType>) => lazy(() => loadPage(load));

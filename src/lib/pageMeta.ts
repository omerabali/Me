/** Sekme başlığını ve arama/paylaşım açıklamasını değiştirir. */
export function setPageMeta(title: string, description?: string | null): void {
  document.title = title;
  const set = (selector: string, value?: string | null) => value && document.querySelector(selector)?.setAttribute('content', value);
  set('meta[property="og:title"]', title);
  set('meta[name="twitter:title"]', title);
  for (const selector of ['meta[name="description"]', 'meta[property="og:description"]', 'meta[name="twitter:description"]']) set(selector, description);
}

/** Tarayıcı sekmesindeki simge */
export function setPageIcon(href: string): void {
  const link = document.querySelector('link[rel="icon"]');
  if (!link || link.getAttribute('href') === href) return;
  link.removeAttribute('type');
  link.removeAttribute('sizes');
  link.setAttribute('href', href);
}

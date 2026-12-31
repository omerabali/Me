/**
 * Öğeyi, ekranda (arama sonucunda) görünen komşusunun önüne veya arkasına taşır.
 * Diğer öğelerin sırası değişmez. Görünen komşu yoksa listeyi olduğu gibi döndürür.
 */
export function moveVisible<T extends { id: number }>(
  all: T[],
  visible: T[],
  id: number,
  direction: 'up' | 'down'
): T[] {
  const neighbor = visible[visible.findIndex((item) => item.id === id) + (direction === 'up' ? -1 : 1)];
  const moved = all.find((item) => item.id === id);
  if (!neighbor || !moved) return all;

  const rest = all.filter((item) => item.id !== id);
  const target = rest.findIndex((item) => item.id === neighbor.id) + (direction === 'up' ? 0 : 1);
  return [...rest.slice(0, target), moved, ...rest.slice(target)];
}

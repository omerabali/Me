import { isValidElement, type ReactNode } from 'react';

/**
 * React düğümünün içindeki düz metin.
 * Renklendirilmiş kod iç içe <span>'lerden oluşur; String() bunları "[object Object]" yapar.
 */
export function nodeText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(nodeText).join('');
  if (isValidElement<{ children?: ReactNode }>(node)) return nodeText(node.props.children);
  return '';
}

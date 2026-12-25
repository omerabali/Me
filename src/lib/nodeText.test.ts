import { createElement } from 'react';
import { describe, expect, it } from 'vitest';
import { nodeText } from './nodeText';

describe('nodeText', () => {
  it('reads highlighted code as plain text', () => {
    // rehype-highlight çıktısı: <span>const</span> a = <span>1</span>;
    const highlighted = [
      createElement('span', { key: 0, className: 'hljs-keyword' }, 'const'),
      ' a = ',
      createElement('span', { key: 1 }, createElement('span', { className: 'hljs-number' }, 1)),
      ';\n',
    ];

    expect(nodeText(highlighted)).toBe('const a = 1;\n');
  });

  it('returns an empty string when there is no text', () => {
    expect([null, undefined, false, []].map(nodeText)).toEqual(['', '', '', '']);
  });
});

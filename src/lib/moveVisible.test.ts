import { describe, expect, it } from 'vitest';
import { moveVisible } from './moveVisible';

const all = [1, 2, 3, 4, 5].map((id) => ({ id }));
const only = (...ids: number[]) => all.filter((item) => ids.includes(item.id));
const order = (items: { id: number }[]) => items.map((item) => item.id).join('');

describe('moveVisible', () => {
  it('swaps neighbours in the full list', () => {
    expect(order(moveVisible(all, all, 3, 'up'))).toBe('13245');
    expect(order(moveVisible(all, all, 3, 'down'))).toBe('12435');
  });

  it('moves past the neighbour that is visible in the search results', () => {
    const visible = only(2, 5);

    expect(order(moveVisible(all, visible, 5, 'up'))).toBe('15234');
    expect(order(moveVisible(all, visible, 2, 'down'))).toBe('13452');
  });

  it('returns the same list at the edges', () => {
    expect(moveVisible(all, all, 1, 'up')).toBe(all);
    expect(moveVisible(all, only(2, 5), 5, 'down')).toBe(all);
    expect(moveVisible(all, [], 3, 'up')).toBe(all);
  });
});

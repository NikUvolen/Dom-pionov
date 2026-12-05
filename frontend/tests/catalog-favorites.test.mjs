import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  availabilityLabel,
  confirmedOriginalName,
  stageAvailabilityFor,
} from '../src/visual-ui.mjs';
import {
  clearGuestFavorites,
  loadGuestFavorites,
  normalizeFavoriteIds,
  saveGuestFavorites,
} from '../src/favorites-storage.mjs';

test('confirmedOriginalName hides matching Russian names and unconfirmed placeholders', () => {
  assert.equal(
    confirmedOriginalName({
      nameRu: 'Боул оф Крим',
      originalName: 'Bowl of Cream',
      visualProfileId: 'pv-001',
    }),
    'Bowl of Cream',
  );
  assert.equal(
    confirmedOriginalName({
      nameRu: 'Москвич',
      originalName: 'Москвич',
      visualProfileId: 'pv-017',
    }),
    '',
  );
  for (const [id, orig] of [
    ['pv-004', 'White'],
    ['pv-007', 'Argentina'],
    ['pv-009', 'Zura Hayes'],
    ['pv-016', 'Double Pink'],
  ]) {
    assert.equal(
      confirmedOriginalName({
        nameRu: 'Сорт',
        originalName: orig,
        visualProfileId: id,
      }),
      '',
    );
  }
});

test('stageAvailabilityFor and availabilityLabel map stock, preorder, and unavailable states', () => {
  const variety = {
    availability: { BUD: 4, OPEN: 0 },
    stage_availability: {
      BUD: { stock: 4, preorder: 0, status: 'IN_STOCK' },
      OPEN: { stock: 0, preorder: 10, status: 'PREORDER' },
    },
  };
  const bud = stageAvailabilityFor(variety, 'BUD');
  const open = stageAvailabilityFor(variety, 'OPEN');
  assert.deepEqual(bud, { stock: 4, preorder: 0, status: 'IN_STOCK' });
  assert.deepEqual(open, { stock: 0, preorder: 10, status: 'PREORDER' });
  assert.equal(availabilityLabel(bud), 'В наличии: 4 шт.');
  assert.equal(availabilityLabel(open), 'Доступен предзаказ');
  assert.equal(
    availabilityLabel(stageAvailabilityFor({ availability: { BUD: 0, OPEN: 0 } }, 'BUD')),
    'Нет в наличии',
  );
});

test('guest favorites storage normalizes IDs, handles broken data, and clears cleanly', () => {
  const map = new Map();
  const storage = {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, v),
    removeItem: (k) => map.delete(k),
  };

  assert.deepEqual(normalizeFavoriteIds([3, '3', 0, -2, 7.5, 5, 3]), [3, 5]);
  saveGuestFavorites(storage, [4, 2, 4, -1]);
  assert.deepEqual(loadGuestFavorites(storage), [4, 2]);
  clearGuestFavorites(storage);
  assert.deepEqual(loadGuestFavorites(storage), []);

  assert.deepEqual(
    loadGuestFavorites({
      getItem: () => '{broken-json',
    }),
    [],
  );
});

const GUEST_FAVORITES_KEY = 'dom-pionov-guest-favorites-v1';

export function normalizeFavoriteIds(values) {
  if (!Array.isArray(values)) return [];
  const seen = new Set();
  const result = [];
  for (const value of values) {
    const num = Number(value);
    if (Number.isSafeInteger(num) && num > 0 && !seen.has(num)) {
      seen.add(num);
      result.push(num);
    }
  }
  return result;
}

export function loadGuestFavorites(storage) {
  if (!storage) return [];
  try {
    const raw = storage.getItem(GUEST_FAVORITES_KEY);
    if (!raw) return [];
    return normalizeFavoriteIds(JSON.parse(raw));
  } catch {
    return [];
  }
}

export function saveGuestFavorites(storage, ids) {
  if (!storage) return;
  try {
    storage.setItem(GUEST_FAVORITES_KEY, JSON.stringify(normalizeFavoriteIds(ids)));
  } catch {
    /* Guest favorites stay in memory when storage is unavailable. */
  }
}

export function clearGuestFavorites(storage) {
  if (!storage) return;
  try {
    storage.removeItem(GUEST_FAVORITES_KEY);
  } catch {
    /* Ignore storage errors on clear. */
  }
}

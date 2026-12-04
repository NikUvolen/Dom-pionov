export function recommendationBouquet(item, packaging_id) {
  const flowers =
    Array.isArray(item?.flowers) && item.flowers.length > 0
      ? item.flowers.map((f) => ({
          variety_id: f.variety_id,
          stage: f.stage || item.stage,
          quantity: f.quantity,
        }))
      : [{variety_id: item.variety_id, stage: item.stage, quantity: item.quantity}];
  return {
    kind: 'CUSTOM',
    source: 'QUIZ',
    flowers,
    ...(packaging_id ? {packaging_id} : {}),
  };
}

function plural(number, forms) {
  const n = Math.abs(number) % 100;
  const last = n % 10;
  return n >= 11 && n <= 14
    ? forms[2]
    : last === 1
      ? forms[0]
      : last >= 2 && last <= 4
        ? forms[1]
        : forms[2];
}

export function recommendationDifferences(item) {
  const lines = [];
  const quantity = item.quantity_difference;
  if (Number.isInteger(quantity) && quantity !== 0) {
    lines.push(
      `Вариант отличается от запроса: на ${Math.abs(quantity)} ${plural(quantity, ['стебель', 'стебля', 'стеблей'])} ${quantity < 0 ? 'меньше' : 'больше'}.`,
    );
  }
  if (
    item.price_difference !== undefined &&
    item.price_difference !== null &&
    Number.isFinite(Number(item.price_difference))
  ) {
    const price = Number(item.price_difference);
    lines.push(
      `Разница с первым вариантом: ${price > 0 ? '+' : ''}${price.toFixed(2).replace('.', ',')} ₽.`,
    );
  }
  const days = item.date_difference_days;
  if (Number.isInteger(days)) {
    lines.push(
      days === 0
        ? 'Дата совпадает с запросом.'
        : `Дата на ${Math.abs(days)} ${plural(days, ['день', 'дня', 'дней'])} ${days > 0 ? 'позже' : 'раньше'} запрошенной.`,
    );
  }
  return lines;
}

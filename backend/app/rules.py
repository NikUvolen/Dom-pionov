from decimal import Decimal


def discount_percent(completed: int, verified: bool) -> Decimal:
    if not verified or completed < 3:
        return Decimal(0)
    if completed < 6:
        return Decimal(3)
    if completed < 10:
        return Decimal(5)
    return Decimal(7)


def material_quantity(kind: str, stems: int) -> Decimal:
    if stems <= 0:
        raise ValueError("Количество должно быть положительным")
    if kind not in {"RIBBON", "FILM", "PAPER"}:
        return Decimal(1)
    extra = max(0, (stems - 40 + 9) // 10)
    if kind == "RIBBON":
        return (
            Decimal("0.7")
            if stems < 10
            else Decimal(1)
            if stems < 20
            else Decimal("1.3")
            if stems < 30
            else Decimal("1.6") + Decimal("0.2") * extra
        )
    return (
        Decimal("0.6")
        if stems < 10
        else Decimal("0.9")
        if stems < 20
        else Decimal("1.2")
        if stems < 30
        else Decimal("1.5") + Decimal("0.3") * extra
    )


def next_status(
    current: str,
    target: str,
    *,
    paid: Decimal,
    required: Decimal,
    allocated: bool,
    has_photo: bool,
    total: Decimal,
) -> str:
    transitions = {
        "NEW": {"AWAITING_PREPAYMENT", "CONFIRMED", "CANCELLED"},
        "AWAITING_PREPAYMENT": {"CONFIRMED", "CANCELLED"},
        "CONFIRMED": {"ASSEMBLING", "CANCELLED"},
        "ASSEMBLING": {"READY", "CANCELLED"},
        "READY": {"IN_DELIVERY", "COMPLETED", "CANCELLED"},
        "IN_DELIVERY": {"COMPLETED"},
    }
    if target not in transitions.get(current, set()):
        raise ValueError("Недопустимый переход статуса")
    if target in {"CONFIRMED", "ASSEMBLING"} and paid < required:
        raise ValueError("Предоплата не подтверждена")
    if target == "ASSEMBLING" and not allocated:
        raise ValueError("Ресурсы не обеспечены")
    if target == "READY" and not has_photo:
        raise ValueError("Необходимо фото букета")
    if target == "COMPLETED" and paid < total:
        raise ValueError("Заказ не оплачен полностью")
    return target


def configured_discount(
    completed: int, verified: bool, rules: list[tuple[int, Decimal]]
) -> Decimal:
    if not verified:
        return Decimal(0)
    return max(
        (
            (threshold, percent)
            for threshold, percent in rules
            if threshold <= completed
        ),
        default=(0, Decimal(0)),
        key=lambda item: item[0],
    )[1]


def allocate_discount(
    lines: list[tuple[int, Decimal]], discount: Decimal
) -> dict[int, Decimal]:
    from decimal import ROUND_DOWN

    total = sum((amount for _, amount in lines), Decimal(0))
    if total == 0:
        return {line_id: Decimal(0) for line_id, _ in lines}
    raw = [(line_id, discount * amount / total) for line_id, amount in lines]
    allocated = {
        line_id: value.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        for line_id, value in raw
    }
    remaining = int((discount - sum(allocated.values())) * 100)
    for line_id, _ in sorted(
        raw, key=lambda item: (-(item[1] - allocated[item[0]]), item[0])
    )[:remaining]:
        allocated[line_id] += Decimal("0.01")
    return allocated


def refund_for_units(
    unit_price: Decimal,
    quantity: int,
    percent: Decimal,
    returned: int,
    current: int,
    line_discount: Decimal | None = None,
) -> Decimal:
    from decimal import ROUND_HALF_UP

    cent = Decimal("0.01")
    discount = (
        line_discount
        if line_discount is not None
        else (unit_price * quantity * percent / 100).quantize(
            cent, rounding=ROUND_HALF_UP
        )
    )
    net = unit_price * quantity - discount

    def cumulative(units: int) -> Decimal:
        return (net * units / quantity).quantize(cent, rounding=ROUND_HALF_UP)

    return cumulative(returned + current) - cumulative(returned)

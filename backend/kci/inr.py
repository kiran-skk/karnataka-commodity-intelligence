"""Indian Rupee formatting. Every price shown to users goes through here."""
from decimal import ROUND_HALF_UP, Decimal

RUPEE = "₹"


def group_indian(integer_digits: str) -> str:
    """'12500000' -> '1,25,00,000' (last three digits, then groups of two)."""
    if len(integer_digits) <= 3:
        return integer_digits
    head, tail = integer_digits[:-3], integer_digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def format_inr(value, decimals: int = 0, symbol: bool = True) -> str:
    """Format a number as Indian Rupees: format_inr(125000) -> '₹1,25,000'."""
    if value is None:
        return "—"
    d = Decimal(str(value))
    quant = Decimal(1) if decimals == 0 else Decimal(1).scaleb(-decimals)
    d = d.quantize(quant, rounding=ROUND_HALF_UP)
    sign = "-" if d < 0 else ""
    d = abs(d)
    text = f"{d:.{decimals}f}"
    if "." in text:
        int_part, frac = text.split(".")
        body = group_indian(int_part) + "." + frac
    else:
        body = group_indian(text)
    return f"{sign}{RUPEE if symbol else ''}{body}"


def format_inr_compact(value) -> str:
    """Lakh / crore notation for large totals: 2500000 -> '₹25.00 lakh'."""
    if value is None:
        return "—"
    v = float(value)
    sign = "-" if v < 0 else ""
    v = abs(v)
    if v >= 1_00_00_000:
        return f"{sign}{RUPEE}{v / 1_00_00_000:.2f} crore"
    if v >= 1_00_000:
        return f"{sign}{RUPEE}{v / 1_00_000:.2f} lakh"
    return sign + format_inr(v)

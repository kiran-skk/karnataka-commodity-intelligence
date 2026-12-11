import pytest

from kci.inr import format_inr, format_inr_compact, group_indian


@pytest.mark.parametrize("value,expected", [
    (0, "₹0"), (950, "₹950"), (8500, "₹8,500"), (12450, "₹12,450"), (45000, "₹45,000"),
    (125000, "₹1,25,000"), (12500000, "₹1,25,00,000"), (46900.0, "₹46,900"), (-2500, "-₹2,500"),
])
def test_format_inr(value, expected):
    assert format_inr(value) == expected


def test_decimals_and_rounding():
    assert format_inr(1234567.456, decimals=2) == "₹12,34,567.46"
    assert format_inr(0.5) == "₹1"  # half-up, not banker's rounding


def test_none_is_dash():
    assert format_inr(None) == "—"


def test_grouping():
    assert group_indian("1000") == "1,000"
    assert group_indian("100000") == "1,00,000"


def test_compact_lakh_crore():
    assert format_inr_compact(2500000) == "₹25.00 lakh"
    assert format_inr_compact(32000000) == "₹3.20 crore"
    assert format_inr_compact(45000) == "₹45,000"


def test_never_other_currency_symbols():
    for v in (1, 99999, 123456789):
        out = format_inr(v)
        assert out.startswith("₹") and not any(sym in out for sym in "$€£")

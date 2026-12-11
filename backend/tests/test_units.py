from datetime import date

import pytest

from kci.units import CurrencyConversion, CurrencyError, UnitError, convert_price, ensure_inr, unit_factor


def test_unit_conversion():
    assert convert_price(22000, "50kg", "kg") == 440.0
    assert convert_price(440, "kg", "quintal") == 44000.0
    assert convert_price(46900, "quintal", "kg") == 469.0
    assert unit_factor("quintal", "quintal") == 1


def test_unknown_unit_rejected():
    with pytest.raises(UnitError):
        convert_price(10, "bag", "kg")


def test_inr_is_local():
    assert ensure_inr("INR") is False


def test_foreign_currency_without_conversion_rejected():
    with pytest.raises(CurrencyError):
        ensure_inr("USD")


def test_foreign_currency_with_conversion_is_reference():
    conv = CurrencyConversion(rate=92.71, rate_date=date(2026, 12, 10), method="Coffee Board published rate")
    assert ensure_inr("USD", conv) is True


def test_conversion_needs_method_and_positive_rate():
    with pytest.raises(CurrencyError):
        ensure_inr("USD", CurrencyConversion(rate=0, rate_date=date(2026, 1, 1), method="x"))
    with pytest.raises(CurrencyError):
        ensure_inr("USD", CurrencyConversion(rate=90, rate_date=date(2026, 1, 1), method=" "))


def test_inr_with_conversion_is_an_error():
    with pytest.raises(CurrencyError):
        ensure_inr("INR", CurrencyConversion(rate=1, rate_date=date(2026, 1, 1), method="noop"))

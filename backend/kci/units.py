"""Unit normalisation and currency safeguards.

Rules:
* Only INR observations are stored as local market prices.
* Weight-unit conversion (e.g. ₹/50 kg -> ₹/kg) is exact arithmetic and is recorded.
* A non-INR price can only be stored as a converted *reference* price, with the original
  value, rate, rate date and method, and it is never displayed as a local market price.
"""
from dataclasses import dataclass
from datetime import date

# kilograms per unit
UNIT_KG = {
    "kg": 1.0,
    "quintal": 100.0,
    "50kg": 50.0,
    "tonne": 1000.0,
}

UNIT_ALIASES = {
    "rs/quintal": "quintal",
    "₹/quintal": "quintal",
    "q": "quintal",
    "qtl": "quintal",
    "quintal": "quintal",
    "rs/kg": "kg",
    "₹/kg": "kg",
    "kg": "kg",
    "50 kg": "50kg",
    "₹/50 kg": "50kg",
    "50kg": "50kg",
    "tonne": "tonne",
    "mt": "tonne",
}


class CurrencyError(ValueError):
    pass


class UnitError(ValueError):
    pass


def canonical_unit(unit: str) -> str:
    key = unit.strip().lower()
    if key in UNIT_ALIASES:
        return UNIT_ALIASES[key]
    raise UnitError(f"Unknown unit: {unit!r}")


def unit_factor(from_unit: str, to_unit: str) -> float:
    """Multiply a price per `from_unit` by this to get a price per `to_unit`."""
    f, t = canonical_unit(from_unit), canonical_unit(to_unit)
    return UNIT_KG[t] / UNIT_KG[f]


def convert_price(price: float | None, from_unit: str, to_unit: str) -> float | None:
    if price is None:
        return None
    return round(price * unit_factor(from_unit, to_unit), 2)


@dataclass(frozen=True)
class CurrencyConversion:
    rate: float  # INR per 1 unit of original currency
    rate_date: date
    method: str


def ensure_inr(currency: str, conversion: CurrencyConversion | None = None) -> bool:
    """Return True if the price must be flagged as a converted reference price.

    Raises CurrencyError for a non-INR price without a documented conversion.
    """
    if currency.upper() == "INR":
        if conversion is not None:
            raise CurrencyError("INR prices must not carry a currency conversion")
        return False
    if conversion is None:
        raise CurrencyError(
            f"{currency} price rejected: non-INR prices need an explicit, documented conversion"
        )
    if conversion.rate <= 0 or not conversion.method.strip():
        raise CurrencyError("Conversion needs a positive rate and a written methodology")
    return True

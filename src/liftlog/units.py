"""Weight units. Sets are stored in kilograms; users enter and see their own unit."""

from decimal import ROUND_HALF_UP, Decimal

from liftlog.stats import format_kg

UNITS = ("lb", "kg")
KG_PER_LB = Decimal("0.45359237")  # exact, by definition


def to_kg(value: Decimal, unit: str) -> Decimal:
    """Convert an entered weight to kilograms, to the database's 0.01 kg precision."""
    kg = value if unit == "kg" else value * KG_PER_LB
    return kg.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def from_kg(kg: Decimal, unit: str) -> Decimal:
    """Convert stored kilograms for display, to 0.1 of the unit."""
    value = kg if unit == "kg" else kg / KG_PER_LB
    return value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def display(kg: Decimal, unit: str) -> str:
    """For example '225 lb' or '102.5 kg'."""
    return f"{format_kg(from_kg(kg, unit))} {unit}"

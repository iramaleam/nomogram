"""Conversions vers les unités SI internes."""

TIME_UNITS = ("secondes", "minutes", "heures")


def acceleration_to_ms2(value: float, unit: str = "m/s²") -> float:
    if unit != "m/s²":
        raise ValueError("L'unité d'accélération doit être le m/s².")
    _non_negative(value, "L'accélération")
    return float(value)


def duration_to_hours(value: float, unit: str) -> float:
    _positive(value, "La durée")
    factors = {"secondes": 1 / 3600, "minutes": 1 / 60, "heures": 1}
    if unit not in factors:
        raise ValueError(f"Unité de temps inconnue : {unit}")
    return float(value) * factors[unit]


def _non_negative(value: float, label: str) -> None:
    if value is None or value < 0:
        raise ValueError(f"{label} doit être positive ou nulle.")


def _positive(value: float, label: str) -> None:
    if value is None or value <= 0:
        raise ValueError(f"{label} doit être strictement supérieure à zéro.")

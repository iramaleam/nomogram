"""Calculs main-bras (HAV) selon la logique A(8) de l'ISO 5349-1."""

from math import sqrt

from core.models import ExposureLine, LineResult, StudyResult, STUDY_HAV
from core.thresholds import HAV_ACTION, HAV_LIMIT, REFERENCE_DURATION_HOURS


def resultant_acceleration(ax: float, ay: float, az: float) -> float:
    _check_non_negative(ax, ay, az)
    return sqrt(ax**2 + ay**2 + az**2)


def a8(acceleration: float, duration_hours: float) -> float:
    _validate(acceleration, duration_hours)
    return acceleration * sqrt(duration_hours / REFERENCE_DURATION_HOURS)


def time_to_target(acceleration: float, target_a8: float) -> float:
    if acceleration <= 0 or target_a8 <= 0:
        raise ValueError("L'accélération et la cible doivent être supérieures à zéro.")
    return REFERENCE_DURATION_HOURS * (target_a8 / acceleration) ** 2


def acceleration_for_target(duration_hours: float, target_a8: float) -> float:
    if duration_hours <= 0 or target_a8 <= 0:
        raise ValueError("La durée et la cible doivent être supérieures à zéro.")
    return target_a8 * sqrt(REFERENCE_DURATION_HOURS / duration_hours)


def compute_exposures(lines: list[ExposureLine]) -> StudyResult:
    if not lines:
        raise ValueError("Ajoutez au moins une exposition.")
    partials = [a8(line.acceleration_ms2, line.duration_hours) for line in lines]
    global_a8 = sqrt(sum(value**2 for value in partials))
    results = [
        LineResult(
            description=line.description,
            a8=value,
            contribution_percent=(100 * value**2 / global_a8**2) if global_a8 else 0,
            duration_hours=line.duration_hours,
            acceleration_ms2=line.acceleration_ms2,
        )
        for line, value in zip(lines, partials)
    ]
    return StudyResult(STUDY_HAV, global_a8, HAV_ACTION, HAV_LIMIT, results)


def _validate(acceleration: float, duration_hours: float) -> None:
    _check_non_negative(acceleration)
    if duration_hours < 0:
        raise ValueError("La durée doit être positive ou nulle.")


def _check_non_negative(*values: float) -> None:
    if any(value is None or value < 0 for value in values):
        raise ValueError("Les accélérations doivent être positives ou nulles.")

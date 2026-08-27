"""Calculs corps entier (WBV) selon la logique A(8) de l'ISO 2631-1."""

from math import sqrt

from core.models import AxisResult, ExposureLine, LineResult, StudyResult, STUDY_WBV
from core.thresholds import (
    REFERENCE_DURATION_HOURS,
    WBV_ACTION,
    WBV_AXIS_FACTORS,
    WBV_LIMIT,
)


def axis_a8(acceleration: float, duration_hours: float, axis: str) -> float:
    axis = axis.upper()
    if axis not in WBV_AXIS_FACTORS:
        raise ValueError("L'axe WBV doit être X, Y ou Z.")
    if acceleration < 0 or duration_hours < 0:
        raise ValueError("L'accélération et la durée doivent être positives ou nulles.")
    return WBV_AXIS_FACTORS[axis] * acceleration * sqrt(
        duration_hours / REFERENCE_DURATION_HOURS
    )


def from_axes(ax: float, ay: float, az: float, duration_hours: float) -> AxisResult:
    values = {
        "X": axis_a8(ax, duration_hours, "X"),
        "Y": axis_a8(ay, duration_hours, "Y"),
        "Z": axis_a8(az, duration_hours, "Z"),
    }
    dominant = max(values, key=values.get)
    return AxisResult(values["X"], values["Y"], values["Z"], dominant, values[dominant])


def time_to_target(acceleration: float, target_a8: float, axis: str) -> float:
    factor = WBV_AXIS_FACTORS.get(axis.upper())
    if factor is None:
        raise ValueError("L'axe WBV doit être X, Y ou Z.")
    if acceleration <= 0 or target_a8 <= 0:
        raise ValueError("L'accélération et la cible doivent être supérieures à zéro.")
    return REFERENCE_DURATION_HOURS * (target_a8 / (factor * acceleration)) ** 2


def acceleration_for_target(duration_hours: float, target_a8: float, axis: str) -> float:
    factor = WBV_AXIS_FACTORS.get(axis.upper())
    if factor is None:
        raise ValueError("L'axe WBV doit être X, Y ou Z.")
    if duration_hours <= 0 or target_a8 <= 0:
        raise ValueError("La durée et la cible doivent être supérieures à zéro.")
    return (target_a8 / factor) * sqrt(REFERENCE_DURATION_HOURS / duration_hours)


def compute_exposures(lines: list[ExposureLine]) -> StudyResult:
    if not lines:
        raise ValueError("Ajoutez au moins une exposition.")
    sums = {"X": 0.0, "Y": 0.0, "Z": 0.0}
    partials = []
    for line in lines:
        axis = (line.axis or "Z").upper()
        value = axis_a8(line.acceleration_ms2, line.duration_hours, axis)
        sums[axis] += value**2
        partials.append(value)
    combined = {axis: sqrt(value) for axis, value in sums.items()}
    dominant = max(combined, key=combined.get)
    global_a8 = combined[dominant]
    axis_result = AxisResult(combined["X"], combined["Y"], combined["Z"], dominant, global_a8)
    results = [
        LineResult(
            line.description,
            value,
            (100 * value**2 / global_a8**2) if global_a8 and (line.axis or "Z").upper() == dominant else 0,
            line.duration_hours,
            line.acceleration_ms2,
        )
        for line, value in zip(lines, partials)
    ]
    return StudyResult(STUDY_WBV, global_a8, WBV_ACTION, WBV_LIMIT, results, dominant, axis_result)

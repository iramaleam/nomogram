"""Moteur mathématique pur de l'IRVD proposé dans ISO/WD 5349-5.

Le document de référence est un projet de travail daté du 17 février 2026.
Ce module n'établit aucune borne de validité métier : les fonctions analytiques
sont évaluées uniquement pour des accélérations finies et positives ou nulles.
"""

from __future__ import annotations

from math import exp, isfinite, sqrt
from numbers import Real


IRVD_LEVEL_GREEN = "green"
IRVD_LEVEL_ORANGE = "orange"
IRVD_LEVEL_RED = "red"


def _finite_non_negative(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} doit être une valeur numérique.")
    numeric = float(value)
    if not isfinite(numeric):
        raise ValueError(f"{name} doit être une valeur finie.")
    if numeric < 0:
        raise ValueError(f"{name} doit être positive ou nulle.")
    return numeric


def irvd_resultant_acceleration(ax: object, ay: object, az: object) -> float:
    """Renvoie l'accélération RMS tri-axiale résultante non pondérée."""

    x = _finite_non_negative(ax, "ax")
    y = _finite_non_negative(ay, "ay")
    z = _finite_non_negative(az, "az")
    return sqrt(x * x + y * y + z * z)


def irvd_action_duration_hours(acceleration: object) -> float:
    """Durée admissible proposée associée au niveau d'action IRVD."""

    a = _finite_non_negative(acceleration, "acceleration")
    return 5.688 * exp(-0.7641 * a) + 2.669 * exp(-0.01329 * a)


def irvd_limit_duration_hours(acceleration: object) -> float:
    """Durée admissible proposée associée à la valeur limite IRVD."""

    a = _finite_non_negative(acceleration, "acceleration")
    return 4.675 * exp(-0.2205 * a) + 3.187 * exp(-0.007438 * a)


def classify_irvd(irvda: object, irvdl: object) -> str:
    """Classe un résultat exact avec priorité protectrice à la limite."""

    action_index = _finite_non_negative(irvda, "irvda")
    limit_index = _finite_non_negative(irvdl, "irvdl")
    if limit_index >= 1.0:
        return IRVD_LEVEL_RED
    if action_index >= 1.0:
        return IRVD_LEVEL_ORANGE
    return IRVD_LEVEL_GREEN


def calculate_irvd(
    ax: object,
    ay: object,
    az: object,
    duration_minutes: object,
) -> dict[str, float | str]:
    """Calcule les deux indices IRVD pour une tâche homogène."""

    x = _finite_non_negative(ax, "ax")
    y = _finite_non_negative(ay, "ay")
    z = _finite_non_negative(az, "az")
    result = calculate_irvd_from_resultant(
        irvd_resultant_acceleration(x, y, z),
        duration_minutes,
    )
    return {"ax": x, "ay": y, "az": z, **result}


def calculate_irvd_from_resultant(
    acceleration: object,
    duration_minutes: object,
) -> dict[str, float | str]:
    """Calcule les indices IRVD à partir de l'accélération RMS résultante."""

    resultant = _finite_non_negative(acceleration, "acceleration")
    minutes = _finite_non_negative(duration_minutes, "duration_minutes")
    ta_hours = irvd_action_duration_hours(resultant)
    tl_hours = irvd_limit_duration_hours(resultant)
    duration_hours = minutes / 60.0
    irvda = duration_hours / ta_hours
    irvdl = duration_hours / tl_hours
    return {
        "acceleration_resultant": resultant,
        "duration_minutes": minutes,
        "ta_hours": ta_hours,
        "tl_hours": tl_hours,
        "irvda": irvda,
        "irvdl": irvdl,
        "limit_threshold_on_irvda_axis": tl_hours / ta_hours,
        "level": classify_irvd(irvda, irvdl),
    }


def invert_irvd_duration_hours(
    duration_hours: object,
    *,
    threshold: str,
    acceleration_min: object,
    acceleration_max: object,
    tolerance: float = 1e-12,
    max_iterations: int = 200,
) -> float:
    """Inverse TA ou TL sur un intervalle explicite par bissection.

    Le domaine n'est volontairement pas implicite : l'appelant doit fournir les
    bornes validées pour le contexte métier.
    """

    target = _finite_non_negative(duration_hours, "duration_hours")
    lower = _finite_non_negative(acceleration_min, "acceleration_min")
    upper = _finite_non_negative(acceleration_max, "acceleration_max")
    if lower >= upper:
        raise ValueError("acceleration_min doit être strictement inférieure à acceleration_max.")
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations <= 0:
        raise ValueError("max_iterations doit être un entier strictement positif.")
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance doit être strictement positive et finie.")
    duration_function = {
        "action": irvd_action_duration_hours,
        "limit": irvd_limit_duration_hours,
    }.get(threshold)
    if duration_function is None:
        raise ValueError("threshold doit valoir 'action' ou 'limit'.")

    duration_at_lower = duration_function(lower)
    duration_at_upper = duration_function(upper)
    if not duration_at_upper <= target <= duration_at_lower:
        raise ValueError("Aucune solution dans l'intervalle d'accélération fourni.")
    if target == duration_at_lower:
        return lower
    if target == duration_at_upper:
        return upper

    for _ in range(max_iterations):
        middle = (lower + upper) / 2.0
        value = duration_function(middle)
        if abs(value - target) <= tolerance or (upper - lower) <= tolerance:
            return middle
        if value > target:
            lower = middle
        else:
            upper = middle
    return (lower + upper) / 2.0


def irvd_action_limit_crossing_acceleration(
    acceleration_min: object = 0.0,
    acceleration_max: object = 1.0,
    *,
    tolerance: float = 1e-14,
    max_iterations: int = 200,
) -> float:
    """Renvoie l'accélération où TA(a) et TL(a) se croisent."""

    lower = _finite_non_negative(acceleration_min, "acceleration_min")
    upper = _finite_non_negative(acceleration_max, "acceleration_max")
    if lower >= upper:
        raise ValueError("acceleration_min doit être strictement inférieure à acceleration_max.")
    if not isfinite(tolerance) or tolerance <= 0:
        raise ValueError("tolerance doit être strictement positive et finie.")

    def difference(acceleration: float) -> float:
        return irvd_action_duration_hours(acceleration) - irvd_limit_duration_hours(acceleration)

    lower_value = difference(lower)
    upper_value = difference(upper)
    if lower_value == 0:
        return lower
    if upper_value == 0:
        return upper
    if lower_value * upper_value > 0:
        raise ValueError("Le croisement TA = TL n'est pas encadré par l'intervalle fourni.")
    for _ in range(max_iterations):
        middle = (lower + upper) / 2.0
        middle_value = difference(middle)
        if abs(middle_value) <= tolerance or (upper - lower) <= tolerance:
            return middle
        if lower_value * middle_value <= 0:
            upper = middle
        else:
            lower = middle
            lower_value = middle_value
    return (lower + upper) / 2.0

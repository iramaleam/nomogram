"""Nomogrammes interactifs HAV/WBV pour l'exposition quotidienne A(8)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from math import floor, hypot, isfinite, sqrt
from numbers import Real
import re

import streamlit as st

from core.hav import resultant_acceleration
from core.irvd import (
    calculate_irvd,
    calculate_irvd_from_resultant,
    irvd_action_duration_hours,
    irvd_limit_duration_hours,
    irvd_resultant_acceleration,
)
from core.thresholds import (
    HAV_ACTION,
    HAV_LIMIT,
    REFERENCE_DURATION_HOURS,
    WBV_ACTION,
    WBV_AXIS_FACTORS,
    WBV_LIMIT,
)


AEQ_MIN = 0.1
AEQ_MAX = 3.0
AEQ_STEP = 0.1
AEQ_INDEX_MIN = 1
AEQ_INDEX_MAX = 30

AHV_MIN = 0.1
AHV_MAX = 20.0
AHV_STEP = 0.1
AHV_INDEX_MIN = 1
AHV_INDEX_MAX = 200

DURATION_MINUTES_MIN = 5
DURATION_MINUTES_MAX = 720
DURATION_STEP_MINUTES = 5
DURATION_INDEX_MIN = 1
DURATION_INDEX_MAX = 144

REFERENCE_DURATION_MINUTES = int(REFERENCE_DURATION_HOURS * 60)
A8_MIN = AEQ_MIN * sqrt(DURATION_MINUTES_MIN / REFERENCE_DURATION_MINUTES)
A8_MAX = AEQ_MAX * sqrt(DURATION_MINUTES_MAX / REFERENCE_DURATION_MINUTES)

STUDY_HAV = "HAV"
STUDY_WBV = "WBV"
VALID_STUDY_TYPES = (STUDY_HAV, STUDY_WBV)

ASSESSMENT_A8 = "a8"
ASSESSMENT_IRVD = "irvd"
VALID_ASSESSMENT_MODES = (ASSESSMENT_A8, ASSESSMENT_IRVD)

# Domaine expérimental explicitement retenu pour ce prototype. Le projet de
# travail ISO/WD 5349-5 ne fixe pas de domaine d'accélération exploitable.
IRVD_ACCELERATION_MIN = 0.2
IRVD_COMPONENT_ACCELERATION_MAX = 80.0
IRVD_RESULTANT_ACCELERATION_MAX = 80.0
# Alias temporaire conservé pour les imports existants : cette borne concerne
# désormais la résultante affichable, jamais une limite sanitaire.
IRVD_ACCELERATION_MAX = IRVD_RESULTANT_ACCELERATION_MAX
IRVD_ACCELERATION_STEP = 0.1
IRVD_REFERENCE_DURATION_HOURS = 1.0
IRVD_PARABOLIC_R = 1.0 / 5.0
IRVD_ACCELERATION_TICKS = (
    0.2,
    0.5,
    1.0,
    2.0,
    5.0,
    10.0,
    20.0,
    40.0,
    60.0,
    80.0,
)
IRVD_COMPONENT_TICKS = tuple(
    value for value in IRVD_ACCELERATION_TICKS
    if value <= IRVD_COMPONENT_ACCELERATION_MAX
)
IRVDA_TICK_VALUES = (0.02, 0.05, 0.1, 0.2, 0.5, 0.8, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0)

IRVD_INPUT_MODE_DIRECT = "direct"
IRVD_INPUT_MODE_AXES = "axes"
VALID_IRVD_INPUT_MODES = (IRVD_INPUT_MODE_DIRECT, IRVD_INPUT_MODE_AXES)

INPUT_MODE_EQUIVALENT = "equivalent"
INPUT_MODE_AXES = "axes"
VALID_INPUT_MODES = (INPUT_MODE_EQUIVALENT, INPUT_MODE_AXES)
AXIS_KEYS = ("awx", "awy", "awz")
AXIS_NAMES = ("X", "Y", "Z")
AXIS_COLORS = {"X": "#174EA6", "Y": "#008C95", "Z": "#9C27B0"}

PARABOLIC_LEFT_LABEL_X = 110.0
PARABOLIC_RIGHT_LABEL_X = 1010.0
PARABOLIC_CENTER_X = 560.0
SVG_Y_TOP = 245.0
SVG_Y_BOTTOM = 930.0
SVG_USEFUL_HEIGHT = SVG_Y_BOTTOM - SVG_Y_TOP

PARABOLIC_Q = 1.0 / 3.0
PARABOLIC_RAW_LEFT_MAX = AEQ_MAX**PARABOLIC_Q
PARABOLIC_RAW_RIGHT_MAX = (
    DURATION_MINUTES_MAX / REFERENCE_DURATION_MINUTES
) ** (PARABOLIC_Q / 2.0)
PARABOLIC_K = sqrt(PARABOLIC_RAW_RIGHT_MAX / PARABOLIC_RAW_LEFT_MAX)
PARABOLIC_MAX_ABSCISSA = PARABOLIC_K * PARABOLIC_RAW_LEFT_MAX
PARABOLIC_MAX_ORDINATE = PARABOLIC_MAX_ABSCISSA**2
PARABOLIC_SCALE = min(
    (PARABOLIC_RIGHT_LABEL_X - PARABOLIC_CENTER_X) / PARABOLIC_MAX_ABSCISSA,
    SVG_USEFUL_HEIGHT / PARABOLIC_MAX_ORDINATE,
)


def study_parameters(study_type: str = STUDY_WBV) -> dict[str, float | int | str]:
    """Renvoie les paramètres métier et graphiques du domaine HAV ou WBV."""

    if study_type not in VALID_STUDY_TYPES:
        raise ValueError(
            f"Domaine inconnu {study_type!r}. Domaines autorisés : "
            + ", ".join(VALID_STUDY_TYPES)
            + "."
        )
    if study_type == STUDY_HAV:
        acceleration_min, acceleration_max = AHV_MIN, AHV_MAX
        action, limit, symbol = HAV_ACTION, HAV_LIMIT, "aₕᵥ"
        description = "vibrations transmises aux mains et aux bras"
    else:
        acceleration_min, acceleration_max = AEQ_MIN, AEQ_MAX
        action, limit, symbol = WBV_ACTION, WBV_LIMIT, "aₑq"
        description = "vibrations transmises à l’ensemble du corps"
    a8_min = acceleration_min * sqrt(DURATION_MINUTES_MIN / REFERENCE_DURATION_MINUTES)
    a8_max = acceleration_max * sqrt(DURATION_MINUTES_MAX / REFERENCE_DURATION_MINUTES)
    return {
        "study_type": study_type,
        "acceleration_min": acceleration_min,
        "acceleration_max": acceleration_max,
        "acceleration_step": 0.1,
        "acceleration_index_min": int(round(acceleration_min * 10)),
        "acceleration_index_max": int(round(acceleration_max * 10)),
        "action": action,
        "limit": limit,
        "symbol": symbol,
        "description": description,
        "a8_min": a8_min,
        "a8_max": a8_max,
    }

LEVEL_GREEN = "green"
LEVEL_ORANGE = "orange"
LEVEL_RED = "red"

LEVEL_TEXTS = {
    LEVEL_GREEN: (
        "L'exposition est inférieure aux seuils réglementaires.\n\n"
        "Aucune action corrective immédiate n’est nécessaire."
    ),
    LEVEL_ORANGE: (
        "L'exposition aux vibrations est supérieure à la valeur limite d'action.\n\n"
        "Des mesures techniques ou organisationnelles doivent être mises en œuvre "
        "afin de réduire l'exposition au minimum."
    ),
    LEVEL_RED: (
        "L'exposition aux vibrations est supérieure à la Valeur Limite d'Exposition (VLE).\n\n"
        "Des mesures immédiates doivent être mises en œuvre afin de ramener la dose "
        "vibratoire journalière sous la valeur limite d'exposition."
    ),
}

DURATION_LABEL_MINUTES = (
    5,
    10,
    15,
    20,
    30,
    45,
    60,
    90,
    120,
    180,
    240,
    360,
    480,
    720,
)

A8_TICK_VALUES = (
    0.10,
    0.20,
    0.30,
    0.40,
    0.50,
    0.60,
    0.80,
    1.00,
    1.15,
    1.50,
    2.00,
    3.00,
    4.00,
    5.00,
    6.00,
    8.00,
    10.00,
    12.00,
)


def _finite_real(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} doit être une valeur numérique.")
    numeric = float(value)
    if not isfinite(numeric):
        raise ValueError(f"{name} doit être une valeur finie.")
    return numeric


def _bounded_real(value: object, name: str, minimum: float, maximum: float) -> float:
    numeric = _finite_real(value, name)
    if not minimum <= numeric <= maximum:
        raise ValueError(f"{name} doit être compris entre {minimum} et {maximum}.")
    return numeric


def _positive_real(value: object, name: str, minimum: float = 0.0) -> float:
    numeric = _finite_real(value, name)
    if numeric <= minimum:
        raise ValueError(f"{name} doit être strictement supérieure à {minimum}.")
    return numeric


def _validate_thresholds(
    action_value: object,
    limit_value: object,
    *,
    require_representable: bool,
) -> tuple[float, float]:
    action = _finite_real(action_value, "La valeur limite d’action")
    limit = _finite_real(limit_value, "La valeur limite d’exposition")
    if action <= 0:
        raise ValueError("La valeur limite d’action doit être supérieure à zéro.")
    if limit <= action:
        raise ValueError(
            "La valeur limite d’exposition doit être supérieure à la valeur limite d’action."
        )
    if require_representable and not (A8_MIN <= action < limit <= A8_MAX):
        raise ValueError("Les seuils doivent appartenir à la plage représentable de A(8).")
    return action, limit


def calculate_a8(
    aeq: float,
    duration_minutes: int,
    study_type: str = STUDY_WBV,
) -> float:
    """Calcule A(8) sans tronquer les valeurs dépassant les échelles nominales."""

    parameters = study_parameters(study_type)
    acceleration = _finite_real(aeq, str(parameters["symbol"]))
    if acceleration < 0:
        raise ValueError(f"{parameters['symbol']} doit être positive ou nulle.")
    duration = _finite_real(duration_minutes, "La durée")
    if duration < DURATION_MINUTES_MIN or not duration.is_integer():
        raise ValueError("La durée doit être exprimée en minutes entières et valoir au moins 5 minutes.")
    result = acceleration * sqrt(duration / REFERENCE_DURATION_MINUTES)
    if not isfinite(result):
        raise ValueError("A(8) ne peut pas être représentée numériquement.")
    return result


def classify_a8(
    a8_value: float,
    action_value: float = WBV_ACTION,
    limit_value: float = WBV_LIMIT,
) -> str:
    """Classe une valeur A(8) selon les seuils WBV fournis."""

    value = _finite_real(a8_value, "A(8)")
    if value < 0:
        raise ValueError("A(8) doit être positive ou nulle.")
    action, limit = _validate_thresholds(
        action_value,
        limit_value,
        require_representable=False,
    )
    if value < action:
        return LEVEL_GREEN
    if value < limit:
        return LEVEL_ORANGE
    return LEVEL_RED


def aeq_index(value: float, study_type: str = STUDY_WBV) -> int:
    """Renvoie l'indice au dixième, sans plafond nominal d'affichage."""

    parameters = study_parameters(study_type)
    numeric = _positive_real(value, str(parameters["symbol"]))
    return max(int(parameters["acceleration_index_min"]), floor(numeric * 10 + 0.5))


def aeq_from_index(index: int, study_type: str = STUDY_WBV) -> float:
    """Convertit un indice aₑq en m.s⁻² après bornage."""

    numeric = _finite_real(index, "L’indice aₑq")
    integer = floor(numeric + 0.5)
    parameters = study_parameters(study_type)
    integer = max(int(parameters["acceleration_index_min"]), integer)
    return integer / 10


def quantize_aeq(value: float, study_type: str = STUDY_WBV) -> float:
    """Quantifie aₑq par pas de 0,1 m.s⁻² à partir d'un indice entier."""

    return aeq_from_index(aeq_index(value, study_type), study_type)


def duration_index(value: float) -> int:
    """Renvoie l'indice de cinq minutes, sans plafond nominal d'affichage."""

    numeric = _positive_real(value, "La durée")
    return max(DURATION_INDEX_MIN, floor(numeric / DURATION_STEP_MINUTES + 0.5))


def duration_from_index(index: int) -> int:
    """Convertit un indice de durée en minutes après bornage."""

    numeric = _finite_real(index, "L’indice de durée")
    integer = floor(numeric + 0.5)
    integer = max(DURATION_INDEX_MIN, integer)
    return integer * DURATION_STEP_MINUTES


def quantize_duration_minutes(value: float) -> int:
    """Quantifie une durée par pas de cinq minutes à partir d'un indice entier."""

    return duration_from_index(duration_index(value))


def format_decimal(value: float, decimals: int = 2) -> str:
    """Formate un nombre fini avec un point décimal, comme l’application hôte."""

    numeric = _finite_real(value, "La valeur")
    if isinstance(decimals, bool) or not isinstance(decimals, int) or decimals < 0:
        raise ValueError("Le nombre de décimales doit être un entier positif ou nul.")
    return f"{numeric:.{decimals}f}"


def format_acceleration(value: float) -> str:
    """Formate une accélération selon la convention de l'application."""

    return f"{format_decimal(value, 2)} m.s⁻²"


def format_duration_hhmm(duration_minutes: int) -> str:
    """Formate une durée en hh:mm avec deux chiffres pour les heures."""

    numeric = _finite_real(duration_minutes, "La durée")
    if numeric < 0 or not numeric.is_integer():
        raise ValueError("La durée doit être un nombre entier de minutes positif ou nul.")
    minutes = int(numeric)
    hours, remaining_minutes = divmod(minutes, 60)
    return f"{hours:02d}:{remaining_minutes:02d}"


SIMPLE_DURATION_FORMAT_ERROR_MESSAGE = (
    "La durée saisie n’est pas reconnue. Utilisez par exemple 04:00, 4h30, 1.5 ou 30 min."
)
SIMPLE_DURATION_INPUT_HELP = (
    "Affichage au format hh:mm. Vous pouvez saisir 4 pour 04:00, 4:30 ou 4h30 pour 04:30, "
    "1.5 pour 01:30, ou 30 min pour 00:30. Un nombre entier seul est interprété comme un "
    "nombre d’heures. Durée maximale recommandée pour l’évaluation : 12:00."
)
DURATION_OVER_12_WARNING = (
    "La durée saisie dépasse 12:00, durée maximale recommandée pour l’évaluation."
)


# Adaptateur temporaire du moteur de saisie simple actif de app.py. Il reste
# volontairement pur pour pouvoir être remplacé par un futur moteur partagé.
def format_simple_duration(total_minutes: int) -> str:
    total_minutes = max(0, int(total_minutes))
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


def parse_simple_duration(value: object) -> tuple[float, str]:
    text = str(value or "").strip()
    if not text:
        return 0.0, "00:00"
    normalized_text = text.replace(",", ".")
    minute_match = re.fullmatch(
        r"(\d+(?:\.\d+)?)\s*(?:min|mn|minute|minutes)",
        normalized_text,
        flags=re.IGNORECASE,
    )
    if minute_match:
        total_minutes = int(round(float(minute_match.group(1))))
        return total_minutes / 60, format_simple_duration(total_minutes)
    separated_match = re.fullmatch(
        r"(\d+)\s*(?::|h)\s*(\d*)", normalized_text, flags=re.IGNORECASE
    )
    if separated_match:
        hours = int(separated_match.group(1))
        minutes = int(separated_match.group(2) or 0)
        total_minutes = hours * 60 + minutes
        return total_minutes / 60, format_simple_duration(total_minutes)
    if re.fullmatch(r"\d+(?:\.\d+)?", normalized_text):
        hours = float(normalized_text)
        total_minutes = int(round(hours * 60))
        return total_minutes / 60, format_simple_duration(total_minutes)
    raise ValueError(SIMPLE_DURATION_FORMAT_ERROR_MESSAGE)


def parse_acceleration_input(value: object) -> float:
    """Analyse une accélération positive et la conserve au centième affichable."""

    text = str(value or "").strip().replace(",", ".")
    if not text:
        raise ValueError("Saisissez une accélération strictement positive.")
    try:
        decimal_value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Saisissez une valeur numérique valide.") from exc
    if not decimal_value.is_finite() or decimal_value <= 0:
        raise ValueError("Saisissez une accélération finie strictement positive.")
    quantized = decimal_value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if quantized <= 0:
        raise ValueError("La valeur arrondie doit être au moins égale à 0.1.")
    result = float(quantized)
    if not isfinite(result):
        raise ValueError("L’accélération ne peut pas être représentée.")
    return result


def parse_axis_acceleration_input(value: object) -> float:
    """Analyse une composante d’axe finie, positive ou nulle, au centième."""

    text = str(value or "").strip().replace(",", ".")
    if not text:
        raise ValueError("Saisissez une accélération positive ou nulle.")
    try:
        decimal_value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Saisissez une valeur numérique valide.") from exc
    if not decimal_value.is_finite() or decimal_value < 0:
        raise ValueError("Saisissez une accélération finie positive ou nulle.")
    quantized = decimal_value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    result = float(quantized)
    if not isfinite(result):
        raise ValueError("L’accélération ne peut pas être représentée.")
    return result


def hav_equivalent_from_axes(awx: float, awy: float, awz: float) -> float:
    """Résultante HAV exacte issue des trois composantes pondérées."""

    values = tuple(_finite_real(value, name) for value, name in zip(
        (awx, awy, awz), ("awx", "awy", "awz"), strict=True
    ))
    if any(value < 0 for value in values):
        raise ValueError("Les accélérations par axe doivent être positives ou nulles.")
    return resultant_acceleration(*values)


def _largest_remainder_tenths(values: Sequence[float]) -> tuple[float, ...]:
    """Arrondit des pourcentages au dixième avec une somme exacte de 100,0 %."""

    scaled = [max(0.0, float(value)) * 1000.0 for value in values]
    floors = [floor(value + 1e-12) for value in scaled]
    missing = 1000 - sum(floors)
    order = sorted(
        range(len(scaled)),
        key=lambda index: (-(scaled[index] - floors[index]), index),
    )
    for index in order[: max(0, missing)]:
        floors[index] += 1
    return tuple(value / 10.0 for value in floors)


def hav_axis_contributions(
    awx: float,
    awy: float,
    awz: float,
) -> dict[str, object]:
    """Contributions quadratiques HAV exactes et pourcentages affichables."""

    equivalent = hav_equivalent_from_axes(awx, awy, awz)
    if equivalent == 0:
        fractions = (0.0, 0.0, 0.0)
        displayed = (0.0, 0.0, 0.0)
    else:
        denominator = equivalent * equivalent
        fractions = tuple(value * value / denominator for value in (awx, awy, awz))
        displayed = _largest_remainder_tenths(fractions)
    return {
        "equivalent": equivalent,
        "fractions": dict(zip(AXIS_NAMES, fractions, strict=True)),
        "percent": dict(zip(AXIS_NAMES, displayed, strict=True)),
    }


def hav_contribution_lengths(
    total_length: float,
    awx: float,
    awy: float,
    awz: float,
) -> dict[str, float]:
    """Longueurs de zones HAV proportionnelles à la longueur active du chemin."""

    length = _finite_real(total_length, "La longueur du chemin")
    if length < 0:
        raise ValueError("La longueur du chemin doit être positive ou nulle.")
    contributions = hav_axis_contributions(awx, awy, awz)
    fractions = contributions["fractions"]
    assert isinstance(fractions, Mapping)
    return {axis: length * float(fractions[axis]) for axis in AXIS_NAMES}


def wbv_equivalent_from_axes(awx: float, awy: float, awz: float) -> dict[str, object]:
    """Applique les facteurs WBV et détecte toutes les dominances au centième."""

    raw_values = {
        axis: _finite_real(value, f"a{axis.lower()}")
        for axis, value in zip(AXIS_NAMES, (awx, awy, awz), strict=True)
    }
    if any(value < 0 for value in raw_values.values()):
        raise ValueError("Les accélérations par axe doivent être positives ou nulles.")
    weighted = {
        axis: raw_values[axis] * float(WBV_AXIS_FACTORS[axis]) for axis in AXIS_NAMES
    }
    equivalent = max(weighted.values())
    rounded_maximum = threshold_display_value(equivalent)
    dominant_axes = tuple(
        axis for axis in AXIS_NAMES
        if threshold_display_value(weighted[axis]) == rounded_maximum
    )
    return {
        "equivalent": equivalent,
        "weighted": weighted,
        "dominant_axes": dominant_axes,
    }


def axes_equivalent(
    awx: float,
    awy: float,
    awz: float,
    study_type: str,
) -> float:
    """Valeur équivalente commune utilisée par le nomogramme et la carte."""

    study_parameters(study_type)
    if study_type == STUDY_HAV:
        return hav_equivalent_from_axes(awx, awy, awz)
    return float(wbv_equivalent_from_axes(awx, awy, awz)["equivalent"])


def axis_component_maximum(
    awx: float,
    awy: float,
    awz: float,
    axis: str,
    study_type: str,
) -> float:
    """Maximum saisissable d'un axe sans dépasser l'échelle nominale."""

    study = study_parameters(study_type)
    if axis not in AXIS_KEYS:
        raise ValueError(f"Axe inconnu {axis!r}.")
    values = {
        key: _finite_real(value, key)
        for key, value in zip(AXIS_KEYS, (awx, awy, awz), strict=True)
    }
    if any(value < 0 for value in values.values()):
        raise ValueError("Les accélérations par axe doivent être positives ou nulles.")
    maximum = float(study["acceleration_max"])
    if study_type == STUDY_WBV:
        factor = float(WBV_AXIS_FACTORS[axis.upper()[-1]])
        return maximum / factor
    other_square_sum = sum(
        value * value for key, value in values.items() if key != axis
    )
    return sqrt(max(0.0, maximum * maximum - other_square_sum))


def bound_axes_to_nominal_scale(
    awx: float,
    awy: float,
    awz: float,
    study_type: str,
) -> dict[str, float]:
    """Normalise un ancien état par axes dans l'échelle nominale fixe."""

    study = study_parameters(study_type)
    values = {
        key: _finite_real(value, key)
        for key, value in zip(AXIS_KEYS, (awx, awy, awz), strict=True)
    }
    if any(value < 0 for value in values.values()):
        raise ValueError("Les accélérations par axe doivent être positives ou nulles.")
    maximum = float(study["acceleration_max"])
    if study_type == STUDY_WBV:
        return {
            key: min(value, maximum / float(WBV_AXIS_FACTORS[key.upper()[-1]]))
            for key, value in values.items()
        }
    equivalent = hav_equivalent_from_axes(**values)
    if equivalent <= maximum or equivalent == 0:
        return values
    ratio = maximum / equivalent
    return {key: value * ratio for key, value in values.items()}


NICE_UPPER_FACTORS = (1.0, 1.5, 2.0, 2.5, 5.0, 7.5, 10.0)


def unique_map_nice_upper_bound(value: float) -> float:
    """Retourne la première borne lisible contenant ``value``."""

    numeric = _positive_real(value, "La valeur")
    scale = 1.0
    while numeric > 10.0 * scale:
        scale *= 10.0
    while numeric <= scale and scale > 0.001:
        scale /= 10.0
    for factor in NICE_UPPER_FACTORS:
        candidate = factor * scale
        if numeric <= candidate:
            return candidate
    return 10.0 * scale


def display_scale_parameters(
    acceleration: float,
    duration_minutes: int,
    study_type: str = STUDY_WBV,
) -> dict[str, float]:
    """Calcule les maxima effectifs du nomogramme avec environ 8 % de marge."""

    study = study_parameters(study_type)
    accel = _finite_real(acceleration, str(study["symbol"]))
    if accel < 0:
        raise ValueError("L’accélération doit être positive ou nulle.")
    duration = _finite_real(duration_minutes, "La durée")
    if duration < DURATION_MINUTES_MIN:
        raise ValueError("La durée doit être au moins égale à 5 minutes.")
    nominal_accel = float(study["acceleration_max"])
    acceleration_max = nominal_accel if accel <= nominal_accel else unique_map_nice_upper_bound(accel * 1.08)
    duration_hours = duration / 60.0
    duration_max_hours = (
        DURATION_MINUTES_MAX / 60.0
        if duration <= DURATION_MINUTES_MAX
        else unique_map_nice_upper_bound(duration_hours * 1.08)
    )
    duration_max = duration_max_hours * 60.0
    return {
        "acceleration_max": acceleration_max,
        "duration_max_minutes": duration_max,
        "a8_max": acceleration_max * sqrt(duration_max / REFERENCE_DURATION_MINUTES),
    }


def risk_map_display_parameters(
    acceleration: float,
    duration_minutes: int,
    study_type: str = STUDY_WBV,
) -> dict[str, float]:
    """Domaines de la carte 2D, alignés sur l'onglet exposition unique."""

    study_parameters(study_type)
    accel = _finite_real(acceleration, "L’accélération")
    if accel < 0:
        raise ValueError("L’accélération doit être positive ou nulle.")
    duration = _finite_real(duration_minutes, "La durée")
    if duration < DURATION_MINUTES_MIN:
        raise ValueError("La durée doit être au moins égale à 5 minutes.")
    nominal_x = 10.0 if study_type == STUDY_HAV else 2.0
    if accel <= nominal_x:
        x_max = nominal_x
    elif study_type == STUDY_HAV and accel <= 12.0:
        x_max = 12.0
    elif study_type == STUDY_WBV and accel <= 2.5:
        x_max = 2.5
    else:
        x_max = unique_map_nice_upper_bound(accel * 1.08)
    hours = duration / 60.0
    max_hours = 8.0 if hours <= 8.0 else 12.0 if hours <= 12.0 else unique_map_nice_upper_bound(hours * 1.08)
    return {"acceleration_max": x_max, "duration_max_hours": max_hours}


def bounded_tick_step(maximum: float, target_count: int = 10) -> float:
    """Pas lisible garantissant un nombre borné de libellés."""

    upper = _positive_real(maximum, "Le maximum")
    if target_count < 2:
        raise ValueError("target_count doit être au moins égal à deux.")
    return unique_map_nice_upper_bound(upper / target_count)


def dynamic_a8_tick_values(a8_max: float) -> tuple[float, ...]:
    """Graduations A(8) lisibles, jamais sous 0,10 et en nombre borné."""

    maximum = _positive_real(a8_max, "Le maximum A(8)")
    values = {value for value in A8_TICK_VALUES if 0.1 <= value <= maximum}
    if maximum > max(A8_TICK_VALUES):
        step = bounded_tick_step(maximum, 8)
        index = 1
        while index * step <= maximum + 1e-12:
            if index * step >= 0.1:
                values.add(index * step)
            index += 1
    return tuple(sorted(values))


def risk_zone_label_anchors(
    acceleration_max: float,
    duration_max_hours: float,
    action_value: float,
    limit_value: float,
    *,
    sample_count: int = 260,
) -> dict[str, Point]:
    """Place chaque libellé dans une portion assez haute de sa zone réelle."""

    x_max = _positive_real(acceleration_max, "Le maximum d’accélération")
    y_max = _positive_real(duration_max_hours, "Le maximum de durée")
    action, limit = _validate_thresholds(action_value, limit_value, require_representable=False)
    definitions = {
        "green": lambda a: (0.0, min(y_max, REFERENCE_DURATION_HOURS * (action / a) ** 2)),
        "orange": lambda a: (
            min(y_max, REFERENCE_DURATION_HOURS * (action / a) ** 2),
            min(y_max, REFERENCE_DURATION_HOURS * (limit / a) ** 2),
        ),
        "red": lambda a: (
            min(y_max, REFERENCE_DURATION_HOURS * (limit / a) ** 2),
            y_max,
        ),
    }
    result: dict[str, Point] = {}
    for zone, bounds in definitions.items():
        candidates: list[tuple[float, float, float]] = []
        for index in range(1, sample_count + 1):
            acceleration = x_max * index / sample_count
            low, high = bounds(acceleration)
            height = high - low
            if height >= y_max * 0.12:
                candidates.append((acceleration, (low + high) / 2.0, height))
        if candidates:
            weight = sum(item[2] for item in candidates)
            result[zone] = (
                sum(item[0] * item[2] for item in candidates) / weight,
                sum(item[1] * item[2] for item in candidates) / weight,
            )
    return result


def threshold_display_value(value: float) -> float:
    numeric = _finite_real(value, "A(8)")
    return float(Decimal(str(numeric)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def duration_to_threshold_minutes(acceleration: float, threshold: float) -> float:
    accel = _positive_real(acceleration, "L’accélération")
    target = _positive_real(threshold, "Le seuil")
    duration = REFERENCE_DURATION_MINUTES * (target / accel) ** 2
    if not isfinite(duration):
        raise ValueError("La durée de seuil ne peut pas être représentée.")
    return duration


def acceleration_to_threshold(duration_minutes: float, threshold: float) -> float:
    """Accélération exacte nécessaire pour atteindre un seuil à durée fixée."""

    duration = _positive_real(duration_minutes, "La durée")
    target = _positive_real(threshold, "Le seuil")
    acceleration = target / sqrt(duration / REFERENCE_DURATION_MINUTES)
    if not isfinite(acceleration):
        raise ValueError("L’accélération de seuil ne peut pas être représentée.")
    return acceleration


def visible_threshold_durations(
    acceleration: float,
    duration_minutes: int,
    action_value: float,
    limit_value: float,
) -> dict[str, float]:
    """Durées exactes à afficher selon A(8) arrondie comme dans app.py."""

    exact_a8 = calculate_a8(acceleration, duration_minutes)
    displayed = threshold_display_value(exact_a8)
    action = threshold_display_value(action_value)
    limit = threshold_display_value(limit_value)
    result: dict[str, float] = {}
    if displayed >= action:
        result["action"] = duration_to_threshold_minutes(acceleration, action_value)
    if displayed >= limit:
        result["limit"] = duration_to_threshold_minutes(acceleration, limit_value)
    return result


def threshold_reference_geometry(
    acceleration: float,
    threshold: float,
    study_type: str,
    *,
    acceleration_display_max: float,
    duration_display_max_minutes: float,
) -> tuple[Point, Point, Point] | None:
    """Géométrie exacte d'une droite T_VLA ou T_VLE, sans contrôle interactif."""

    duration = duration_to_threshold_minutes(acceleration, threshold)
    if duration < DURATION_MINUTES_MIN or duration > duration_display_max_minutes:
        return None
    parameters = parabolic_parameters(
        study_type, acceleration_display_max, duration_display_max_minutes
    )
    k = parameters["k"]
    u = k * acceleration**PARABOLIC_Q
    v = k**-1 * (duration / REFERENCE_DURATION_MINUTES) ** (PARABOLIC_Q / 2.0)
    math_points = ((-u, u * u), (0.0, threshold**PARABOLIC_Q), (v, v * v))
    return tuple(
        parabolic_to_svg(
            point,
            study_type,
            acceleration_max=acceleration_display_max,
            duration_max_minutes=duration_display_max_minutes,
        )
        for point in math_points
    )  # type: ignore[return-value]


def threshold_reference_geometry_by_duration(
    duration_minutes: float,
    threshold: float,
    study_type: str,
    *,
    acceleration_display_max: float,
    duration_display_max_minutes: float,
) -> tuple[Point, Point, Point] | None:
    """Droite exacte de seuil calculée à durée constante."""

    study = study_parameters(study_type)
    acceleration = acceleration_to_threshold(duration_minutes, threshold)
    if not float(study["acceleration_min"]) <= acceleration <= acceleration_display_max:
        return None
    parameters = parabolic_parameters(
        study_type, acceleration_display_max, duration_display_max_minutes
    )
    k = parameters["k"]
    u = k * acceleration**PARABOLIC_Q
    v = k**-1 * (
        duration_minutes / REFERENCE_DURATION_MINUTES
    ) ** (PARABOLIC_Q / 2.0)
    math_points = ((-u, u * u), (0.0, threshold**PARABOLIC_Q), (v, v * v))
    return tuple(
        parabolic_to_svg(
            point,
            study_type,
            acceleration_max=acceleration_display_max,
            duration_max_minutes=duration_display_max_minutes,
        )
        for point in math_points
    )  # type: ignore[return-value]


def risk_map_duration_hours(
    a8_value: float,
    acceleration: float,
    *,
    maximum_hours: float = 12.0,
) -> float:
    """Durée d'une isodose A(8) dans la carte accélération × durée."""

    dose = _finite_real(a8_value, "A(8)")
    accel = _finite_real(acceleration, "L’accélération")
    maximum = _finite_real(maximum_hours, "La durée maximale")
    if dose < 0 or accel < 0 or maximum <= 0:
        raise ValueError("La dose et l’accélération doivent être positives.")
    if accel == 0:
        return maximum
    return min(maximum, REFERENCE_DURATION_HOURS * (dose / accel) ** 2)


def risk_map_normalized_point(
    acceleration: float,
    duration_minutes: int,
    study_type: str = STUDY_WBV,
    *,
    acceleration_max: float | None = None,
    duration_max_minutes: float | None = None,
) -> Point:
    """Coordonnées normalisées du point sélectionné dans la carte 2D."""

    parameters = study_parameters(study_type)
    accel = _finite_real(acceleration, str(parameters["symbol"]))
    if accel < 0:
        raise ValueError("L’accélération doit être positive ou nulle.")
    duration = _finite_real(duration_minutes, "La durée")
    if duration < DURATION_MINUTES_MIN:
        raise ValueError("La durée doit être au moins égale à 5 minutes.")
    if acceleration_max is None or duration_max_minutes is None:
        scale = risk_map_display_parameters(accel, int(duration), study_type)
        acceleration_max = float(scale["acceleration_max"])
        duration_max_minutes = float(scale["duration_max_hours"]) * 60.0
    return (accel / acceleration_max, duration / duration_max_minutes)


Point = tuple[float, float]


def parabolic_parameters(
    study_type: str = STUDY_WBV,
    acceleration_max: float | None = None,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
) -> dict[str, float]:
    """Calcule les paramètres d'une transformation affine commune de la parabole."""

    parameters = study_parameters(study_type)
    acceleration_max = float(acceleration_max or parameters["acceleration_max"])
    if acceleration_max <= float(parameters["acceleration_min"]):
        raise ValueError("Le maximum d’accélération doit dépasser le minimum.")
    if duration_max_minutes <= DURATION_MINUTES_MIN:
        raise ValueError("Le maximum de durée doit dépasser cinq minutes.")
    raw_left_max = acceleration_max**PARABOLIC_Q
    raw_right_max = (
        duration_max_minutes / REFERENCE_DURATION_MINUTES
    ) ** (PARABOLIC_Q / 2.0)
    k = sqrt(raw_right_max / raw_left_max)
    max_abscissa = k * raw_left_max
    max_ordinate = max_abscissa**2
    scale = min(
        (PARABOLIC_RIGHT_LABEL_X - PARABOLIC_CENTER_X) / max_abscissa,
        SVG_USEFUL_HEIGHT / max_ordinate,
    )
    return {
        "k": k,
        "max_abscissa": max_abscissa,
        "max_ordinate": max_ordinate,
        "scale": scale,
    }


def irvd_parabolic_parameters(
    duration_max_minutes: float = DURATION_MINUTES_MAX,
    *,
    exponent: float = IRVD_PARABOLIC_R,
) -> dict[str, float]:
    """Paramètres exacts de la parabole IRVD et de son affine commune."""

    duration = _finite_real(duration_max_minutes, "La durée maximale IRVD")
    power = _finite_real(exponent, "L’exposant IRVD")
    if duration <= DURATION_MINUTES_MIN:
        raise ValueError("Le maximum de durée IRVD doit dépasser cinq minutes.")
    if power <= 0:
        raise ValueError("L’exposant IRVD doit être strictement positif.")
    raw_left_max = (
        IRVD_REFERENCE_DURATION_HOURS
        / irvd_action_duration_hours(IRVD_ACCELERATION_MAX)
    ) ** power
    raw_right_max = (
        (duration / 60.0) / IRVD_REFERENCE_DURATION_HOURS
    ) ** power
    k = sqrt(raw_right_max / raw_left_max)
    max_abscissa = k * raw_left_max
    max_ordinate = max_abscissa * max_abscissa
    scale_x = (
        PARABOLIC_RIGHT_LABEL_X - PARABOLIC_CENTER_X
    ) / max_abscissa
    scale_y = SVG_USEFUL_HEIGHT / max_ordinate
    return {
        "exponent": power,
        "k": k,
        "max_abscissa": max_abscissa,
        "max_ordinate": max_ordinate,
        "scale_x": scale_x,
        "scale_y": scale_y,
    }


def irvd_parabolic_math_points(
    acceleration: float,
    duration_minutes: float,
    *,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
    exponent: float = IRVD_PARABOLIC_R,
) -> tuple[Point, Point, Point]:
    """Points mathématiques exacts accélération, IRVDa et durée."""

    resultant = _finite_real(acceleration, "L’accélération IRVD")
    duration = _finite_real(duration_minutes, "La durée IRVD")
    if not IRVD_ACCELERATION_MIN <= resultant <= IRVD_RESULTANT_ACCELERATION_MAX:
        raise ValueError(
            "L’accélération résultante IRVD doit appartenir à [0,2 ; 80,0] m.s⁻²."
        )
    if duration < DURATION_MINUTES_MIN:
        raise ValueError("La durée IRVD doit être au moins égale à cinq minutes.")
    parameters = irvd_parabolic_parameters(
        duration_max_minutes,
        exponent=exponent,
    )
    k = parameters["k"]
    power = parameters["exponent"]
    action_duration = irvd_action_duration_hours(resultant)
    duration_hours = duration / 60.0
    u = k * (IRVD_REFERENCE_DURATION_HOURS / action_duration) ** power
    v = k**-1 * (duration_hours / IRVD_REFERENCE_DURATION_HOURS) ** power
    irvda_power = (duration_hours / action_duration) ** power
    return (-u, u * u), (0.0, irvda_power), (v, v * v)


def irvd_parabolic_to_svg(
    point: Point,
    *,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
    exponent: float = IRVD_PARABOLIC_R,
) -> Point:
    """Transformation affine commune des trois points IRVD vers le SVG."""

    x = _finite_real(point[0], "x parabole IRVD")
    y = _finite_real(point[1], "y parabole IRVD")
    parameters = irvd_parabolic_parameters(
        duration_max_minutes,
        exponent=exponent,
    )
    return (
        PARABOLIC_CENTER_X + parameters["scale_x"] * x,
        SVG_Y_BOTTOM - parameters["scale_y"] * y,
    )


def irvd_parabolic_geometry(
    acceleration: float,
    duration_minutes: float,
    *,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
    exponent: float = IRVD_PARABOLIC_R,
) -> tuple[Point, Point, Point]:
    """Points SVG colinéaires a, IRVDa et T."""

    return tuple(
        irvd_parabolic_to_svg(
            point,
            duration_max_minutes=duration_max_minutes,
            exponent=exponent,
        )
        for point in irvd_parabolic_math_points(
            acceleration,
            duration_minutes,
            duration_max_minutes=duration_max_minutes,
            exponent=exponent,
        )
    )  # type: ignore[return-value]


def irvd_acceleration_y(
    value: float,
    *,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
) -> float:
    """Ordonnée commune aux trois barres IRVD et à la branche résultante."""

    acceleration = _finite_real(value, "L’accélération IRVD")
    if acceleration < 0:
        raise ValueError("L’accélération IRVD doit être positive ou nulle.")
    if acceleration == 0:
        return SVG_Y_BOTTOM
    parameters = irvd_parabolic_parameters(duration_max_minutes)
    u = parameters["k"] * (
        IRVD_REFERENCE_DURATION_HOURS / irvd_action_duration_hours(acceleration)
    ) ** parameters["exponent"]
    return SVG_Y_BOTTOM - parameters["scale_y"] * u * u


def irvd_scale_candidate_metrics(exponent: float) -> dict[str, float]:
    """Mesures reproductibles utilisées pour choisir l'exposant graphique."""

    parameters = irvd_parabolic_parameters(exponent=exponent)
    acceleration_points = [
        (
            PARABOLIC_CENTER_X
            - parameters["scale_x"]
            * parameters["k"]
            * (1.0 / irvd_action_duration_hours(value)) ** exponent,
            SVG_Y_BOTTOM
            - parameters["scale_y"]
            * (
                parameters["k"]
                * (1.0 / irvd_action_duration_hours(value)) ** exponent
            )
            ** 2,
        )
        for value in IRVD_ACCELERATION_TICKS
    ]
    duration_points = []
    for minutes in DURATION_LABEL_MINUTES:
        v = parameters["k"] ** -1 * (minutes / 60.0) ** exponent
        duration_points.append(
            (
                PARABOLIC_CENTER_X + parameters["scale_x"] * v,
                SVG_Y_BOTTOM - parameters["scale_y"] * v * v,
            )
        )
    return {
        "horizontal_occupation": parameters["scale_x"] * parameters["max_abscissa"],
        "vertical_occupation": parameters["scale_y"] * parameters["max_ordinate"],
        "minimum_acceleration_tick_gap": min(
            hypot(right[0] - left[0], right[1] - left[1])
            for left, right in zip(acceleration_points, acceleration_points[1:])
        ),
        "minimum_duration_tick_gap": min(
            hypot(right[0] - left[0], right[1] - left[1])
            for left, right in zip(duration_points, duration_points[1:])
        ),
    }


def parabolic_math_points(
    aeq: float,
    duration_minutes: int,
    study_type: str = STUDY_WBV,
    *,
    acceleration_max: float | None = None,
    duration_max_minutes: float | None = None,
) -> tuple[Point, Point, Point]:
    """Points mathématiques exacts du nomogramme parabolique."""

    study = study_parameters(study_type)
    acceleration = _positive_real(aeq, str(study["symbol"]))
    duration = _finite_real(duration_minutes, "La durée")
    if duration < DURATION_MINUTES_MIN or not duration.is_integer():
        raise ValueError("La durée doit être un nombre entier d’au moins cinq minutes.")
    if acceleration_max is None or duration_max_minutes is None:
        display = display_scale_parameters(acceleration, int(duration), study_type)
        acceleration_max = float(display["acceleration_max"])
        duration_max_minutes = float(display["duration_max_minutes"])
    parabola = parabolic_parameters(study_type, acceleration_max, duration_max_minutes)
    k = parabola["k"]
    u = k * acceleration**PARABOLIC_Q
    v = k**-1 * (
        duration / REFERENCE_DURATION_MINUTES
    ) ** (PARABOLIC_Q / 2.0)
    a8_power = calculate_a8(acceleration, int(duration), study_type) ** PARABOLIC_Q
    return (-u, u * u), (0.0, a8_power), (v, v * v)


def parabolic_to_svg(
    point: Point,
    study_type: str = STUDY_WBV,
    *,
    acceleration_max: float | None = None,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
) -> Point:
    """Transformation affine commune des coordonnées paraboliques vers le SVG."""

    x = _finite_real(point[0], "x parabole")
    y = _finite_real(point[1], "y parabole")
    scale = parabolic_parameters(study_type, acceleration_max, duration_max_minutes)["scale"]
    return (PARABOLIC_CENTER_X + scale * x, SVG_Y_BOTTOM - scale * y)


def parabolic_acceleration_y(
    value: float,
    study_type: str = STUDY_WBV,
    *,
    acceleration_max: float | None = None,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
) -> float:
    """Ordonnée commune à la branche d’accélération et aux trois barres d’axes."""

    acceleration = _finite_real(value, "L’accélération")
    if acceleration < 0:
        raise ValueError("L’accélération doit être positive ou nulle.")
    if acceleration == 0:
        return SVG_Y_BOTTOM
    parameters = parabolic_parameters(study_type, acceleration_max, duration_max_minutes)
    u = parameters["k"] * acceleration**PARABOLIC_Q
    return SVG_Y_BOTTOM - parameters["scale"] * u * u


def axis_bar_y(
    value: float,
    study_type: str = STUDY_WBV,
    *,
    acceleration_max: float | None = None,
    duration_max_minutes: float = DURATION_MINUTES_MAX,
) -> float:
    """Alias métier explicite de l’ordonnée commune aux barres X/Y/Z."""

    return parabolic_acceleration_y(
        value,
        study_type,
        acceleration_max=acceleration_max,
        duration_max_minutes=duration_max_minutes,
    )


def parabolic_geometry(
    aeq: float,
    duration_minutes: int,
    study_type: str = STUDY_WBV,
    *,
    acceleration_max: float | None = None,
    duration_max_minutes: float | None = None,
) -> tuple[Point, Point, Point]:
    """Points SVG colinéaires aeq, A(8) et T du nomogramme parabolique."""

    if acceleration_max is None or duration_max_minutes is None:
        display = display_scale_parameters(aeq, duration_minutes, study_type)
        acceleration_max = float(display["acceleration_max"])
        duration_max_minutes = float(display["duration_max_minutes"])
    points = parabolic_math_points(
        aeq,
        duration_minutes,
        study_type,
        acceleration_max=acceleration_max,
        duration_max_minutes=duration_max_minutes,
    )
    return tuple(
        parabolic_to_svg(
            point,
            study_type,
            acceleration_max=acceleration_max,
            duration_max_minutes=duration_max_minutes,
        )
        for point in points
    )  # type: ignore[return-value]


def _validate_defaults(
    aeq_default: object,
    duration_default_min: object,
    study_type: str = STUDY_WBV,
) -> tuple[float, int]:
    parameters = study_parameters(study_type)
    acceleration = _positive_real(aeq_default, f"{parameters['symbol']} initiale")
    duration = _finite_real(duration_default_min, "La durée initiale")
    if duration < DURATION_MINUTES_MIN:
        raise ValueError("La durée initiale doit être au moins égale à cinq minutes.")
    return quantize_aeq(acceleration, study_type), quantize_duration_minutes(duration)


def _validate_input_mode(value: object, fallback: str = INPUT_MODE_EQUIVALENT) -> str:
    if value in VALID_INPUT_MODES:
        return str(value)
    if fallback not in VALID_INPUT_MODES:
        raise ValueError(
            "input_mode_default doit valoir 'equivalent' ou 'axes'."
        )
    return fallback


def _validate_irvd_input_mode(
    value: object,
    fallback: str = IRVD_INPUT_MODE_DIRECT,
) -> str:
    if value in VALID_IRVD_INPUT_MODES:
        return str(value)
    if fallback not in VALID_IRVD_INPUT_MODES:
        raise ValueError("Le mode IRVD doit valoir 'direct' ou 'axes'.")
    return fallback


def _validate_assessment_mode(
    value: object,
    study_type: str,
    fallback: str = ASSESSMENT_A8,
) -> str:
    if fallback not in VALID_ASSESSMENT_MODES:
        raise ValueError("assessment_mode_default doit valoir 'a8' ou 'irvd'.")
    if study_type == STUDY_WBV:
        if fallback == ASSESSMENT_IRVD:
            raise ValueError("L’évaluation IRVD est réservée au domaine HAV.")
        return ASSESSMENT_A8
    if value in VALID_ASSESSMENT_MODES:
        return str(value)
    return fallback


def _axis_value(value: object, name: str, fallback: float) -> float:
    try:
        numeric = _finite_real(value, name)
        if numeric < 0:
            raise ValueError
        return numeric
    except (TypeError, ValueError):
        return fallback


def _default_axes(aeq_default: float, study_type: str) -> dict[str, float]:
    if study_type == STUDY_HAV:
        shared = aeq_default / sqrt(3.0)
        return {"awx": shared, "awy": shared, "awz": shared}
    return {"awx": 0.0, "awy": 0.0, "awz": aeq_default}


def _validate_axes_default(
    axes_default: object,
    aeq_default: float,
    study_type: str,
) -> dict[str, float]:
    fallback = _default_axes(aeq_default, study_type)
    if axes_default is None:
        return bound_axes_to_nominal_scale(
            fallback["awx"], fallback["awy"], fallback["awz"], study_type
        )
    if isinstance(axes_default, Mapping):
        raw_values = tuple(axes_default.get(key) for key in AXIS_KEYS)
    elif isinstance(axes_default, Sequence) and not isinstance(axes_default, (str, bytes)):
        if len(axes_default) != 3:
            raise ValueError("axes_default doit contenir exactement trois valeurs.")
        raw_values = tuple(axes_default)
    else:
        raise TypeError("axes_default doit être un mapping ou une séquence de trois valeurs.")
    result = {}
    for key, name, raw in zip(AXIS_KEYS, ("awx", "awy", "awz"), raw_values, strict=True):
        numeric = _finite_real(raw, name)
        if numeric < 0:
            raise ValueError(f"{name} doit être positive ou nulle.")
        result[key] = numeric
    return bound_axes_to_nominal_scale(
        result["awx"], result["awy"], result["awz"], study_type
    )


def _mapping_value(value: object, name: str, fallback: float) -> float:
    try:
        return _finite_real(value, name)
    except (TypeError, ValueError):
        return fallback


def _quantize_irvd_acceleration(
    value: object,
    name: str,
    *,
    minimum: float,
    maximum: float,
) -> float:
    """Normalise une saisie IRVD au pas métier de 0,1 m.s⁻²."""
    numeric = _axis_value(value, name, minimum)
    quantized = float(
        Decimal(str(numeric)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    )
    return min(maximum, max(minimum, quantized))


def _bound_irvd_axes_to_resultant(
    axes: Mapping[str, float],
) -> dict[str, float]:
    """Conserve les proportions tout en bornant la résultante IRVD à 80 m.s⁻²."""
    keys = ("irvd_ax", "irvd_ay", "irvd_az")
    resultant = hypot(*(axes[key] for key in keys))
    if resultant <= IRVD_RESULTANT_ACCELERATION_MAX or resultant == 0:
        return {key: axes[key] for key in keys}
    ratio = IRVD_RESULTANT_ACCELERATION_MAX / resultant
    return {
        key: floor(axes[key] * ratio * 10.0 + 1e-12) / 10.0
        for key in keys
    }


def _validated_selection(
    state: object,
    fallback_aeq: float,
    fallback_duration: int,
    study_type: str = STUDY_WBV,
    *,
    fallback_input_mode: str = INPUT_MODE_EQUIVALENT,
    fallback_axes: Mapping[str, float] | None = None,
    fallback_assessment_mode: str = ASSESSMENT_A8,
    fallback_irvd_axes: Mapping[str, float] | None = None,
    fallback_irvd_input_mode: str = IRVD_INPUT_MODE_DIRECT,
    fallback_irvd_direct: float = 2.0,
) -> dict[str, object]:
    selection: object = None
    if isinstance(state, Mapping):
        selection = state.get("selection")
    else:
        selection = getattr(state, "selection", None)

    default_axes = dict(fallback_axes or _default_axes(fallback_aeq, study_type))
    if not isinstance(selection, Mapping):
        selection = {}

    mode = _validate_input_mode(selection.get("input_mode"), fallback_input_mode)
    assessment_mode = _validate_assessment_mode(
        selection.get("assessment_mode"),
        study_type,
        fallback_assessment_mode,
    )
    default_irvd_axes = {
        "irvd_ax": 0.0,
        "irvd_ay": 0.0,
        "irvd_az": 0.0,
        **dict(fallback_irvd_axes or {}),
    }
    default_irvd_mode = _validate_irvd_input_mode(
        fallback_irvd_input_mode,
        IRVD_INPUT_MODE_DIRECT,
    )
    default_irvd_direct = _quantize_irvd_acceleration(
        fallback_irvd_direct,
        "L’accélération résultante IRVD initiale",
        minimum=IRVD_ACCELERATION_MIN,
        maximum=IRVD_RESULTANT_ACCELERATION_MAX,
    )
    equivalent_acceleration = _mapping_value(
        selection.get("equivalent_aeq", selection.get("aeq")),
        "L’accélération équivalente",
        fallback_aeq,
    )
    duration = _mapping_value(
        selection.get("duration_minutes"),
        "La durée",
        float(fallback_duration),
    )
    try:
        parameters = study_parameters(study_type)
        normalized_equivalent = min(float(parameters["acceleration_max"]), float(
            Decimal(str(equivalent_acceleration)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        ))
        normalized_duration = int(
            Decimal(str(duration)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        if normalized_equivalent < float(parameters["acceleration_min"]):
            raise ValueError("L’accélération est inférieure au minimum.")
        if normalized_duration < DURATION_MINUTES_MIN:
            raise ValueError("La durée est inférieure au minimum.")
        raw_axes = {
            key: _axis_value(selection.get(key), key, default_axes[key])
            for key in AXIS_KEYS
        }
        axes = bound_axes_to_nominal_scale(
            raw_axes["awx"], raw_axes["awy"], raw_axes["awz"], study_type
        )
        calculated = axes_equivalent(
            axes["awx"], axes["awy"], axes["awz"], study_type
        )
        acceleration = calculated if mode == INPUT_MODE_AXES else normalized_equivalent
        irvd_axes = {
            key: _axis_value(selection.get(key), key, default_irvd_axes[key])
            for key in ("irvd_ax", "irvd_ay", "irvd_az")
        }
        irvd_axes = {
            key: _quantize_irvd_acceleration(
                value,
                key,
                minimum=0.0,
                maximum=IRVD_COMPONENT_ACCELERATION_MAX,
            )
            for key, value in irvd_axes.items()
        }
        irvd_axes = _bound_irvd_axes_to_resultant(irvd_axes)
        if "irvd_input_mode" in selection:
            irvd_mode = _validate_irvd_input_mode(
                selection.get("irvd_input_mode"),
                default_irvd_mode,
            )
        else:
            irvd_mode = (
                IRVD_INPUT_MODE_AXES
                if any(value > 0 for value in irvd_axes.values())
                else IRVD_INPUT_MODE_DIRECT
            )
        irvd_direct = _quantize_irvd_acceleration(
            selection.get("irvd_a_direct", default_irvd_direct),
            "L’accélération résultante IRVD directe",
            minimum=IRVD_ACCELERATION_MIN,
            maximum=IRVD_RESULTANT_ACCELERATION_MAX,
        )
        wbv = wbv_equivalent_from_axes(
            axes["awx"], axes["awy"], axes["awz"]
        ) if study_type == STUDY_WBV else None
        return {
            "assessment_mode": assessment_mode,
            "input_mode": mode,
            "aeq": acceleration,
            "equivalent_aeq": normalized_equivalent,
            **axes,
            **irvd_axes,
            "irvd_input_mode": irvd_mode,
            "irvd_a_direct": irvd_direct,
            "duration_minutes": normalized_duration,
            "dominant_axes": list(wbv["dominant_axes"]) if wbv else [],
        }
    except (TypeError, ValueError):
        calculated = axes_equivalent(
            default_axes["awx"], default_axes["awy"], default_axes["awz"], study_type
        )
        mode = _validate_input_mode(fallback_input_mode)
        wbv = wbv_equivalent_from_axes(
            default_axes["awx"], default_axes["awy"], default_axes["awz"]
        ) if study_type == STUDY_WBV else None
        return {
            "assessment_mode": _validate_assessment_mode(
                fallback_assessment_mode,
                study_type,
                fallback_assessment_mode,
            ),
            "input_mode": mode,
            "aeq": calculated if mode == INPUT_MODE_AXES else fallback_aeq,
            "equivalent_aeq": fallback_aeq,
            **default_axes,
            **default_irvd_axes,
            "irvd_input_mode": default_irvd_mode,
            "irvd_a_direct": default_irvd_direct,
            "duration_minutes": fallback_duration,
            "dominant_axes": list(wbv["dominant_axes"]) if wbv else [],
        }


NOMOGRAM_HTML = """
<section class="nomogram-shell" aria-label="Nomogramme A(8) pour les vibrations corps entier">
  <header class="nomogram-header">
    <h2>Exposition quotidienne aux vibrations</h2>
    <p>Déplacez les deux curseurs pour déterminer A(8)</p>
  </header>
  <section id="assessment-strip" class="assessment-strip" aria-label="Choix de l’évaluation">
    <div class="assessment-choice">
      <div id="assessment-options" class="assessment-options" role="radiogroup" aria-label="Évaluation HAV">
        <span class="assessment-guidance">Deux évaluations complémentaires</span>
        <div class="assessment-mode-pair">
          <button type="button" role="radio" aria-checked="true" data-assessment-mode="a8">Dose vibratoire A(8)</button>
          <span id="comparison-a8" class="assessment-indicator" aria-live="polite">A(8) = —</span>
        </div>
        <div class="assessment-mode-pair">
          <button type="button" role="radio" aria-checked="false" data-assessment-mode="irvd">Risque vasculaire (IRVD)</button>
          <span id="comparison-irvd" class="assessment-indicator" aria-live="polite">IRVD : à renseigner</span>
        </div>
      </div>
      <span id="assessment-static" class="assessment-static" hidden>Dose vibratoire A(8)</span>
      <details id="advanced-settings" class="control-picker advanced-settings">
        <summary id="advanced-settings-summary" aria-expanded="false">Paramètres</summary>
        <div class="control-picker-menu advanced-settings-menu">
          <div class="advanced-setting-block">
            <span class="advanced-setting-label">Mode de saisie</span>
            <div class="threshold-mode-options paired-options" role="radiogroup" aria-label="Mode de saisie de l’accélération">
              <button type="button" role="radio" aria-checked="true" data-input-mode="equivalent">Accélération équivalente</button>
              <button type="button" role="radio" aria-checked="false" data-input-mode="axes">Accélérations pondérées par axe</button>
            </div>
          </div>
          <div class="advanced-setting-block">
            <span class="advanced-setting-label">Valeurs limites</span>
            <div class="threshold-mode-options" role="radiogroup" aria-label="Mode de calcul des valeurs limites">
              <button type="button" role="radio" aria-checked="true" data-threshold-mode="none">Masqués</button>
              <button type="button" role="radio" aria-checked="false" data-threshold-mode="acceleration">Accélération constante</button>
              <button type="button" role="radio" aria-checked="false" data-threshold-mode="duration">Durée constante</button>
            </div>
          </div>
          <div class="advanced-setting-block">
            <span class="advanced-setting-label">Visualisation 2D</span>
            <div class="threshold-mode-options paired-options" role="radiogroup" aria-label="Affichage de la visualisation 2D">
              <button type="button" role="radio" aria-checked="true" data-map-visible="false">Masquée</button>
              <button type="button" role="radio" aria-checked="false" data-map-visible="true">Affichée</button>
            </div>
          </div>
          <div class="advanced-actions" aria-label="Export du nomogramme">
            <button id="copy-nomogram" type="button">Copier l’image</button>
            <button id="export-excel" type="button">Exporter Excel</button>
            <button id="reset-selection" type="button" aria-label="Réinitialiser la simulation">Réinitialiser</button>
          </div>
          <div id="advanced-action-status" class="advanced-action-status" role="status" aria-live="polite"></div>
        </div>
      </details>
    </div>
    <p id="irvd-working-draft" class="irvd-working-draft" aria-live="polite"></p>
  </section>
  <div id="axes-guidance" class="axes-guidance" role="status" aria-live="polite" hidden></div>
  <svg class="nomogram" viewBox="-250 0 1370 980" role="img"
       aria-label="Nomogramme interactif d’exposition quotidienne A(8)">
    <g id="a8-bands" aria-hidden="true">
      <rect id="band-red" class="band band-red" />
      <rect id="band-orange" class="band band-orange" />
      <rect id="band-green" class="band band-green" />
    </g>

    <g id="duration-ticks" class="ticks" aria-hidden="true"></g>
    <g id="a8-ticks" class="ticks" aria-hidden="true"></g>
    <g id="irvdl-ticks" class="ticks irvdl-ticks" aria-hidden="true" hidden></g>
    <g id="irvd-scale-titles" class="irvd-scale-titles" aria-hidden="true" hidden>
      <text id="irvda-scale-title" text-anchor="end"><tspan>IRVD</tspan><tspan baseline-shift="sub" font-size="72%">A</tspan><tspan baseline-shift="baseline"> = T / T</tspan><tspan baseline-shift="sub" font-size="72%">A</tspan><tspan baseline-shift="baseline">(a)</tspan></text>
      <text id="irvdl-scale-title" text-anchor="start"><tspan>IRVD</tspan><tspan baseline-shift="sub" font-size="72%">L</tspan><tspan baseline-shift="baseline"> = T / T</tspan><tspan baseline-shift="sub" font-size="72%">L</tspan><tspan baseline-shift="baseline">(a)</tspan></text>
    </g>
    <g id="a8-threshold-names" aria-hidden="true">
      <text id="a8-action-name" class="a8-threshold-name a8-threshold-name-action">Valeur Limite d'Action (VLA)</text>
      <text id="a8-limit-name" class="a8-threshold-name a8-threshold-name-limit">Valeur Limite d'Exposition (VLE)</text>
    </g>

    <line id="a8-axis" class="axis axis-result" />
    <path id="aeq-branch" class="parabolic-branch" />
    <g id="hav-contribution-zones" aria-hidden="true" hidden>
      <path id="hav-contribution-x" class="hav-contribution axis-x" pathLength="100" />
      <path id="hav-contribution-y" class="hav-contribution axis-y" pathLength="100" />
      <path id="hav-contribution-z" class="hav-contribution axis-z" pathLength="100" />
    </g>
    <path id="wbv-dominant-contribution" class="wbv-dominant-contribution" aria-hidden="true" hidden />
    <g id="aeq-ticks" class="ticks" aria-hidden="true"></g>
    <path id="duration-branch" class="parabolic-branch" />

    <g id="axes-panel" hidden>
      <g id="axes-ticks" aria-hidden="true"></g>
      <line id="axis-active-x" class="measurement-axis-active axis-x" x1="-200" x2="-200" hidden />
      <line id="axis-active-y" class="measurement-axis-active axis-y" x1="-125" x2="-125" hidden />
      <line id="axis-active-z" class="measurement-axis-active axis-z" x1="-50" x2="-50" hidden />
      <line id="axis-line-x" class="measurement-axis" x1="-200" x2="-200" />
      <line id="axis-line-y" class="measurement-axis" x1="-125" x2="-125" />
      <line id="axis-line-z" class="measurement-axis" x1="-50" x2="-50" />
      <circle id="axis-weighted-x" class="weighted-marker axis-x" r="5" hidden />
      <circle id="axis-weighted-y" class="weighted-marker axis-y" r="5" hidden />
      <circle id="axis-weighted-z" class="weighted-marker axis-z" r="5" hidden />
      <circle id="axis-handle-x" class="axis-handle axis-x" r="8" />
      <circle id="axis-handle-y" class="axis-handle axis-y" r="8" />
      <circle id="axis-handle-z" class="axis-handle axis-z" r="8" />
      <line class="axis-interaction-zone" data-input="awx" x1="-200" x2="-200" />
      <line class="axis-interaction-zone" data-input="awy" x1="-125" x2="-125" />
      <line class="axis-interaction-zone" data-input="awz" x1="-50" x2="-50" />
      <circle id="axis-control-x" class="axis-control" data-input="awx" r="19" role="slider" tabindex="0" aria-label="Composante awx" />
      <circle id="axis-control-y" class="axis-control" data-input="awy" r="19" role="slider" tabindex="0" aria-label="Composante awy" />
      <circle id="axis-control-z" class="axis-control" data-input="awz" r="19" role="slider" tabindex="0" aria-label="Composante awz" />
      <text id="axis-title-x" x="-200" y="116" text-anchor="middle" class="axis-measurement-title"><tspan>a</tspan><tspan baseline-shift="sub" font-size="72%">wx</tspan></text>
      <text id="axis-title-y" x="-125" y="116" text-anchor="middle" class="axis-measurement-title"><tspan>a</tspan><tspan baseline-shift="sub" font-size="72%">wy</tspan></text>
      <text id="axis-title-z" x="-50" y="116" text-anchor="middle" class="axis-measurement-title"><tspan>a</tspan><tspan baseline-shift="sub" font-size="72%">wz</tspan></text>
      <text x="-200" y="136" text-anchor="middle" class="axis-measurement-unit">m.s⁻²</text>
      <text x="-125" y="136" text-anchor="middle" class="axis-measurement-unit">m.s⁻²</text>
      <text x="-50" y="136" text-anchor="middle" class="axis-measurement-unit">m.s⁻²</text>
      <text id="dominant-axis-label" class="dominant-axis-label" text-anchor="middle"></text>
      <text id="axis-raw-name-x" class="axis-marker-name axis-x"></text>
      <text id="axis-raw-name-y" class="axis-marker-name axis-y"></text>
      <text id="axis-raw-name-z" class="axis-marker-name axis-z"></text>
      <text id="axis-raw-value-x" class="axis-marker-value axis-x"></text>
      <text id="axis-raw-value-y" class="axis-marker-value axis-y"></text>
      <text id="axis-raw-value-z" class="axis-marker-value axis-z"></text>
      <text id="axis-percent-x" class="axis-marker-percent axis-x"></text>
      <text id="axis-percent-y" class="axis-marker-percent axis-y"></text>
      <text id="axis-percent-z" class="axis-marker-percent axis-z"></text>
      <text id="axis-weighted-name-x" class="axis-marker-name axis-weighted-label"></text>
      <text id="axis-weighted-name-y" class="axis-marker-name axis-weighted-label"></text>
      <text id="axis-weighted-name-z" class="axis-marker-name axis-weighted-label"></text>
      <text id="axis-weighted-value-x" class="axis-marker-value axis-weighted-label"></text>
      <text id="axis-weighted-value-y" class="axis-marker-value axis-weighted-label"></text>
      <text id="axis-weighted-value-z" class="axis-marker-value axis-weighted-label"></text>
      <g id="hav-contribution-labels" class="contribution-labels" hidden>
        <text id="hav-label-x" class="contribution-label axis-x"></text>
        <text id="hav-label-y" class="contribution-label axis-y"></text>
        <text id="hav-label-z" class="contribution-label axis-z"></text>
      </g>
      <foreignObject x="-232" y="148" width="64" height="58">
        <div xmlns="http://www.w3.org/1999/xhtml" class="axis-editor-wrap axis-x">
          <div class="axis-editor"><button type="button" data-step-kind="awx" data-delta="-1" aria-label="Diminuer awx">−</button><input id="awx-value" inputmode="decimal" value="0.00" aria-label="Saisir awx" /><button type="button" data-step-kind="awx" data-delta="1" aria-label="Augmenter awx">+</button></div>
          <div id="awx-error" class="axis-feedback" role="alert"></div>
        </div>
      </foreignObject>
      <foreignObject x="-157" y="148" width="64" height="58">
        <div xmlns="http://www.w3.org/1999/xhtml" class="axis-editor-wrap axis-y">
          <div class="axis-editor"><button type="button" data-step-kind="awy" data-delta="-1" aria-label="Diminuer awy">−</button><input id="awy-value" inputmode="decimal" value="0.00" aria-label="Saisir awy" /><button type="button" data-step-kind="awy" data-delta="1" aria-label="Augmenter awy">+</button></div>
          <div id="awy-error" class="axis-feedback" role="alert"></div>
        </div>
      </foreignObject>
      <foreignObject x="-82" y="148" width="64" height="58">
        <div xmlns="http://www.w3.org/1999/xhtml" class="axis-editor-wrap axis-z">
          <div class="axis-editor"><button type="button" data-step-kind="awz" data-delta="-1" aria-label="Diminuer awz">−</button><input id="awz-value" inputmode="decimal" value="0.00" aria-label="Saisir awz" /><button type="button" data-step-kind="awz" data-delta="1" aria-label="Augmenter awz">+</button></div>
          <div id="awz-error" class="axis-feedback" role="alert"></div>
        </div>
      </foreignObject>
    </g>

    <g id="wbv-axis-guides" aria-hidden="true" hidden>
      <path id="wbv-guide-x" class="wbv-axis-guide axis-x" />
      <path id="wbv-guide-y" class="wbv-axis-guide axis-y" />
      <path id="wbv-guide-z" class="wbv-axis-guide axis-z" />
    </g>

    <g id="hav-contribution-guides" aria-hidden="true" hidden>
      <path id="hav-guide-x" class="hav-contribution-guide axis-x" />
      <path id="hav-guide-y" class="hav-contribution-guide axis-y" />
      <path id="hav-guide-z" class="hav-contribution-guide axis-z" />
    </g>

    <path id="threshold-line-limit" class="threshold-reference threshold-reference-limit" />
    <path id="threshold-line-action" class="threshold-reference threshold-reference-action" />
    <text id="threshold-label-limit" class="threshold-reference-label threshold-reference-limit"></text>
    <text id="threshold-label-action" class="threshold-reference-label threshold-reference-action"></text>
    <path id="relation-curve" class="relation-curve" />
    <circle id="threshold-marker-limit" class="threshold-reference-marker threshold-reference-limit" r="4.8" />
    <circle id="threshold-marker-action" class="threshold-reference-marker threshold-reference-action" r="4.5" />
    <circle id="threshold-endpoint-limit" class="threshold-endpoint-marker threshold-reference-limit" r="5.5" />
    <circle id="threshold-endpoint-action" class="threshold-endpoint-marker threshold-reference-action" r="5" />

    <circle id="aeq-handle" class="handle-visual" r="11" />
    <circle id="duration-handle" class="handle-visual" r="11" />
    <circle id="result-point" class="result-point" r="10" />
    <text id="aeq-branch-label" class="branch-symbol" text-anchor="end"><tspan id="aeq-branch-base">a</tspan><tspan id="aeq-branch-subscript" baseline-shift="sub" font-size="70%">eq</tspan><tspan baseline-shift="baseline" dx="5"> = </tspan><tspan id="aeq-branch-value" baseline-shift="baseline">2.00</tspan></text>
    <text id="duration-branch-label" class="branch-symbol" text-anchor="start">T = 02:00</text>

    <path id="aeq-hit" class="interaction-zone" data-input="aeq" />
    <path id="duration-hit" class="interaction-zone" data-input="duration" />
    <circle id="aeq-control" class="handle-control" data-input="aeq" r="23"
            role="slider" tabindex="0" aria-label="Accélération équivalente aₑq" />
    <circle id="duration-control" class="handle-control" data-input="duration" r="23"
            role="slider" tabindex="0" aria-label="Durée d’exposition T" />

    <g class="axis-titles">
      <text id="aeq-description" y="23" text-anchor="middle" class="axis-name">Accélération équivalente</text>
      <text id="aeq-title" y="52" text-anchor="middle" class="axis-symbol axis-equation"><tspan id="aeq-base">a</tspan><tspan id="aeq-subscript" baseline-shift="sub" font-size="62%">eq</tspan><tspan id="aeq-axes-formula-hav" baseline-shift="baseline" class="axis-formula aeq-axes-formula" hidden> = √(a<tspan baseline-shift="sub" font-size="72%">wx</tspan><tspan baseline-shift="baseline">² + a</tspan><tspan baseline-shift="sub" font-size="72%">wy</tspan><tspan baseline-shift="baseline">² + a</tspan><tspan baseline-shift="sub" font-size="72%">wz</tspan><tspan baseline-shift="baseline">²)</tspan></tspan><tspan id="aeq-axes-formula-wbv" baseline-shift="baseline" class="axis-formula aeq-axes-formula" hidden> = max(1.4 × a<tspan baseline-shift="sub" font-size="72%">wx</tspan><tspan baseline-shift="baseline"> ; 1.4 × a</tspan><tspan baseline-shift="sub" font-size="72%">wy</tspan><tspan baseline-shift="baseline"> ; a</tspan><tspan baseline-shift="sub" font-size="72%">wz</tspan><tspan baseline-shift="baseline">)</tspan></tspan><tspan id="aeq-irvd-formula" baseline-shift="baseline" class="axis-formula aeq-axes-formula" hidden> = √(aₓ² + aᵧ² + a<tspan baseline-shift="sub" font-size="72%">z</tspan><tspan baseline-shift="baseline">²)</tspan></tspan></text>
      <text id="aeq-unit" y="80" text-anchor="middle" class="axis-unit">m.s⁻²</text>
      <text id="duration-description" y="23" text-anchor="middle" class="axis-name">Durée effective d’exposition</text>
      <text id="duration-title" y="52" text-anchor="middle" class="axis-symbol">T</text>
      <text id="duration-unit" y="80" text-anchor="middle" class="axis-unit">hh:mm</text>
      <text id="a8-description" y="23" text-anchor="middle" class="axis-name">Dose vibratoire journalière</text>
      <text id="a8-title" y="52" text-anchor="middle" class="axis-symbol axis-equation"><tspan>A(8)</tspan><tspan id="a8-formula" baseline-shift="baseline" class="axis-formula"> = aₑq × √(T / 8)</tspan></text>
      <text id="a8-unit" y="80" text-anchor="middle" class="axis-unit">m.s⁻²</text>
    </g>

    <foreignObject id="aeq-editor" y="98" width="190" height="68">
      <div xmlns="http://www.w3.org/1999/xhtml" class="input-editor-wrap">
      <div class="input-editor">
        <button type="button" data-step-kind="aeq" data-delta="-1" aria-label="Diminuer l’accélération équivalente">−</button>
        <input id="aeq-value" inputmode="decimal" value="2.00" aria-label="Saisir l’accélération équivalente" />
        <button type="button" data-step-kind="aeq" data-delta="1" aria-label="Augmenter l’accélération équivalente">+</button>
      </div>
      <div id="aeq-error" class="input-feedback input-error" role="alert"></div>
      </div>
    </foreignObject>

    <foreignObject id="duration-editor" y="98" width="210" height="78">
      <div xmlns="http://www.w3.org/1999/xhtml" class="input-editor-wrap">
      <div class="input-editor">
        <button type="button" data-step-kind="duration" data-delta="-1" aria-label="Diminuer la durée d’exposition">−</button>
        <input id="duration-value" inputmode="text" value="02:00" aria-label="Saisir la durée effective d’exposition" />
        <button type="button" data-step-kind="duration" data-delta="1" aria-label="Augmenter la durée d’exposition">+</button>
      </div>
      <div id="duration-feedback" class="input-feedback" role="status"></div>
      </div>
    </foreignObject>

    <foreignObject id="result-card-fo" y="98" width="310" height="68">
      <div xmlns="http://www.w3.org/1999/xhtml" id="result-card" class="result-card" role="status" aria-live="polite">
        <div class="irvd-result-values">
          <strong id="result-value">1.00 m.s⁻²</strong>
          <strong id="result-value-secondary" hidden></strong>
        </div>
      </div>
    </foreignObject>
    <g id="irvd-secondary-results" class="irvd-secondary-results" hidden aria-live="polite">
      <text id="irvdl-value" text-anchor="middle"></text>
      <text id="irvd-action-duration" text-anchor="middle"></text>
      <text id="irvd-limit-duration" text-anchor="middle"></text>
    </g>
  </svg>
  <section id="risk-map" class="risk-map" aria-label="Carte interactive des zones réglementaires" hidden>
      <svg class="risk-map-svg" viewBox="0 0 900 430" role="img"
           aria-label="Carte des zones réglementaires selon l’accélération et la durée">
      <defs>
        <clipPath id="risk-map-clip"><rect x="72" y="42" width="798" height="328" /></clipPath>
      </defs>
      <g clip-path="url(#risk-map-clip)">
        <path id="risk-zone-red" class="risk-zone risk-zone-red" />
        <path id="risk-zone-orange" class="risk-zone risk-zone-orange" />
        <path id="risk-zone-green" class="risk-zone risk-zone-green" />
        <path id="risk-limit-line" class="risk-threshold risk-threshold-limit" />
        <path id="risk-action-line" class="risk-threshold risk-threshold-action" />
        <path id="risk-selected-iso" class="risk-selected-iso" />
        <line id="risk-tvla-line" class="risk-threshold-reference risk-threshold-reference-action" />
        <line id="risk-tvle-line" class="risk-threshold-reference risk-threshold-reference-limit" />
        <line id="risk-guide-x" class="risk-guide" />
        <line id="risk-guide-y" class="risk-guide" />
      </g>
      <g id="risk-grid" aria-hidden="true"></g>
      <line class="risk-axis" x1="72" y1="370" x2="870" y2="370" />
      <line class="risk-axis" x1="72" y1="42" x2="72" y2="370" />
      <circle id="risk-tvla-marker" class="risk-threshold-axis-marker risk-threshold-reference-action" r="5" />
      <circle id="risk-tvle-marker" class="risk-threshold-axis-marker risk-threshold-reference-limit" r="5.5" />
      <text id="risk-tvla-label" class="risk-threshold-axis-label risk-threshold-reference-action"></text>
      <text id="risk-tvle-label" class="risk-threshold-axis-label risk-threshold-reference-limit"></text>
      <text id="risk-x-title" x="471" y="414" text-anchor="middle" class="risk-axis-title"><tspan id="risk-x-base">a</tspan><tspan id="risk-x-subscript" baseline-shift="sub" font-size="70%">eq</tspan><tspan id="risk-x-unit"> (m.s⁻²)</tspan></text>
      <text x="20" y="206" text-anchor="middle" transform="rotate(-90 20 206)" class="risk-axis-title">T (hh:mm)</text>
      <g id="risk-zone-labels" aria-hidden="true"></g>
      <text id="risk-action-label" class="risk-curve-label risk-curve-label-action"></text>
      <text id="risk-limit-label" class="risk-curve-label risk-curve-label-limit"></text>
      <text id="risk-selected-iso-label" class="risk-selected-iso-label">A(8) = Cst</text>
      <text id="risk-aeq-value-label" class="risk-input-value-label"></text>
      <text id="risk-duration-value-label" class="risk-input-value-label"></text>
      <circle id="risk-point" class="risk-point" r="10" />
      <g id="risk-point-label" class="risk-point-label">
        <rect width="180" height="32" rx="7" />
        <text id="risk-point-a8" x="90" y="21" text-anchor="middle"></text>
        <text id="risk-point-irvdl" x="90" y="36" text-anchor="middle" hidden></text>
      </g>
      <circle id="risk-point-control" class="risk-point-control" data-input="risk" r="25"
              role="application" tabindex="0"
              aria-label="Déplacer le point accélération et durée" />
      </svg>
  </section>
  <div id="result-message" class="result-message level-green" role="status" aria-live="polite">
    <p id="result-message-primary">L'exposition est inférieure aux seuils réglementaires.</p>
    <p id="result-message-action">Aucune action corrective immédiate n’est nécessaire.</p>
  </div>
</section>
"""


NOMOGRAM_CSS = """
:host {
  color: var(--st-text-color, #1F2937);
  font-family: var(--st-font, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
}

* {
  box-sizing: border-box;
}

.nomogram-shell {
  position: relative;
  width: 100%;
  overflow: hidden;
  color: var(--st-text-color, #1F2937);
  background: color-mix(in srgb, var(--st-background-color, #FFFFFF) 70%, #F8FAFC 30%);
  border: 1px solid var(--st-border-color-light, #D8E1E8);
  border-radius: var(--st-base-radius, 12px);
  box-shadow: 0 4px 14px rgba(18, 53, 91, 0.06);
  padding: 12px 14px 5px;
}

.nomogram-header {
  text-align: center;
  margin: 0 0 2px;
}

.nomogram-header[hidden] {
  display: none;
}

.nomogram-header h2 {
  margin: 0;
  color: var(--st-heading-color, #12355B);
  font-family: var(--st-heading-font, var(--st-font, sans-serif));
  font-size: clamp(1.2rem, 2.1vw, 1.65rem);
  line-height: 1.25;
  font-weight: 680;
}

.nomogram-header p {
  margin: 5px 0 0;
  color: color-mix(in srgb, var(--st-text-color, #1F2937) 74%, transparent);
  font-size: 0.94rem;
}

.control-picker {
  position: relative;
  z-index: 31;
  width: 190px;
  height: 30px;
  margin: 0;
  color: #475569;
  font-size: 11px;
}

.advanced-settings {
  flex: 0 0 146px;
  width: 146px;
  margin-left: auto;
}

.control-picker summary {
  min-height: 30px;
  padding: 7px 10px;
  border: 1px solid #CBD5E1;
  border-radius: 8px;
  background: rgba(248, 250, 252, 0.96);
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
  font-weight: 700;
  cursor: pointer;
  list-style-position: inside;
}

.control-picker[open] summary {
  border-radius: 8px 8px 0 0;
}

.control-picker-menu {
  position: absolute;
  top: 100%;
  bottom: auto;
  left: 0;
  width: 100%;
  z-index: 32;
  display: grid;
  gap: 3px;
  padding: 5px;
  border: 1px solid #CBD5E1;
  border-top: 0;
  border-radius: 0 0 8px 8px;
  background: #FFFFFF;
  box-shadow: 0 8px 18px rgba(15, 23, 42, 0.16);
}

.control-picker-menu button {
  min-height: 30px;
  padding: 5px 8px;
  border: 1px solid transparent;
  border-radius: 6px;
  color: #64748B;
  background: transparent;
  font: inherit;
  font-weight: 680;
  text-align: left;
  cursor: pointer;
}

.control-picker-menu button[aria-checked="true"] {
  color: #1F2937;
  border-color: #CBD5E1;
  background: #F1F5F9;
}

.advanced-settings-menu {
  right: 0;
  left: auto;
  width: min(470px, calc(100vw - 42px));
  gap: 8px;
  padding: 9px;
}

.advanced-setting-row,
.advanced-setting-block {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.advanced-setting-block {
  align-items: flex-start;
  flex-direction: column;
}

.advanced-setting-row > span,
.advanced-setting-label {
  color: #334155;
  font-size: 11.5px;
  font-weight: 720;
}

.threshold-mode-options {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  width: 100%;
  gap: 4px;
}

.threshold-mode-options button,
.advanced-setting-row button {
  text-align: center;
  white-space: nowrap;
}

.paired-options { grid-template-columns: repeat(2, minmax(0, 1fr)); }

.advanced-actions {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  padding-top: 7px;
  border-top: 1px solid #E2E8F0;
}

.advanced-actions button {
  text-align: center;
  white-space: normal;
}

.advanced-action-status {
  min-height: 14px;
  color: #64748B;
  font-size: 10.5px;
  line-height: 1.25;
}

.control-picker summary:focus-visible,
.control-picker-menu button:focus-visible {
  outline: 2px solid #2563EB;
  outline-offset: 2px;
}

.axes-guidance {
  position: absolute;
  top: 48px;
  left: 14px;
  right: 14px;
  z-index: 8;
  color: #64748B;
  font-size: 11.5px;
  line-height: 1.2;
  text-align: center;
  pointer-events: none;
}

.axes-guidance[hidden] { display: none; }

.assessment-strip {
  min-height: 70px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  gap: 3px;
  padding: 4px 8px 2px;
  border-bottom: 1px solid #E2E8F0;
}

.assessment-choice {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 16px;
  width: 100%;
  max-width: 1020px;
  min-width: 0;
}

.assessment-options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 5px 20px;
  width: min(100%, 780px);
  padding: 3px;
  border: 0;
  background: transparent;
}

.assessment-guidance {
  grid-column: 1 / -1;
  color: #475569;
  font-size: 10.5px;
  font-weight: 720;
  letter-spacing: 0.01em;
}

.assessment-options[hidden],
.assessment-static[hidden],
#irvd-working-draft[hidden] {
  display: none !important;
}

.assessment-mode-pair {
  display: grid;
  grid-template-columns: minmax(148px, 1.05fr) minmax(112px, 0.85fr);
  align-items: stretch;
  gap: 4px;
  padding: 3px;
  border: 1px solid #D7E0E8;
  border-radius: 9px;
  background: #F8FAFC;
}

.assessment-mode-pair:has(button[aria-checked="true"]) {
  border-color: #94A3B8;
  background: #FFFFFF;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
}

.assessment-options button {
  min-height: 29px;
  padding: 5px 9px;
  border: 1px solid transparent;
  border-radius: 7px;
  color: #64748B;
  background: #F1F5F9;
  font: inherit;
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
}

.assessment-options button[aria-checked="true"] {
  color: #1F2937;
  border-color: #94A3B8;
  background: #FFFFFF;
  box-shadow: inset 0 -2px 0 #2563EB, 0 1px 2px rgba(15, 23, 42, 0.08);
  font-weight: 800;
}

.assessment-indicator {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  padding: 5px 7px;
  border-left: 1px solid #D7E0E8;
  color: #475569;
  font-size: 11.5px;
  font-weight: 760;
  line-height: 1.15;
  text-align: center;
  white-space: nowrap;
}

.assessment-indicator::before {
  content: "";
  flex: 0 0 auto;
  width: 8px;
  height: 8px;
  margin-right: 6px;
  border-radius: 50%;
  background: currentColor;
}

.assessment-indicator sub {
  font-size: 72%;
  line-height: 0;
  vertical-align: sub;
}

.assessment-irvd-metric.is-primary { color: currentColor; font-weight: 780; }
.assessment-irvd-metric.is-secondary { color: #6B7280; font-weight: 650; }

.assessment-options button:focus-visible {
  outline: 2px solid #2563EB;
  outline-offset: 1px;
}

.assessment-static {
  min-width: 178px;
  padding: 7px 12px;
  border: 1px solid #CBD5E1;
  border-radius: 8px;
  color: #334155;
  background: #F8FAFC;
  font-size: 12px;
  font-weight: 700;
  text-align: center;
}

.study-wbv .assessment-static {
  margin-right: auto;
  text-align: left;
}

.irvd-working-draft {
  min-height: 21px;
  margin: 0;
  color: #64748B;
  font-size: 10.5px;
  line-height: 1.25;
  opacity: 0;
}

.irvd-mode .irvd-working-draft { opacity: 1; }

.irvd-secondary-results {
  fill: #475569;
  font-size: 10.5px;
  font-weight: 600;
}

.irvd-secondary-results[hidden] { display: none; }

.irvd-mode .irvd-scale-titles {
  fill: #6B7280;
  font-size: 15px;
  font-weight: 700;
}

#irvdl-ticks[hidden],
#irvd-scale-titles[hidden] { display: none !important; }

.irvd-mode .irvdl-ticks .tick-label { fill: #6B7280; }
.irvd-mode .irvdl-ticks .tick-label,
.irvd-mode #a8-ticks .tick-label { font-size: 13px; }
.irvd-mode .irvdl-ticks .threshold-limit { fill: #C62828; }
.irvd-mode #a8-ticks .irvd-limit-equivalent { fill: #6B7280; }

.nomogram {
  display: block;
  width: 100%;
  height: auto;
  min-height: 0;
  margin: 8px auto 0;
  overflow: hidden;
}

.axis {
  stroke-linecap: round;
}

.axis-result {
  stroke: #111111;
  stroke-width: 2.6;
}

.parabolic-branch {
  fill: none;
  stroke: #607D8B;
  stroke-width: 3;
  stroke-linecap: round;
}

.measurement-axis {
  stroke: #94A3B8;
  stroke-width: 1.5;
}

.measurement-axis-active {
  stroke-width: 8;
  stroke-linecap: round;
  opacity: 0.38;
  pointer-events: none;
}

.axis-interaction-zone {
  stroke: transparent;
  stroke-width: 30;
  cursor: ns-resize;
  pointer-events: all;
  touch-action: none;
}

.axis-control {
  fill: rgba(37, 99, 235, 0.001);
  pointer-events: all;
  cursor: ns-resize;
  touch-action: none;
}

.axis-control:focus {
  outline: none;
}

.axis-control:focus-visible {
  stroke: #111827;
  stroke-width: 2;
}

.axis-handle {
  fill: #FFFFFF;
  stroke: #6B7280;
  stroke-width: 2.5;
  pointer-events: none;
}

.weighted-marker {
  fill: #64748B;
  stroke: #FFFFFF;
  stroke-width: 1.8;
  pointer-events: none;
}

.weighted-marker.is-dominant {
  fill: #374151;
  stroke: #FFFFFF;
  stroke-width: 2.4;
  filter: drop-shadow(0 0 2px rgba(75, 85, 99, 0.42));
}

.axis-x { color: #174EA6; }
.axis-y { color: #008C95; }
.axis-z { color: #9C27B0; }
.measurement-axis-active.axis-x { stroke: #174EA6; }
.measurement-axis-active.axis-y { stroke: #008C95; }
.measurement-axis-active.axis-z { stroke: #9C27B0; }

.nomogram-shell.study-wbv .measurement-axis-active {
  stroke-width: 7;
  opacity: 0.38;
}

.axis-measurement-title {
  fill: #111111;
  font-size: 15px;
  font-weight: 760;
}

.axis-measurement-unit {
  fill: #475569;
  font-size: 11.5px;
  font-weight: 620;
}

.dominant-axis-label {
  fill: #475569;
  font-size: 12.5px;
  font-weight: 760;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  pointer-events: none;
}

.axis-tick {
  stroke: #CBD5E1;
  stroke-width: 0.9;
}

.axis-tick-major {
  stroke: #94A3B8;
  stroke-width: 1.25;
}

.axis-tick-label {
  fill: #64748B;
  font-size: 8.5px;
  font-weight: 560;
}

.axis-marker-name,
.axis-marker-value {
  font-size: 13px;
  font-weight: 780;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  pointer-events: none;
}
.axis-marker-name.axis-x,
.axis-marker-value.axis-x { fill: #174EA6; }
.axis-marker-name.axis-y,
.axis-marker-value.axis-y { fill: #008C95; }
.axis-marker-name.axis-z,
.axis-marker-value.axis-z { fill: #9C27B0; }
.axis-weighted-label { fill: #4B5563; }

.axis-marker-percent {
  font-size: 10.5px;
  font-weight: 740;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  pointer-events: none;
}
.axis-marker-percent.axis-x { fill: #174EA6; }
.axis-marker-percent.axis-y { fill: #008C95; }
.axis-marker-percent.axis-z { fill: #9C27B0; }

.nomogram-shell.study-wbv .axis-marker-name,
.nomogram-shell.study-wbv .axis-marker-value,
.nomogram-shell.study-wbv .axis-marker-percent {
  fill: #4B5563;
}

.hav-contribution {
  fill: none;
  stroke-width: 8;
  stroke-linecap: butt;
  opacity: 0.38;
  pointer-events: none;
}
.hav-contribution.axis-x { stroke: #174EA6; }
.hav-contribution.axis-y { stroke: #008C95; }
.hav-contribution.axis-z { stroke: #9C27B0; }

.hav-contribution-guide,
.wbv-axis-guide {
  fill: none;
  stroke-width: 1.5;
  stroke-linecap: round;
  opacity: 0.24;
  pointer-events: none;
}
.hav-contribution-guide.axis-x,
.wbv-axis-guide.axis-x { stroke: #174EA6; }
.hav-contribution-guide.axis-y,
.wbv-axis-guide.axis-y { stroke: #008C95; }
.hav-contribution-guide.axis-z,
.wbv-axis-guide.axis-z { stroke: #9C27B0; }

.wbv-dominant-contribution {
  fill: none;
  stroke-width: 8;
  stroke-linecap: round;
  opacity: 0.38;
  pointer-events: none;
}

.contribution-label {
  font-size: 12.5px;
  font-weight: 760;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  pointer-events: none;
}
.contribution-label.axis-x { fill: #174EA6; }
.contribution-label.axis-y { fill: #008C95; }
.contribution-label.axis-z { fill: #9C27B0; }

#axes-panel[hidden],
#wbv-axis-guides[hidden],
.wbv-axis-guide[hidden],
#hav-contribution-guides[hidden],
#hav-contribution-zones[hidden],
#hav-contribution-labels[hidden],
.wbv-dominant-contribution[hidden],
.measurement-axis-active[hidden],
.weighted-marker[hidden],
.axis-handle[hidden] {
  display: none !important;
}

.axis-editor-wrap { width: 100%; }
.axis-editor {
  width: 100%;
  height: 34px;
  display: grid;
  grid-template-columns: 17px minmax(0, 1fr) 17px;
  align-items: center;
  border: 1px solid currentColor;
  border-radius: 7px;
  background: #FFFFFF;
  padding: 2px;
}
.axis-editor button {
  width: 17px;
  height: 26px;
  padding: 0;
  border: 0;
  border-radius: 4px;
  color: currentColor;
  background: #F8FAFC;
  font: inherit;
  font-size: 13px;
  font-weight: 760;
  cursor: pointer;
  touch-action: manipulation;
}
.axis-editor input {
  width: 100%;
  min-width: 0;
  border: 0;
  outline: 0;
  color: #1F2937;
  background: transparent;
  font: inherit;
  font-size: 11.5px;
  font-weight: 760;
  text-align: center;
}
.axis-editor input:focus-visible { box-shadow: inset 0 -2px 0 currentColor; }
.axis-feedback {
  min-height: 28px;
  margin-top: 2px;
  color: #B42318;
  font-size: 8.5px;
  line-height: 1.05;
  text-align: center;
}

.nomogram-shell.axes-mode .input-editor button[data-step-kind="aeq"] { display: none; }
.nomogram-shell.axes-mode #aeq-editor .input-editor { grid-template-columns: 1fr; }
.nomogram-shell.axes-mode #aeq-value {
  color: #475569;
  background: #F8FAFC;
  cursor: default;
}

.branch-symbol {
  fill: #111111;
  font-size: 18px;
  font-weight: 760;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 4px;
  stroke-linejoin: round;
  pointer-events: none;
  user-select: none;
}

.axis-symbol {
  fill: var(--st-heading-color, #12355B);
  font-size: 22px;
  font-weight: 720;
}

.axis-unit {
  fill: var(--st-text-color, #1F2937);
  font-size: 14px;
  font-weight: 520;
}

.axis-name {
  fill: color-mix(in srgb, var(--st-text-color, #1F2937) 76%, transparent);
  font-size: 12px;
  font-weight: 650;
}

.axis-formula {
  fill: #111111;
  font-size: 13px;
  font-weight: 600;
}

.axis-equation {
  white-space: nowrap;
}

.aeq-axes-formula {
  font-size: 12.5px;
  font-weight: 620;
}

.aeq-axes-formula[hidden] {
  display: none !important;
}

#a8-description {
  font-size: 15px;
  font-weight: 740;
}

#a8-title {
  font-size: 30px;
  font-weight: 800;
}

#a8-formula {
  font-size: 15.5px;
  font-weight: 650;
}

.a8-threshold-name {
  font-size: 11.5px;
  font-weight: 780;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  stroke-linejoin: round;
  pointer-events: none;
}
.a8-threshold-name-action { fill: #B45309; }
.a8-threshold-name-limit { fill: #B91C1C; }

.tick-minor {
  stroke: var(--st-border-color, #CBD5E1);
  stroke-width: 1;
}

.tick-major {
  stroke: #78909C;
  stroke-width: 1.35;
}

.tick-a8 {
  stroke: #CBD5E1;
  stroke-width: 1.05;
}

.tick-threshold-action {
  stroke: #FFBD17;
  stroke-width: 3.6;
}

.tick-threshold-limit {
  stroke: #F5222D;
  stroke-width: 3.6;
}

.tick-label {
  fill: var(--st-text-color, #1F2937);
  font-size: 12px;
  font-weight: 520;
}

.tick-label.a8-label {
  fill: #94A3B8;
  font-size: 11.5px;
  font-weight: 500;
}

.tick-label.threshold-action {
  fill: #B45309;
  font-size: 13px;
  font-weight: 800;
}

.tick-label.threshold-limit {
  fill: #B91C1C;
  font-size: 13px;
  font-weight: 800;
}

.band {
  width: 18px;
  opacity: 1;
}

.band-green { fill: #09B45B; }
.band-orange { fill: #FFBD17; }
.band-red { fill: #F5222D; }

.relation-curve {
  fill: none;
  stroke-width: 4;
  stroke-linecap: round;
  stroke-linejoin: round;
  pointer-events: none;
  filter: drop-shadow(0 1px 1px rgba(15, 23, 42, 0.15));
}

.threshold-reference {
  fill: none;
  stroke-width: 2.2;
  pointer-events: none;
}
path.threshold-reference-action { stroke: #E66A00; stroke-dasharray: 5 6; opacity: 0.55; }
path.threshold-reference-limit { stroke: #F5222D; stroke-dasharray: 11 7; opacity: 0.50; }
.threshold-reference-label {
  font-size: 12px;
  font-weight: 760;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  stroke-linejoin: round;
}
.threshold-reference-label.threshold-reference-action { fill: #B45309; opacity: 0.84; }
.threshold-reference-label.threshold-reference-limit { fill: #B91C1C; opacity: 0.82; }
.threshold-reference-marker {
  stroke: #FFFFFF;
  stroke-width: 1.8;
  opacity: 0.72;
  pointer-events: none;
}
.threshold-endpoint-marker {
  stroke: #FFFFFF;
  stroke-width: 2;
  opacity: 0.68;
  pointer-events: none;
}
.threshold-reference-marker.threshold-reference-action,
.threshold-endpoint-marker.threshold-reference-action { fill: #E66A00; }
.threshold-reference-marker.threshold-reference-limit,
.threshold-endpoint-marker.threshold-reference-limit { fill: #F5222D; }

.result-point {
  stroke: white;
  stroke-width: 3.2;
  pointer-events: none;
  filter: drop-shadow(0 1px 2px rgba(15, 23, 42, 0.32));
}

.handle-visual {
  fill: #FFFFFF;
  stroke: #607D8B;
  stroke-width: 4;
  pointer-events: none;
  filter: drop-shadow(0 2px 3px rgba(18, 53, 91, 0.2));
}

.handle-control,
.interaction-zone,
.risk-point-control {
  fill: rgba(37, 99, 235, 0.001);
  pointer-events: all;
  touch-action: none;
}

.handle-control,
.interaction-zone { cursor: ns-resize; }

.risk-point-control { cursor: move; }

.interaction-zone {
  stroke: transparent;
  stroke-width: 46;
  stroke-linecap: round;
}

.handle-control:focus,
.risk-point-control:focus {
  outline: none;
}

.handle-control:focus-visible,
.risk-point-control:focus-visible {
  fill: rgba(23, 107, 135, 0.13);
  stroke: #12355B;
  stroke-width: 2.5;
}

.input-editor {
  width: 100%;
  height: 40px;
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 34px;
  align-items: center;
  gap: 4px;
  color: #12355B;
  background: var(--st-background-color, #FFFFFF);
  border: 1px solid color-mix(in srgb, #176B87 36%, var(--st-border-color, #CBD5E1));
  border-radius: 9px;
  box-shadow: 0 2px 7px rgba(18, 53, 91, 0.10);
  padding: 3px;
  font-size: 13px;
  font-weight: 700;
  white-space: nowrap;
}

.input-editor input {
  width: 100%;
  min-width: 0;
  border: 0;
  outline: 0;
  color: #12355B;
  background: transparent;
  font: inherit;
  text-align: center;
  padding: 0 2px;
}

.input-editor input:focus-visible {
  border-radius: 4px;
  box-shadow: 0 0 0 2px rgba(23, 107, 135, 0.28);
}

.input-editor-wrap { width: 100%; }
.input-feedback {
  min-height: 17px;
  margin-top: 2px;
  color: #64748B;
  font-size: 10.5px;
  line-height: 1.15;
  text-align: center;
}
.input-error { color: #B42318; }

.input-editor button {
  width: 32px;
  height: 32px;
  display: inline-grid;
  place-items: center;
  border: 0;
  border-radius: 7px;
  color: #176B87;
  background: color-mix(in srgb, var(--st-secondary-background-color, #EEF4F7) 82%, white 18%);
  font: inherit;
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
  touch-action: manipulation;
}

.input-editor button:hover {
  background: color-mix(in srgb, #176B87 14%, white);
}

.input-editor button:focus-visible {
  outline: 2px solid #176B87;
  outline-offset: 1px;
}

.result-card {
  width: 100%;
  height: 64px;
  display: flex;
  justify-content: center;
  align-items: center;
  color: var(--st-text-color, #1F2937);
  background: #FFFFFF;
  border: 2px solid currentColor;
  border-radius: 11px;
  box-shadow: 0 5px 14px rgba(18, 53, 91, 0.12);
  padding: 6px 13px;
}

.result-card strong {
  display: block;
  width: 100%;
  color: currentColor;
  font-size: 28px;
  line-height: 1.08;
  text-align: center;
}

.irvd-result-values { width: 100%; }
.result-card [hidden] { display: none !important; }

.nomogram-shell:not(.irvd-mode) .irvd-result-values {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  text-align: center;
}

.nomogram-shell:not(.irvd-mode) .irvd-result-values strong {
  width: 100%;
  text-align: center;
}

.irvd-mode .irvd-result-values {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: center;
  gap: 12px;
}
.irvd-mode .irvd-result-values [hidden] { display: none !important; }

.irvd-mode .irvd-result-values strong {
  display: block;
  font-size: 20px;
  font-weight: 700;
  line-height: 1.05;
  white-space: nowrap;
}

.irvd-mode .irvd-result-values strong .irvd-metric-name {
  display: block;
  margin-bottom: 3px;
  font-size: 13px;
  font-weight: 650;
  letter-spacing: 0.01em;
}

.irvd-mode .irvd-result-values strong .irvd-metric-value {
  display: block;
  font-size: 20px;
  font-weight: 760;
}

.irvd-mode .irvd-result-values strong.is-primary {
  color: currentColor;
}

.irvd-mode .irvd-result-values strong.is-secondary {
  color: #6B7280;
}

.level-green { color: #09B45B; background: #F4FAF4; }
.level-orange { color: #FFBD17; background: #FFF8F1; }
.level-red { color: #F5222D; background: #FFF5F5; }

.result-message {
  width: min(100%, 780px);
  height: 98px;
  margin: 9px auto 6px;
  padding: 10px 14px 10px 17px;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  box-sizing: border-box;
  color: var(--st-text-color, #1F2937);
  border: 1px solid #09B45B;
  border-left-width: 5px;
  background: color-mix(in srgb, #09B45B 9%, white);
  border-radius: 7px;
}

.result-message p {
  margin: 0;
  color: var(--st-text-color, #1F2937);
  font-size: 15.5px;
  line-height: 1.38;
}

.result-message p:first-child {
  font-size: 16px;
  font-weight: 720;
}

.result-message p + p {
  margin-top: 4px;
}

.result-message.level-green {
  border-color: #09B45B;
  background: color-mix(in srgb, #09B45B 9%, white);
}
.result-message.level-orange {
  border-color: #FFBD17;
  background: color-mix(in srgb, #FFBD17 12%, white);
}
.result-message.level-red {
  border-color: #F5222D;
  background: color-mix(in srgb, #F5222D 9%, white);
}

.result-message.level-neutral {
  color: #475569;
  border-color: #94A3B8;
  background: #F8FAFC;
}

@media (max-width: 820px) {
  .assessment-strip {
    min-height: 92px;
  }
  .assessment-choice { flex-wrap: wrap; gap: 8px; }
  .assessment-options { grid-template-columns: 1fr; width: min(100%, 430px); gap: 8px; }
}

.risk-map {
  width: min(92%, 1080px);
  margin: 3px auto 7px;
  padding: 0 5px;
}

.risk-map[hidden] { display: none !important; }

.risk-map-svg {
  display: block;
  width: 100%;
  height: auto;
  margin: 0 auto;
  overflow: visible;
}

.risk-zone { opacity: 1; }
.risk-zone-green { fill: #09B45B; }
.risk-zone-orange { fill: #FFBD17; }
.risk-zone-red { fill: #F5222D; }

.risk-threshold {
  fill: none;
  stroke: #111111;
  stroke-width: 1.8;
}
.risk-curve-label {
  font-size: 12px;
  font-weight: 760;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  stroke-linejoin: round;
}
.risk-curve-label-action,
.risk-curve-label-limit { fill: #4B5563; }

.risk-selected-iso {
  fill: none;
  stroke: #6B7280;
  stroke-width: 2.2;
  stroke-dasharray: 5 5;
}
.risk-selected-iso-label {
  fill: #6B7280;
  font-size: 12px;
  font-weight: 720;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  pointer-events: none;
}

#risk-point-irvdl[hidden] { display: none !important; }

.risk-axis { stroke: #4B5563; stroke-width: 1.2; }
.risk-grid-line { stroke: #4B5563; stroke-width: 0.45; opacity: 0.22; }
.risk-grid-label { fill: #5F6670; font-size: 12px; }
.risk-axis-title { fill: #4B5563; font-size: 14px; font-weight: 400; }
.risk-zone-label { fill: #111111; font-size: 17px; font-weight: 720; paint-order: stroke; stroke: white; stroke-width: 2px; }
.risk-green-label,
.risk-orange-label,
.risk-red-label { fill: #111111; }
.risk-guide { stroke: #51606F; stroke-width: 1.2; stroke-dasharray: 3 3; opacity: 0.70; }
.risk-threshold-reference {
  fill: none;
  stroke-width: 2.2;
  pointer-events: none;
}
line.risk-threshold-reference-action { stroke: #E66A00; stroke-dasharray: 5 6; opacity: 0.55; }
line.risk-threshold-reference-limit { stroke: #F5222D; stroke-dasharray: 11 7; opacity: 0.50; }
.risk-threshold-axis-marker { stroke: #FFFFFF; stroke-width: 1.8; pointer-events: none; opacity: 0.72; }
circle.risk-threshold-reference-action { fill: #E66A00; }
circle.risk-threshold-reference-limit { fill: #F5222D; }
.risk-threshold-axis-label {
  font-size: 12px;
  font-weight: 760;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  pointer-events: none;
}
text.risk-threshold-reference-action { fill: #B45309; opacity: 0.84; }
text.risk-threshold-reference-limit { fill: #B91C1C; opacity: 0.82; }
.risk-input-value-label {
  fill: #111111;
  font-size: 12px;
  font-weight: 760;
  paint-order: stroke;
  stroke: #FFFFFF;
  stroke-width: 3px;
  pointer-events: none;
}
.risk-point { fill: #244A86; stroke: white; stroke-width: 3.2; filter: drop-shadow(0 2px 3px rgba(15, 23, 42, 0.24)); }
.risk-point-control { stroke: transparent; stroke-width: 2.5; }
.risk-point-label rect { fill: white; stroke: #244A86; stroke-width: 1.5; }
.risk-point-label text { fill: #1F2D3D; font-size: 12px; font-weight: 720; }

@media (max-width: 760px) {
  .nomogram-shell { padding: 9px 6px 3px; }
  .nomogram { min-height: 0; }
  .tick-label { font-size: 11px; }
  .result-message { height: 126px; }
  .control-picker { width: min(190px, 46vw); }
  .advanced-settings { width: min(146px, 40vw); }
  .threshold-mode-options { max-width: 100%; }
  .threshold-mode-options button { white-space: normal; }
  .advanced-actions { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .risk-map { margin-inline: 0; padding-inline: 2px; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    scroll-behavior: auto !important;
    transition-duration: 0.001ms !important;
    animation-duration: 0.001ms !important;
  }
}
"""


NOMOGRAM_JS = """
export default function (component) {
  const { data, parentElement, setStateValue } = component
  const root = parentElement.querySelector(".nomogram-shell")
  const svg = parentElement.querySelector("svg.nomogram")
  const riskSvg = parentElement.querySelector("svg.risk-map-svg")
  if (!root || !svg || !riskSvg || !data) return

  const q = selector => parentElement.querySelector(selector)
  const qa = selector => Array.from(parentElement.querySelectorAll(selector))
  const ns = "http://www.w3.org/2000/svg"
  const geom = data.geometry
  const limits = data.limits
  const thresholds = data.thresholds
  const irvd = data.irvd
  const studyType = data.study_type
  const accelerationSymbol = data.acceleration_symbol
  const xAeq = geom.parabolic_left_label_x
  const xT = geom.parabolic_right_label_x
  const xA8 = geom.parabolic_center_x
  const yTop = geom.y_top
  const yBottom = geom.y_bottom
  const axisPositions = {
    awx: -200, awy: -125, awz: -50,
    irvd_ax: -200, irvd_ay: -125, irvd_az: -50,
  }
  const axisLetters = {
    awx: "X", awy: "Y", awz: "Z",
    irvd_ax: "X", irvd_ay: "Y", irvd_az: "Z",
  }
  const axisColors = {
    awx: "#174EA6", awy: "#008C95", awz: "#9C27B0",
    irvd_ax: "#174EA6", irvd_ay: "#008C95", irvd_az: "#9C27B0",
  }
  const a8AxisKeys = ["awx", "awy", "awz"]
  const irvdAxisKeys = ["irvd_ax", "irvd_ay", "irvd_az"]
  const activeAssessmentMode = () => studyType === "HAV" && selection?.assessment_mode === "irvd" ? "irvd" : "a8"
  const isIrvd = () => activeAssessmentMode() === "irvd"
  const activeAxisKeys = () => isIrvd() ? irvdAxisKeys : a8AxisKeys
  const axisDomKey = key => `aw${axisLetters[key].toLowerCase()}`
  const effectiveAxesMode = () => isIrvd()
    ? selection.irvd_input_mode === "axes"
    : selection.input_mode === "axes"

  function setAxisSymbolLabel(element, key, prefix = "", suffix = "") {
    if (!element) return
    const subscript = document.createElementNS("http://www.w3.org/2000/svg", "tspan")
    subscript.setAttribute("baseline-shift", "sub")
    subscript.setAttribute("font-size", "72%")
    subscript.textContent = isIrvd() ? axisLetters[key].toLowerCase() : key.slice(1)
    element.replaceChildren(
      document.createTextNode(`${prefix}a`),
      subscript,
      document.createTextNode(suffix),
    )
  }

  const header = q(".nomogram-header")
  if (header) header.hidden = !data.show_header
  root.setAttribute("aria-label", `Nomogramme A(8) ${studyType}`)
  root.classList.toggle("study-hav", studyType === "HAV")
  root.classList.toggle("study-wbv", studyType === "WBV")
  svg.setAttribute(
    "aria-label",
    `Nomogramme interactif ${studyType} d’exposition quotidienne A(8)`,
  )
  const accelerationSubscript = q("#aeq-subscript")
  if (accelerationSubscript) accelerationSubscript.textContent = studyType === "HAV" ? "hv" : "eq"
  const branchSubscript = q("#aeq-branch-subscript")
  if (branchSubscript) branchSubscript.textContent = studyType === "HAV" ? "hv" : "eq"
  const accelerationDescription = q("#aeq-description")
  if (accelerationDescription) {
    accelerationDescription.textContent = "Accélération équivalente"
  }
  const accelerationControl = q("#aeq-control")
  if (accelerationControl) {
    accelerationControl.setAttribute(
      "aria-label",
      `Accélération équivalente ${accelerationSymbol}`,
    )
  }
  const riskXSubscript = q("#risk-x-subscript")
  if (riskXSubscript) riskXSubscript.textContent = studyType === "HAV" ? "hv" : "eq"
  const resultFormula = q("#a8-formula")
  if (resultFormula) resultFormula.textContent = `= ${accelerationSymbol} × √(T / 8)`

  const clamp = (value, minimum, maximum) => Math.min(maximum, Math.max(minimum, value))
  const formatNumber = (value, decimals = 2) => value.toFixed(decimals)
  const formatAcceleration = value => `${formatNumber(value, 2)} m.s⁻²`
  const formatDuration = minutes => {
    const hours = Math.floor(minutes / 60)
    const remaining = minutes % 60
    return `${String(hours).padStart(2, "0")}:${String(remaining).padStart(2, "0")}`
  }
  const formatTickDuration = minutes => `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`
  const levelFor = value => value < thresholds.action ? "green" : value < thresholds.limit ? "orange" : "red"
  const levelText = level => data.level_texts[level]
  const LEVEL_COLORS = {green: "#09B45B", orange: "#FFBD17", red: "#F5222D"}

  const validMode = value => ["equivalent", "axes"].includes(value) ? value : "equivalent"
  const validIrvdMode = value => ["direct", "axes"].includes(value) ? value : "direct"
  const validAssessment = value => studyType === "HAV" && value === "irvd" ? "irvd" : "a8"
  const normalizedSelection = source => {
    const base = source || {}
    const legacyIrvdAxes = [base.irvd_ax, base.irvd_ay, base.irvd_az]
      .some(value => Number(value) > 0)
    return {
      input_mode: validMode(base.input_mode),
      assessment_mode: validAssessment(base.assessment_mode),
      aeq: Math.max(0, Number(base.aeq) || 0),
      equivalent_aeq: Math.max(limits.aeq_min, Number(base.equivalent_aeq ?? base.aeq) || limits.aeq_min),
      awx: Math.max(0, Number(base.awx) || 0),
      awy: Math.max(0, Number(base.awy) || 0),
      awz: Math.max(0, Number(base.awz) || 0),
      irvd_input_mode: base.irvd_input_mode == null
        ? (legacyIrvdAxes ? "axes" : "direct")
        : validIrvdMode(base.irvd_input_mode),
      irvd_a_direct: clamp(
        Number(base.irvd_a_direct) || 2,
        irvd.acceleration_min,
        irvd.resultant_acceleration_max,
      ),
      irvd_ax: clamp(Number(base.irvd_ax) || 0, 0, irvd.component_acceleration_max),
      irvd_ay: clamp(Number(base.irvd_ay) || 0, 0, irvd.component_acceleration_max),
      irvd_az: clamp(Number(base.irvd_az) || 0, 0, irvd.component_acceleration_max),
      duration_minutes: clamp(Math.round(Number(base.duration_minutes) || limits.duration_min), limits.duration_min, limits.duration_max),
      dominant_axes: Array.isArray(base.dominant_axes) ? [...base.dominant_axes] : [],
    }
  }

  const irvdActionDuration = acceleration =>
    5.688 * Math.exp(-0.7641 * acceleration) + 2.669 * Math.exp(-0.01329 * acceleration)
  const irvdLimitDuration = acceleration =>
    4.675 * Math.exp(-0.2205 * acceleration) + 3.187 * Math.exp(-0.007438 * acceleration)
  const irvdMetrics = values => {
    const acceleration = values.irvd_input_mode === "axes"
      ? Math.hypot(values.irvd_ax, values.irvd_ay, values.irvd_az)
      : values.irvd_a_direct
    const hours = values.duration_minutes / 60
    const ta = irvdActionDuration(acceleration)
    const tl = irvdLimitDuration(acceleration)
    const irvda = hours / ta
    const irvdl = hours / tl
    const valid = acceleration >= irvd.acceleration_min && acceleration <= irvd.resultant_acceleration_max
    const level = !valid ? "neutral" : irvdl >= 1 ? "red" : irvda >= 1 ? "orange" : "green"
    return {acceleration, ta, tl, irvda, irvdl, limitThreshold: tl / ta, valid, level}
  }
  const a8Acceleration = values => {
    if (values.input_mode !== "axes") return values.equivalent_aeq
    return studyType === "HAV"
      ? Math.hypot(values.awx, values.awy, values.awz)
      : Math.max(1.4 * values.awx, 1.4 * values.awy, values.awz)
  }

  const currentGeom = () => isIrvd()
    ? {...geom, ...irvd.geometry, parabolic_q: irvd.geometry.exponent,
       parabolic_k: irvd.geometry.k,
       parabolic_scale_x: irvd.geometry.scale_x,
       parabolic_scale_y: irvd.geometry.scale_y,
       parabolic_max_abscissa: irvd.geometry.max_abscissa,
       parabolic_min_left_abscissa: irvd.geometry.min_left_abscissa,
       parabolic_min_right_abscissa: irvd.geometry.min_right_abscissa}
    : geom

  const selectionFromIndices = (aeqIdx, durationIdx) => ({
    aeq: aeqIdx / 10,
    duration_minutes: durationIdx * limits.duration_step,
  })

  const parabolaToSvg = point => ({
    x: currentGeom().parabolic_center_x
      + (currentGeom().parabolic_scale_x ?? currentGeom().parabolic_scale) * point.x,
    y: yBottom
      - (currentGeom().parabolic_scale_y ?? currentGeom().parabolic_scale) * point.y,
  })
  const parabolicAeqPoint = value => {
    const active = currentGeom()
    const u = isIrvd()
      ? active.parabolic_k * Math.pow(1 / irvdActionDuration(value), active.parabolic_q)
      : active.parabolic_k * Math.pow(value, active.parabolic_q)
    return parabolaToSvg({x: -u, y: u * u})
  }
  const parabolicDurationPoint = minutes => {
    const active = currentGeom()
    const v = isIrvd()
      ? Math.pow(active.parabolic_k, -1) * Math.pow(minutes / 60, active.parabolic_q)
      : Math.pow(active.parabolic_k, -1) *
        Math.pow(minutes / data.reference_duration_minutes, active.parabolic_q / 2)
    return parabolaToSvg({x: v, y: v * v})
  }
  const parabolicA8Point = value => parabolaToSvg({
    x: 0,
    y: Math.pow(value, currentGeom().parabolic_q),
  })
  const axisPoint = value => {
    if (!isIrvd()) return {x: 0, y: value <= 0 ? yBottom : parabolicAeqPoint(value).y}
    const minimumPoint = parabolicAeqPoint(irvd.acceleration_min)
    if (value <= 0) return {x: 0, y: yBottom}
    if (value < irvd.acceleration_min) {
      const ratio = value / irvd.acceleration_min
      return {x: 0, y: yBottom + ratio * (minimumPoint.y - yBottom)}
    }
    return {x: 0, y: parabolicAeqPoint(value).y}
  }
  const wbvWeighted = values => ({
    awx: 1.4 * values.awx,
    awy: 1.4 * values.awy,
    awz: values.awz,
  })
  const roundedHundredth = value => Math.floor(value * 100 + 0.5 + 1e-12) / 100
  const axesCalculation = values => {
    const keys = activeAxisKeys()
    if (studyType === "HAV") {
      const equivalent = Math.hypot(...keys.map(key => values[key]))
      const denominator = equivalent * equivalent
      const fractions = denominator > 0
        ? keys.map(key => values[key] * values[key] / denominator)
        : [0, 0, 0]
      const scaled = fractions.map(value => value * 1000)
      const tenths = scaled.map(value => Math.floor(value + 1e-12))
      let missing = 1000 - tenths.reduce((total, value) => total + value, 0)
      const order = [0, 1, 2].sort((left, right) =>
        (scaled[right] - tenths[right]) - (scaled[left] - tenths[left]) || left - right,
      )
      order.slice(0, Math.max(0, missing)).forEach(index => { tenths[index] += 1 })
      return {
        equivalent,
        weighted: Object.fromEntries(keys.map(key => [key, values[key]])),
        dominant: [],
        fractions,
        percent: tenths.map(value => value / 10),
      }
    }
    const weighted = wbvWeighted(values)
    const equivalent = Math.max(weighted.awx, weighted.awy, weighted.awz)
    const roundedMaximum = roundedHundredth(equivalent)
    const dominant = a8AxisKeys.filter(key => roundedHundredth(weighted[key]) === roundedMaximum)
    return {equivalent, weighted, dominant, fractions: [0, 0, 0], percent: [0, 0, 0]}
  }

  const axisMaximumFor = (key, values = selection) => {
    if (isIrvd()) {
      const otherSquareSum = irvdAxisKeys
        .filter(otherKey => otherKey !== key)
        .reduce((sum, otherKey) => sum + values[otherKey] * values[otherKey], 0)
      return Math.min(
        irvd.component_acceleration_max,
        Math.sqrt(Math.max(0, irvd.resultant_acceleration_max ** 2 - otherSquareSum)),
      )
    }
    if (studyType === "WBV") {
      const factor = key === "awz" ? 1.0 : 1.4
      return limits.aeq_max / factor
    }
    const otherSquareSum = a8AxisKeys
      .filter(otherKey => otherKey !== key)
      .reduce((sum, otherKey) => sum + values[otherKey] * values[otherKey], 0)
    return Math.sqrt(Math.max(0, limits.aeq_max * limits.aeq_max - otherSquareSum))
  }

  const selectionWithinFixedScale = values => {
    const next = {
      ...values,
      aeq: Math.min(values.aeq, limits.aeq_max),
      equivalent_aeq: Math.min(values.equivalent_aeq, limits.aeq_max),
    }
    if (values.assessment_mode === "irvd") {
      next.irvd_a_direct = clamp(
        next.irvd_a_direct,
        irvd.acceleration_min,
        irvd.resultant_acceleration_max,
      )
      irvdAxisKeys.forEach(key => {
        next[key] = clamp(next[key], 0, irvd.component_acceleration_max)
      })
      const irvdResultant = Math.hypot(next.irvd_ax, next.irvd_ay, next.irvd_az)
      if (irvdResultant > irvd.resultant_acceleration_max) {
        const ratio = irvd.resultant_acceleration_max / irvdResultant
        irvdAxisKeys.forEach(key => {
          next[key] = Math.floor(next[key] * ratio * 10 + 1e-12) / 10
        })
      }
    }
    if (studyType === "WBV") {
      next.awx = Math.min(next.awx, limits.aeq_max / 1.4)
      next.awy = Math.min(next.awy, limits.aeq_max / 1.4)
      next.awz = Math.min(next.awz, limits.aeq_max)
      return next
    }
    const equivalent = Math.hypot(next.awx, next.awy, next.awz)
    if (equivalent > limits.aeq_max && equivalent > 0) {
      const ratio = limits.aeq_max / equivalent
      next.awx *= ratio
      next.awy *= ratio
      next.awz *= ratio
    }
    return next
  }

  function applyAxesCalculation() {
    if (!effectiveAxesMode()) return axesCalculation(selection)
    const calculation = axesCalculation(selection)
    selection = {
      ...selection,
      aeq: isIrvd() ? selection.aeq : calculation.equivalent,
      dominant_axes: calculation.dominant.map(key => axisLetters[key]),
    }
    return calculation
  }
  const pythonSelection = normalizedSelection(data.selection)
  let restoredSelection = null
  try {
    const stored = JSON.parse(window.sessionStorage.getItem(data.storage_key) || "null")
    if (stored && Number.isFinite(stored.aeq) && Number.isFinite(stored.duration_minutes)) {
      restoredSelection = normalizedSelection(stored)
    }
  } catch (_error) {
    restoredSelection = null
  }
  let selection = restoredSelection || pythonSelection
  let restoredInputMode = false
  try {
    const storedInputMode = window.sessionStorage.getItem(data.input_mode_storage_key)
    if (["equivalent", "axes"].includes(storedInputMode)) {
      selection = {...selection, input_mode: storedInputMode}
      restoredInputMode = storedInputMode !== pythonSelection.input_mode
    }
  } catch (_error) {
    // Le mode Python reste la référence si le stockage local est indisponible.
  }
  try {
    const storedIrvdInputMode = window.sessionStorage.getItem(data.irvd_input_mode_storage_key)
    if (["direct", "axes"].includes(storedIrvdInputMode)) {
      selection = {...selection, irvd_input_mode: storedIrvdInputMode}
      restoredInputMode = restoredInputMode
        || storedIrvdInputMode !== pythonSelection.irvd_input_mode
    }
  } catch (_error) {
    // Le mode IRVD fourni par Python reste la référence.
  }
  try {
    const storedAssessment = window.sessionStorage.getItem(data.assessment_mode_storage_key)
    if (studyType === "HAV" && ["a8", "irvd"].includes(storedAssessment)) {
      selection = {...selection, assessment_mode: storedAssessment}
    }
  } catch (_error) {
    // Le profil fourni par Python reste la référence.
  }
  selection = selectionWithinFixedScale(selection)
  let lastCommitted = { ...pythonSelection }
  let activePointer = null
  let scrollRestoreFrame = null
  const thresholdModeStorageKey = `${data.storage_key}:threshold-reference-mode-v2`
  const riskMapStorageKey = `${data.storage_key}:risk-map-visible-v1`
  let thresholdReferenceMode = "none"
  let riskMapVisible = false
  try {
    const storedMode = window.sessionStorage.getItem(thresholdModeStorageKey)
    thresholdReferenceMode = ["acceleration", "none", "duration"].includes(storedMode)
      ? storedMode : "none"
  } catch (_error) {
    thresholdReferenceMode = "none"
  }
  try {
    riskMapVisible = window.sessionStorage.getItem(riskMapStorageKey) === "true"
  } catch (_error) {
    riskMapVisible = false
  }
  let buttonTimer = null
  let pointerFrame = null
  let pendingPointerEvent = null
  let resultTickKey = null
  let riskMapGeometryKey = null
  let axesTransientMessage = ""
  const editorDirty = {
    aeq: false, duration: false, awx: false, awy: false, awz: false,
    irvd_ax: false, irvd_ay: false, irvd_az: false,
  }
  const keyboardDirty = {
    aeq: false, duration: false, risk: false, awx: false, awy: false, awz: false,
    irvd_ax: false, irvd_ay: false, irvd_az: false,
  }
  const cleanups = []

  function listen(target, eventName, handler, options) {
    if (!target) return
    target.addEventListener(eventName, handler, options)
    cleanups.push(() => target.removeEventListener(eventName, handler, options))
  }

  function svgElement(tag, attributes = {}, text = null) {
    const element = document.createElementNS(ns, tag)
    Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, String(value)))
    if (text !== null) element.textContent = text
    return element
  }

  function setSvgIrvdLabel(element, index, suffix = "") {
    if (!element) return
    const base = svgElement("tspan", {}, "IRVD")
    const subscript = svgElement("tspan", {
      "baseline-shift": "sub", "font-size": "72%",
    }, index)
    const tail = svgElement("tspan", {"baseline-shift": "baseline"}, suffix)
    element.replaceChildren(base, subscript, tail)
  }

  function setHtmlIrvdMetric(element, index, value) {
    if (!element) return
    const name = document.createElement("span")
    name.className = "irvd-metric-name"
    name.append("IRVD")
    const subscript = document.createElement("sub")
    subscript.textContent = index
    name.appendChild(subscript)
    const metricValue = document.createElement("span")
    metricValue.className = "irvd-metric-value"
    metricValue.textContent = value
    element.replaceChildren(name, metricValue)
  }

  function setHtmlIrvdSummary(element, irvda, irvdl, level) {
    if (!element) return
    element.replaceChildren()
    const limitIsPrimary = level === "red"
    const metric = document.createElement("span")
    metric.className = "assessment-irvd-metric is-primary"
    metric.append("IRVD")
    const subscript = document.createElement("sub")
    subscript.textContent = limitIsPrimary ? "L" : "A"
    metric.append(subscript, ` = ${limitIsPrimary ? irvdl : irvda}`)
    element.appendChild(metric)
  }

  function setTextWithBreaks(element, text) {
    if (!element) return
    const lines = String(text || "").split("\\n")
    element.replaceChildren()
    lines.forEach((line, index) => {
      if (index) element.appendChild(document.createElement("br"))
      element.append(line)
    })
  }

  function setAttributes(element, attributes) {
    if (!element) return
    Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, String(value)))
  }

  function setElementHidden(element, hidden) {
    if (!element) return
    element.toggleAttribute("hidden", Boolean(hidden))
  }

  function parabolaSegmentPath(startX, endX) {
    const start = parabolaToSvg({x: startX, y: startX * startX})
    const end = parabolaToSvg({x: endX, y: endX * endX})
    const control = parabolaToSvg({
      x: (startX + endX) / 2,
      y: startX * endX,
    })
    return `M ${start.x} ${start.y} Q ${control.x} ${control.y}, ${end.x} ${end.y}`
  }

  function configureStaticGeometry() {
    const active = currentGeom()
    const a8Axis = q("#a8-axis")
    const aeqBranch = q("#aeq-branch")
    const durationBranch = q("#duration-branch")
    const aeqHit = q("#aeq-hit")
    const durationHit = q("#duration-hit")

    setAttributes(a8Axis, {x1: xA8, x2: xA8, y1: yTop, y2: yBottom})
    const leftPath = parabolaSegmentPath(
      -active.parabolic_max_abscissa,
      -active.parabolic_min_left_abscissa,
    )
    const rightPath = parabolaSegmentPath(
      active.parabolic_min_right_abscissa,
      active.parabolic_max_abscissa,
    )
    aeqBranch.setAttribute("d", leftPath)
    durationBranch.setAttribute("d", rightPath)
    aeqHit.setAttribute("d", leftPath)
    durationHit.setAttribute("d", rightPath)
    qa(".measurement-axis, .measurement-axis-active, .axis-interaction-zone").forEach(line => {
      line.setAttribute("y1", yTop)
      line.setAttribute("y2", yBottom)
    })
    const titles = [
      [q("#aeq-title"), xAeq], [q("#aeq-unit"), xAeq],
      [q("#aeq-description"), xAeq],
      [q("#duration-title"), xT], [q("#duration-unit"), xT],
      [q("#duration-description"), xT],
      [q("#a8-title"), xA8], [q("#a8-unit"), xA8],
      [q("#a8-description"), xA8],
    ]
    titles.forEach(([title, x]) => title?.setAttribute("x", x))
    q("#aeq-editor")?.setAttribute("x", xAeq - 95)
    q("#duration-editor")?.setAttribute("x", xT - 105)
    q("#result-card-fo")?.setAttribute("x", xA8 - 155)
    q("#result-card-fo")?.setAttribute("y", 98)
  }

  function rebuildTicks() {
    const aeqGroup = q("#aeq-ticks")
    const durationGroup = q("#duration-ticks")
    const a8Group = q("#a8-ticks")
    const irvdlGroup = q("#irvdl-ticks")
    if (!aeqGroup || !durationGroup || !a8Group) return
    aeqGroup.replaceChildren()
    durationGroup.replaceChildren()
    a8Group.replaceChildren()
    if (irvdlGroup) irvdlGroup.replaceChildren()
    setElementHidden(irvdlGroup, !isIrvd())
    setElementHidden(q("#irvd-scale-titles"), !isIrvd())
    setAttributes(q("#irvda-scale-title"), {x: xA8 - 18, y: yTop - 18})
    setAttributes(q("#irvdl-scale-title"), {x: xA8 + 18, y: yTop - 18})
    const axesTickGroup = q("#axes-ticks")
    if (axesTickGroup) axesTickGroup.replaceChildren()

    const accelerationTickStep = limits.aeq_max <= 10 ? 0.5 : data.acceleration_tick_step
    const accelerationValues = isIrvd() ? [...irvd.acceleration_ticks] : []
    if (!isIrvd() && studyType === "HAV") {
      ;[0.5, 1.0, 1.5].forEach(value => {
        if (value >= limits.aeq_min && value <= limits.aeq_max) accelerationValues.push(value)
      })
    }
    for (let value = accelerationTickStep; !isIrvd() && value <= limits.aeq_max + 1e-9; value += accelerationTickStep) {
      if (!accelerationValues.some(existing => Math.abs(existing - value) < 1e-10)) {
        accelerationValues.push(value)
      }
    }
    accelerationValues.sort((a, b) => a - b).forEach(value => {
      const point = parabolicAeqPoint(value)
      aeqGroup.appendChild(svgElement("line", {
        x1: point.x - 9, y1: point.y, x2: point.x + 9, y2: point.y,
        class: "tick-major",
      }))
      aeqGroup.appendChild(svgElement("text", {
        x: point.x - 16, y: point.y + 4, "text-anchor": "end", class: "tick-label",
      }, formatNumber(value, 1)))
      if (axesTickGroup && (!isIrvd() || irvd.component_ticks.includes(value))) {
        activeAxisKeys().forEach(key => {
          const x = axisPositions[key]
          axesTickGroup.appendChild(svgElement("line", {
            x1: x - 5, y1: point.y, x2: x + 5, y2: point.y,
            class: "axis-tick-major", "data-axis-tick": key, "data-value": value,
          }))
          axesTickGroup.appendChild(svgElement("text", {
            x: x - 8, y: point.y + 3, "text-anchor": "end",
            class: "axis-tick-label", "data-axis-tick-label": key,
            "data-value": value,
          }, formatNumber(value, 1)))
        })
      }
    })

    const durationValues = limits.duration_max <= 720
      ? data.duration_labels.filter(value => value <= limits.duration_max)
      : Array.from(
          {length: Math.floor(limits.duration_max / data.duration_tick_step)},
          (_, index) => (index + 1) * data.duration_tick_step,
        )
    durationValues.forEach(minutes => {
      const point = parabolicDurationPoint(minutes)
      durationGroup.appendChild(svgElement("line", {
        x1: point.x - 9, y1: point.y, x2: point.x + 9, y2: point.y,
        class: "tick-major",
      }))
      durationGroup.appendChild(svgElement("text", {
        x: point.x + 16, y: point.y + 4, "text-anchor": "start", class: "tick-label",
      }, formatTickDuration(minutes)))
    })

    rebuildResultTicks()
  }

  function rebuildResultTicks() {
    const a8Group = q("#a8-ticks")
    const irvdlGroup = q("#irvdl-ticks")
    const activeMetrics = isIrvd() ? irvdMetrics(selection) : null
    const activeAction = isIrvd() ? 1 : thresholds.action
    const activeLimit = isIrvd() ? activeMetrics.limitThreshold : thresholds.limit
    resultTickKey = `${activeAssessmentMode()}:${activeLimit}`
    a8Group.replaceChildren()
    irvdlGroup?.replaceChildren()
    const resultMin = isIrvd() ? 0.01 : limits.a8_min
    const resultMax = isIrvd()
      ? 12 / irvdActionDuration(irvd.resultant_acceleration_max)
      : limits.a8_max
    const tickValues = [...(isIrvd() ? irvd.irvda_ticks : data.a8_ticks), activeAction, activeLimit]
      .filter(value => value >= resultMin && value <= resultMax)
      .sort((a, b) => a - b)
      .filter((value, index, values) => index === 0 || Math.abs(value - values[index - 1]) > 1e-10)
    const thresholdValues = [activeAction, activeLimit]
      .filter(value => value >= resultMin && value <= resultMax)
    const thresholdsNearlyOverlap = isIrvd() &&
      Math.abs(parabolicA8Point(activeAction).y - parabolicA8Point(activeLimit).y) < 22
    const keptTicks = []
    const occupiedY = thresholdValues.map(value => parabolicA8Point(value).y)
    tickValues.slice().sort((a, b) => b - a).forEach(value => {
      const isThreshold = thresholdValues.some(threshold => Math.abs(value - threshold) < 1e-10)
      const y = parabolicA8Point(value).y
      if (isThreshold || occupiedY.every(existingY => Math.abs(existingY - y) >= 20)) {
        keptTicks.push(value)
        if (!isThreshold) occupiedY.push(y)
      }
    })
    keptTicks.sort((a, b) => a - b).forEach(value => {
      const y = parabolicA8Point(value).y
      const isAction = Math.abs(value - activeAction) < 1e-10
      const isLimit = Math.abs(value - activeLimit) < 1e-10
      const tickClass = isLimit ? "tick-threshold-limit" : isAction ? "tick-threshold-action" : "tick-a8"
      const labelClass = isIrvd() && isLimit ? "tick-label irvd-limit-equivalent"
        : isLimit ? "tick-label threshold-limit" : isAction ? "tick-label threshold-action" : "tick-label a8-label"
      const halfLength = isAction || isLimit ? 15 : 8
      a8Group.appendChild(svgElement("line", {
        x1: xA8 - halfLength, y1: y, x2: xA8 + halfLength, y2: y, class: tickClass,
      }))
      const leftLabel = svgElement("text", {
        x: xA8 - (isAction || isLimit ? 21 : 14), y: y + 4,
        "text-anchor": "end", class: labelClass,
      }, isIrvd() && isAction ? null : formatNumber(value, 2))
      if (isIrvd() && isAction) setSvgIrvdLabel(leftLabel, "A", " = 1")
      if (!(thresholdsNearlyOverlap && isLimit)) a8Group.appendChild(leftLabel)
      if (isIrvd() && irvdlGroup) {
        const rightLabel = svgElement("text", {
          x: xA8 + (isAction || isLimit ? 21 : 14), y: y + 4,
          "text-anchor": "start", class: isLimit ? "tick-label threshold-limit" : "tick-label",
        }, isLimit ? null : formatNumber(value / activeLimit, 2))
        if (isLimit) setSvgIrvdLabel(rightLabel, "L", " = 1")
        if (!(thresholdsNearlyOverlap && isAction)) irvdlGroup.appendChild(rightLabel)
      }
    })
  }

  function updateBands() {
    const resultY = value => parabolicA8Point(value).y
    const metrics = isIrvd() ? irvdMetrics(selection) : null
    const action = isIrvd() ? 1 : thresholds.action
    const limit = isIrvd() ? metrics.limitThreshold : thresholds.limit
    const rangeTop = resultY(isIrvd() ? 12 / irvdActionDuration(irvd.resultant_acceleration_max) : limits.a8_max)
    const rangeBottom = resultY(isIrvd() ? 0.01 : limits.a8_min)
    const yAction = resultY(action)
    const yLimit = resultY(limit)
    const compactThresholds = isIrvd() && Math.abs(yAction - yLimit) < 22
    const bands = [
      [q("#band-red"), rangeTop, yLimit - rangeTop],
      [q("#band-orange"), yLimit, yAction - yLimit],
      [q("#band-green"), yAction, rangeBottom - yAction],
    ]
    bands.forEach(([band, y, height]) => {
      if (!band) return
      band.setAttribute("x", xA8 - 9)
      band.setAttribute("y", y)
      band.setAttribute("height", Math.max(0, height))
    })
    setAttributes(q("#a8-action-name"), {
      x: xA8 + (isIrvd() ? 115 : 24),
      y: compactThresholds ? yAction + 15 : yAction,
      "text-anchor": "start",
      "dominant-baseline": "middle",
    })
    setAttributes(q("#a8-limit-name"), {
      x: xA8 + (isIrvd() ? 115 : 24),
      y: compactThresholds ? yLimit - 15 : yLimit,
      "text-anchor": "start",
      "dominant-baseline": "middle",
    })
    const actionName = q("#a8-action-name")
    const limitName = q("#a8-limit-name")
    if (actionName) actionName.textContent = isIrvd()
      ? "Niveau d’Action" : "Valeur Limite d'Action (VLA)"
    if (limitName) limitName.textContent = isIrvd()
      ? "Niveau Limite" : "Valeur Limite d'Exposition (VLE)"
  }

  const risk = {
    left: 72, right: 870, top: 42, bottom: 370,
    maxHours: data.risk_map.duration_max_hours,
    maxAcceleration: data.risk_map.acceleration_max,
  }
  const riskMinAcceleration = () => isIrvd() ? irvd.acceleration_min : 0
  const riskAccelerationSpan = () => risk.maxAcceleration - riskMinAcceleration()
  const riskX = value => risk.left +
    (value - riskMinAcceleration()) / riskAccelerationSpan() * (risk.right - risk.left)
  const riskY = hours => risk.bottom - hours / risk.maxHours * (risk.bottom - risk.top)
  const durationAtDose = (dose, acceleration) => {
    if (isIrvd()) return clamp(dose * irvdActionDuration(acceleration), 0, risk.maxHours)
    if (acceleration <= 0) return risk.maxHours
    return clamp(8 * Math.pow(dose / acceleration, 2), 0, risk.maxHours)
  }

  function sampledCurve(dose, kind = "selected") {
    const points = []
    for (let index = 0; index <= 260; index += 1) {
      const acceleration = isIrvd()
        ? irvd.acceleration_min + (risk.maxAcceleration - irvd.acceleration_min) * index / 260
        : risk.maxAcceleration * Math.max(index, 1) / 260
      const hours = isIrvd()
        ? kind === "action" ? irvdActionDuration(acceleration)
          : kind === "limit" ? irvdLimitDuration(acceleration)
            : kind === "selected-limit" ? dose * irvdLimitDuration(acceleration)
              : durationAtDose(dose, acceleration)
        : durationAtDose(dose, acceleration)
      points.push({x: riskX(acceleration), y: riskY(hours)})
    }
    return points
  }

  const pathThrough = points => points.map(
    (point, index) => `${index === 0 ? "M" : "L"} ${point.x} ${point.y}`,
  ).join(" ")

  function closedBandPath(upper, lower) {
    return `${pathThrough(upper)} ${[...lower].reverse().map(
      point => `L ${point.x} ${point.y}`,
    ).join(" ")} Z`
  }

  function configureRiskMap() {
    if (isIrvd()) {
      risk.maxAcceleration = irvd.resultant_acceleration_max
      risk.maxHours = 12
    } else {
      risk.maxAcceleration = data.risk_map.acceleration_max
      risk.maxHours = data.risk_map.duration_max_hours
    }
    // Le fond ne dépend que du profil et de ses bornes, pas du point déplacé.
    const geometryKey = `${activeAssessmentMode()}:${risk.maxAcceleration}:${risk.maxHours}`
    if (riskMapGeometryKey === geometryKey) return
    riskMapGeometryKey = geometryKey
    const actionCurve = sampledCurve(isIrvd() ? 1 : thresholds.action, "action")
    const limitCurve = sampledCurve(isIrvd() ? 1 : thresholds.limit, "limit")
    const bottom = actionCurve.map(point => ({x: point.x, y: risk.bottom}))
    const top = limitCurve.map(point => ({x: point.x, y: risk.top}))
    q("#risk-zone-green")?.setAttribute("d", closedBandPath(actionCurve, bottom))
    q("#risk-zone-orange")?.setAttribute("d", closedBandPath(limitCurve, actionCurve))
    q("#risk-zone-red")?.setAttribute("d", closedBandPath(top, limitCurve))
    q("#risk-action-line")?.setAttribute("d", pathThrough(actionCurve))
    q("#risk-limit-line")?.setAttribute("d", pathThrough(limitCurve))

    ;[
      [q("#risk-action-label"), isIrvd() ? 1 : thresholds.action, 0.45, isIrvd() ? 0.76 : null, isIrvd() ? "Niveau d’Action" : "VLA", "action"],
      [q("#risk-limit-label"), isIrvd() ? 1 : thresholds.limit, 0.62, isIrvd() ? 0.72 : null, isIrvd() ? "Niveau Limite" : "VLE", "limit"],
    ].forEach(([label, threshold, targetRatio, targetAccelerationRatio, name, kind]) => {
      if (!label) return
      const candidates = []
      for (let index = 1; index <= 260; index += 1) {
        const acceleration = riskMinAcceleration() + riskAccelerationSpan() * index / 260
        const hours = isIrvd()
          ? kind === "action" ? irvdActionDuration(acceleration) : irvdLimitDuration(acceleration)
          : 8 * Math.pow(threshold / acceleration, 2)
        if (hours >= 0.5 && hours <= risk.maxHours - 0.5) {
          candidates.push({acceleration, hours})
        }
      }
      if (!candidates.length) {
        label.style.display = "none"
        return
      }
      const selected = candidates.reduce((best, candidate) => {
        const candidateRatio = (candidate.acceleration - riskMinAcceleration()) / riskAccelerationSpan()
        const bestRatio = (best.acceleration - riskMinAcceleration()) / riskAccelerationSpan()
        const candidateDistance = targetAccelerationRatio === null
          ? Math.abs(candidate.hours - risk.maxHours * targetRatio)
          : Math.abs(candidateRatio - targetAccelerationRatio)
        const bestDistance = targetAccelerationRatio === null
          ? Math.abs(best.hours - risk.maxHours * targetRatio)
          : Math.abs(bestRatio - targetAccelerationRatio)
        return candidateDistance < bestDistance ? candidate : best
      })
      label.style.display = "block"
      setAttributes(label, {
        x: riskX(selected.acceleration) + 7,
        y: riskY(selected.hours) - 7,
        "text-anchor": "start",
      })
      label.textContent = isIrvd() ? name : `${name} = ${formatNumber(threshold, 2)} m.s⁻²`
    })

    const grid = q("#risk-grid")
    if (!grid) return
    grid.replaceChildren()
    const xValues = isIrvd()
      ? [irvd.acceleration_min, 5, 10, 20, 40, 60, 80]
          .filter((value, index, values) => value <= risk.maxAcceleration && values.indexOf(value) === index)
      : Array.from(
          {length: Math.floor(risk.maxAcceleration / data.risk_map.acceleration_tick_step) + 1},
          (_item, index) => index * data.risk_map.acceleration_tick_step,
        )
    xValues.forEach(value => {
      const x = riskX(value)
      grid.appendChild(svgElement("line", {
        x1: x, y1: risk.top, x2: x, y2: risk.bottom, class: "risk-grid-line",
      }))
      grid.appendChild(svgElement("text", {
        x, y: risk.bottom + 20, "text-anchor": "middle", class: "risk-grid-label",
      }, formatNumber(value, value === 0 || Number.isInteger(value) ? 0 : 1)))
    })
    const hourStep = data.risk_map.duration_tick_step_hours
    for (let hours = 0; hours <= risk.maxHours + 1e-9; hours += hourStep) {
      const y = riskY(hours)
      grid.appendChild(svgElement("line", {
        x1: risk.left, y1: y, x2: risk.right, y2: y, class: "risk-grid-line",
      }))
      grid.appendChild(svgElement("text", {
        x: risk.left - 13, y: y + 4, "text-anchor": "end", class: "risk-grid-label",
      }, formatTickDuration(hours * 60)))
    }
    updateRiskZoneLabels()
  }

  function updateRiskZoneLabels() {
    const group = q("#risk-zone-labels")
    if (!group) return
    group.replaceChildren()
    const definitions = isIrvd() ? [
      {text: "IRVD_A < 1", irvdIndex: "A", suffix: " < 1", className: "risk-zone-label risk-green-label", low: () => 0,
       high: a => irvdActionDuration(a), targetRatio: 0.25},
      {text: "IRVD_A ≥ 1 et IRVD_L < 1", irvdIndex: "A", suffix: " ≥ 1 et ", secondIndex: "L", secondSuffix: " < 1", className: "risk-zone-label risk-orange-label",
       low: a => irvdActionDuration(a), high: a => irvdLimitDuration(a), targetRatio: 0.50,
       positionWeight: 720, minHeightRatio: 0.055},
      {text: "IRVD_L ≥ 1", irvdIndex: "L", suffix: " ≥ 1", className: "risk-zone-label risk-red-label",
       low: a => irvdLimitDuration(a), high: () => risk.maxHours, targetRatio: 0.80},
    ] : [
      {text: "A(8) < VLA", className: "risk-zone-label risk-green-label", low: () => 0,
       high: a => durationAtDose(thresholds.action, a), targetRatio: 0.25},
      {text: "VLA ≤ A(8) < VLE", className: "risk-zone-label risk-orange-label",
       low: a => durationAtDose(thresholds.action, a), high: a => durationAtDose(thresholds.limit, a),
       targetRatio: 0.52},
      {text: "A(8) ≥ VLE", className: "risk-zone-label risk-red-label",
       low: a => durationAtDose(thresholds.limit, a), high: () => risk.maxHours,
       targetRatio: 0.80},
    ]
    definitions.forEach(definition => {
      const candidates = []
      for (let index = 12; index <= 248; index += 4) {
        const acceleration = riskMinAcceleration() + riskAccelerationSpan() * index / 260
        const low = clamp(definition.low(acceleration), 0, risk.maxHours)
        const high = clamp(definition.high(acceleration), 0, risk.maxHours)
        const height = high - low
        if (height >= risk.maxHours * (definition.minHeightRatio || 0.12)) {
          candidates.push({acceleration, low, high, height})
        }
      }
      if (!candidates.length) return
      const bounded = candidates.filter(candidate => {
        const x = riskX(candidate.acceleration)
        const y = riskY((candidate.low + candidate.high) / 2)
        return x - 92 >= risk.left && x + 92 <= risk.right &&
          y - 14 >= risk.top && y + 14 <= risk.bottom
      })
      const pool = bounded.length ? bounded : candidates
      const chosen = pool.reduce((best, candidate) => {
        const horizontalFit = 1 - Math.abs(
          (candidate.acceleration - riskMinAcceleration()) / riskAccelerationSpan() -
            definition.targetRatio,
        )
        const score = 280 * candidate.height / risk.maxHours +
          (definition.positionWeight || 120) * horizontalFit
        return !best || score > best.score ? {candidate, score} : best
      }, null).candidate
      const acceleration = chosen.acceleration
      const hours = (chosen.low + chosen.high) / 2
      const zoneLabel = svgElement("text", {
        x: riskX(acceleration), y: riskY(hours) + 4,
        "text-anchor": "middle", class: definition.className,
        "data-zone-anchor": definition.text,
      }, isIrvd() ? null : definition.text)
      if (isIrvd()) {
        setSvgIrvdLabel(zoneLabel, definition.irvdIndex, definition.suffix)
        if (definition.secondIndex) {
          zoneLabel.appendChild(svgElement("tspan", {}, "IRVD"))
          zoneLabel.appendChild(svgElement("tspan", {
            "baseline-shift": "sub", "font-size": "72%",
          }, definition.secondIndex))
          zoneLabel.appendChild(svgElement("tspan", {
            "baseline-shift": "baseline",
          }, definition.secondSuffix))
        }
      }
      group.appendChild(zoneLabel)
    })
  }

  function updateRiskMap(aeq, duration, a8, color) {
    const activeIrvdMetrics = isIrvd() ? irvdMetrics(selection) : null
    const riskResultValid = !isIrvd() || irvdMetrics(selection).valid
    const hours = duration / 60
    const pointX = riskX(clamp(aeq, riskMinAcceleration(), risk.maxAcceleration))
    const pointY = riskY(clamp(hours, 0, risk.maxHours))
    const outsideMap = aeq > risk.maxAcceleration || hours > risk.maxHours
    const selectedMetricKind = isIrvd() && activeIrvdMetrics.level === "red"
      ? "selected-limit" : "selected"
    const selectedMetricValue = selectedMetricKind === "selected-limit"
      ? activeIrvdMetrics.irvdl : a8
    const selectedCurve = sampledCurve(selectedMetricValue, selectedMetricKind)
    q("#risk-selected-iso")?.setAttribute("d", pathThrough(selectedCurve))
    setElementHidden(q("#risk-selected-iso"), !riskResultValid)
    const isoLabel = q("#risk-selected-iso-label")
    if (isoLabel) {
      const labelAcceleration = riskMinAcceleration() + riskAccelerationSpan() * 0.93
      const labelHours = selectedMetricKind === "selected-limit"
        ? selectedMetricValue * irvdLimitDuration(labelAcceleration)
        : durationAtDose(selectedMetricValue, labelAcceleration)
      const labelY = clamp(
        riskY(labelHours) - 8,
        risk.top + 16,
        risk.bottom - 12,
      )
      isoLabel.style.display = "block"
      setAttributes(isoLabel, {x: risk.right - 9, y: labelY, "text-anchor": "end"})
      if (isIrvd()) {
        setSvgIrvdLabel(
          isoLabel,
          selectedMetricKind === "selected-limit" ? "L" : "A",
          " = constante",
        )
      } else {
        isoLabel.textContent = "A(8) = Cst"
      }
    }
    setAttributes(q("#risk-guide-x"), {x1: risk.left, y1: pointY, x2: pointX, y2: pointY})
    setAttributes(q("#risk-guide-y"), {x1: pointX, y1: pointY, x2: pointX, y2: risk.bottom})
    const point = q("#risk-point")
    const pointControl = q("#risk-point-control")
    setAttributes(point, {cx: pointX, cy: pointY})
    setAttributes(pointControl, {cx: pointX, cy: pointY})
    if (point) point.style.fill = color
    ;[point, pointControl, q("#risk-point-label"), q("#risk-guide-x"), q("#risk-guide-y")].forEach(
      element => setElementHidden(element, !riskResultValid),
    )
    const label = q("#risk-point-label")
    if (label) {
      const labelX = pointX <= (risk.left + risk.right) / 2
        ? clamp(pointX + 14, risk.left + 5, risk.right - 185)
        : clamp(pointX - 194, risk.left + 5, risk.right - 185)
      const labelY = clamp(pointY - 16, risk.top + 5, risk.bottom - (isIrvd() ? 51 : 37))
      label.setAttribute("transform", `translate(${labelX} ${labelY})`)
      const rect = label.querySelector("rect")
      if (rect) {
        rect.style.stroke = color
        rect.setAttribute("height", isIrvd() ? "46" : "32")
      }
    }
    const pointA8 = q("#risk-point-a8")
    if (pointA8) {
      if (isIrvd()) setSvgIrvdLabel(pointA8, "A", ` = ${formatNumber(a8, 2)}`)
      else pointA8.textContent = `A(8) = ${formatAcceleration(a8)}`
      pointA8.style.fill = isIrvd() && activeIrvdMetrics.level === "red" ? "#6B7280" : color
      pointA8.setAttribute("y", isIrvd() ? "18" : "21")
    }
    const pointIrvdl = q("#risk-point-irvdl")
    if (pointIrvdl) {
      setElementHidden(pointIrvdl, !isIrvd())
      if (isIrvd()) {
        setSvgIrvdLabel(pointIrvdl, "L", ` = ${formatNumber(activeIrvdMetrics.irvdl, 2)}`)
        pointIrvdl.style.fill = activeIrvdMetrics.level === "red" ? color : "#6B7280"
      } else {
        pointIrvdl.replaceChildren()
      }
    }
    const aeqValueLabel = q("#risk-aeq-value-label")
    if (aeqValueLabel) {
      setAttributes(aeqValueLabel, {
        x: clamp(pointX, risk.left + 60, risk.right - 60),
        y: risk.bottom - 8,
        "text-anchor": "middle",
      })
      aeqValueLabel.textContent = `${isIrvd() ? "a" : accelerationSymbol} = ${formatNumber(aeq, 2)}${outsideMap ? " (hors échelle)" : ""}`
    }
    const durationValueLabel = q("#risk-duration-value-label")
    if (durationValueLabel) {
      setAttributes(durationValueLabel, {
        x: risk.left + 9,
        y: clamp(pointY - 8, risk.top + 15, risk.bottom - 10),
        "text-anchor": "start",
      })
      durationValueLabel.textContent = `T = ${formatDuration(duration)}`
    }
    if (pointControl) {
      pointControl.setAttribute(
        "aria-label",
        effectiveAxesMode()
          ? `${isIrvd() ? "Accélération résultante" : accelerationSymbol} calculée ${formatNumber(aeq, 2)}, T ${formatDuration(duration)}. ` +
            "Utilisez les flèches verticales ou faites glisser verticalement pour modifier T."
          : `${isIrvd() ? "a" : accelerationSymbol} ${formatNumber(aeq, 2)}, T ${formatDuration(duration)}. ` +
            "Utilisez les flèches ou faites glisser le point.",
      )
    }
    const displayedA8 = Math.floor(a8 * 100 + 0.5 + 1e-12) / 100
    const mapReferences = isIrvd() ? [
      {kind: "action", durationName: "Tₐ", accelerationName: "aₐ", threshold: 1},
      {kind: "limit", durationName: "Tₗ", accelerationName: "aₗ", threshold: 1},
    ] : [
      {kind: "action", durationName: "Tᵥₗₐ", accelerationName: "aᵥₗₐ", threshold: thresholds.action},
      {kind: "limit", durationName: "Tᵥₗₑ", accelerationName: "aᵥₗₑ", threshold: thresholds.limit},
    ]
    mapReferences.forEach(reference => {
      const line = q(`#risk-tv${reference.kind === "action" ? "la" : "le"}-line`)
      const marker = q(`#risk-tv${reference.kind === "action" ? "la" : "le"}-marker`)
      const axisLabel = q(`#risk-tv${reference.kind === "action" ? "la" : "le"}-label`)
      if (!line || !marker || !axisLabel) return
      const visible = thresholdReferenceMode !== "none" && (isIrvd()
        ? irvdReferenceReached(activeIrvdMetrics, reference.kind)
        : displayedA8 >= Math.floor(reference.threshold * 100 + 0.5) / 100)
      let show = false
      if (visible && thresholdReferenceMode === "acceleration") {
        const hoursAtThreshold = isIrvd()
          ? reference.kind === "action" ? irvdActionDuration(aeq) : irvdLimitDuration(aeq)
          : 8 * Math.pow(reference.threshold / aeq, 2)
        show = hoursAtThreshold <= risk.maxHours
        if (show) {
          const thresholdY = riskY(hoursAtThreshold)
          setAttributes(line, {x1: risk.left, y1: thresholdY, x2: pointX, y2: thresholdY})
          setAttributes(marker, {cx: risk.left, cy: thresholdY})
          setAttributes(axisLabel, {
            x: risk.left + 9,
            y: thresholdY + (reference.kind === "action" ? -7 : 14),
            "text-anchor": "start",
          })
          axisLabel.textContent = `${reference.durationName} = ${formatDuration(Math.round(hoursAtThreshold * 60))}`
        }
      } else if (visible && thresholdReferenceMode === "duration") {
        let accelerationAtThreshold = null
        if (isIrvd()) {
          try {
            accelerationAtThreshold = invertIrvdThresholdDuration(hours, reference.kind)
          } catch (_error) {
            accelerationAtThreshold = null
          }
        } else accelerationAtThreshold = reference.threshold / Math.sqrt(hours / 8)
        show = accelerationAtThreshold !== null && accelerationAtThreshold >= 0 && accelerationAtThreshold <= risk.maxAcceleration
        if (show) {
          const thresholdX = riskX(accelerationAtThreshold)
          setAttributes(line, {x1: thresholdX, y1: pointY, x2: thresholdX, y2: risk.bottom})
          setAttributes(marker, {cx: thresholdX, cy: risk.bottom})
          setAttributes(axisLabel, {
            x: thresholdX,
            y: risk.bottom - (reference.kind === "action" ? 8 : 23),
            "text-anchor": "middle",
          })
          axisLabel.textContent = `${reference.accelerationName} = ${formatNumber(accelerationAtThreshold, 2)}`
        }
      }
      line.style.display = show ? "block" : "none"
      marker.style.display = show ? "block" : "none"
      axisLabel.style.display = show ? "block" : "none"
    })
  }

  function irvdReferenceReached(metrics, kind) {
    if (!metrics?.valid) return false
    return (kind === "limit" ? metrics.irvdl : metrics.irvda) >= 1 - 1e-12
  }

  function updateThresholdReferences(aeq, duration, a8, aeqPoint, durationPoint) {
    if (isIrvd()) {
      const metrics = irvdMetrics(selection)
      ;[
        {kind: "action", durationLabel: "Tₐ", accelerationLabel: "aₐ", result: 1,
         durationHours: metrics.ta},
        {kind: "limit", durationLabel: "Tₗ", accelerationLabel: "aₗ",
         result: metrics.limitThreshold, durationHours: metrics.tl},
      ].forEach(reference => {
        const line = q(`#threshold-line-${reference.kind}`)
        const label = q(`#threshold-label-${reference.kind}`)
        const marker = q(`#threshold-marker-${reference.kind}`)
        const endpoint = q(`#threshold-endpoint-${reference.kind}`)
        const visible = thresholdReferenceMode !== "none" && irvdReferenceReached(metrics, reference.kind)
        if (!line || !label || !marker || !endpoint || !visible) {
          ;[line, label, marker, endpoint].forEach(element => {
            if (element) element.style.display = "none"
          })
          return
        }
        let otherPoint = null
        let thresholdResult = reference.result
        if (thresholdReferenceMode === "acceleration") {
          const minutes = reference.durationHours * 60
          if (minutes >= limits.duration_min && minutes <= limits.duration_max) {
            otherPoint = parabolicDurationPoint(minutes)
            setAttributes(line, {d: `M ${aeqPoint.x} ${aeqPoint.y} L ${otherPoint.x} ${otherPoint.y}`})
            label.textContent = `${reference.durationLabel} = ${formatDuration(Math.round(minutes))}`
            setAttributes(label, {x: otherPoint.x - 16, y: otherPoint.y + (reference.kind === "action" ? -10 : 17), "text-anchor": "end"})
          }
        } else {
          try {
            const acceleration = invertIrvdThresholdDuration(duration / 60, reference.kind)
            otherPoint = parabolicAeqPoint(acceleration)
            thresholdResult = reference.kind === "action"
              ? 1
              : irvdLimitDuration(acceleration) / irvdActionDuration(acceleration)
            setAttributes(line, {d: `M ${otherPoint.x} ${otherPoint.y} L ${durationPoint.x} ${durationPoint.y}`})
            label.textContent = `${reference.accelerationLabel} = ${formatNumber(acceleration, 2)}`
            setAttributes(label, {x: otherPoint.x + 16, y: otherPoint.y + (reference.kind === "action" ? -10 : 17), "text-anchor": "start"})
          } catch (_error) {
            otherPoint = null
          }
        }
        const show = otherPoint !== null
        if (show) {
          const thresholdPoint = parabolicA8Point(thresholdResult)
          setAttributes(marker, {cx: thresholdPoint.x, cy: thresholdPoint.y})
        }
        marker.style.display = show ? "block" : "none"
        line.style.display = show ? "block" : "none"
        label.style.display = show ? "block" : "none"
        endpoint.style.display = show ? "block" : "none"
        if (show) setAttributes(endpoint, {cx: otherPoint.x, cy: otherPoint.y})
      })
      return
    }
    const displayedA8 = Math.floor(a8 * 100 + 0.5 + 1e-12) / 100
    ;[
      {kind: "action", durationLabel: "Tᵥₗₐ", accelerationLabel: "aᵥₗₐ", threshold: thresholds.action},
      {kind: "limit", durationLabel: "Tᵥₗₑ", accelerationLabel: "aᵥₗₑ", threshold: thresholds.limit},
    ].forEach(reference => {
      const visible = thresholdReferenceMode !== "none" &&
        displayedA8 >= Math.floor(reference.threshold * 100 + 0.5 + 1e-12) / 100
      const line = q(`#threshold-line-${reference.kind}`)
      const label = q(`#threshold-label-${reference.kind}`)
      const marker = q(`#threshold-marker-${reference.kind}`)
      const endpoint = q(`#threshold-endpoint-${reference.kind}`)
      if (!line || !label || !marker || !endpoint) return
      if (!visible) {
        line.style.display = "none"
        marker.style.display = "none"
        endpoint.style.display = "none"
        label.style.display = "none"
        return
      }
      const thresholdPoint = parabolicA8Point(reference.threshold)
      setAttributes(marker, {cx: thresholdPoint.x, cy: thresholdPoint.y})
      marker.style.display = "block"
      if (thresholdReferenceMode === "acceleration") {
        const thresholdMinutes = data.reference_duration_minutes * Math.pow(reference.threshold / aeq, 2)
        if (thresholdMinutes < limits.duration_min || thresholdMinutes > limits.duration_max) {
          line.style.display = "none"
          endpoint.style.display = "none"
          label.style.display = thresholdMinutes < limits.duration_min ? "block" : "none"
          if (thresholdMinutes < limits.duration_min) {
            setAttributes(label, {x: xT - 16, y: yBottom - 7, "text-anchor": "end"})
            label.textContent = `${reference.durationLabel} < 00:05`
          }
          return
        }
        const thresholdDurationPoint = parabolicDurationPoint(thresholdMinutes)
        line.style.display = "block"
        label.style.display = "block"
        endpoint.style.display = "block"
        setAttributes(line, {d: `M ${aeqPoint.x} ${aeqPoint.y} L ${thresholdDurationPoint.x} ${thresholdDurationPoint.y}`})
        setAttributes(endpoint, {cx: thresholdDurationPoint.x, cy: thresholdDurationPoint.y})
        setAttributes(label, {
          x: thresholdDurationPoint.x - 16,
          y: thresholdDurationPoint.y + (reference.kind === "action" ? -10 : 17),
          "text-anchor": "end",
        })
        label.textContent = `${reference.durationLabel} = ${formatDuration(Math.round(thresholdMinutes))}`
      } else {
        const thresholdAcceleration = reference.threshold / Math.sqrt(
          duration / data.reference_duration_minutes,
        )
        if (thresholdAcceleration < limits.aeq_min || thresholdAcceleration > limits.aeq_max) {
          line.style.display = "none"
          endpoint.style.display = "none"
          label.style.display = thresholdAcceleration < limits.aeq_min ? "block" : "none"
          if (thresholdAcceleration < limits.aeq_min) {
            setAttributes(label, {x: xAeq + 16, y: yBottom - 7, "text-anchor": "start"})
            label.textContent = `${reference.accelerationLabel} < ${formatNumber(limits.aeq_min, 2)}`
          }
          return
        }
        const thresholdAccelerationPoint = parabolicAeqPoint(thresholdAcceleration)
        line.style.display = "block"
        label.style.display = "block"
        endpoint.style.display = "block"
        setAttributes(line, {d: `M ${thresholdAccelerationPoint.x} ${thresholdAccelerationPoint.y} L ${durationPoint.x} ${durationPoint.y}`})
        setAttributes(endpoint, {cx: thresholdAccelerationPoint.x, cy: thresholdAccelerationPoint.y})
        setAttributes(label, {
          x: thresholdAccelerationPoint.x + 16,
          y: thresholdAccelerationPoint.y + (reference.kind === "action" ? -10 : 17),
          "text-anchor": "start",
        })
        label.textContent = `${reference.accelerationLabel} = ${formatNumber(thresholdAcceleration, 2)}`
      }
    })
  }

  function updateThresholdModeControl() {
    const irvdMode = isIrvd()
    if (irvdMode && thresholdReferenceMode === "duration") {
      thresholdReferenceMode = "none"
      try {
        window.sessionStorage.setItem(thresholdModeStorageKey, thresholdReferenceMode)
      } catch (_error) {
        // La commande reste utilisable si le stockage de session est indisponible.
      }
    }
    qa("[data-threshold-mode]").forEach(button => {
      setElementHidden(button, irvdMode && button.dataset.thresholdMode === "duration")
      button.setAttribute("aria-checked", String(button.dataset.thresholdMode === thresholdReferenceMode))
    })
  }

  function updateRiskMapControl() {
    const riskMap = q("#risk-map")
    setElementHidden(riskMap, !riskMapVisible)
    qa("[data-map-visible]").forEach(button => {
      button.setAttribute(
        "aria-checked",
        String((button.dataset.mapVisible === "true") === riskMapVisible),
      )
    })
  }

  function updateAssessmentControl() {
    const irvdMode = isIrvd()
    root.classList.toggle("irvd-mode", irvdMode)
    root.setAttribute("aria-label", irvdMode ? "Nomogramme IRVD expérimental HAV" : `Nomogramme A(8) ${studyType}`)
    svg.setAttribute("aria-label", irvdMode
      ? "Nomogramme interactif expérimental de risque vasculaire digital IRVD"
      : `Nomogramme interactif ${studyType} d’exposition quotidienne A(8)`)
    setElementHidden(q("#assessment-options"), studyType !== "HAV")
    setElementHidden(q("#assessment-static"), true)
    qa("[data-assessment-mode]").forEach(button => {
      button.setAttribute("aria-checked", String(button.dataset.assessmentMode === activeAssessmentMode()))
    })
    const workingDraft = q("#irvd-working-draft")
    if (workingDraft) {
      workingDraft.textContent = ""
      setElementHidden(workingDraft, true)
    }

    const a8AccelerationValue = a8Acceleration(selection)
    const a8Value = a8AccelerationValue * Math.sqrt(selection.duration_minutes / data.reference_duration_minutes)
    const a8Level = levelFor(a8Value)
    const metrics = irvdMetrics(selection)
    const comparisonA8 = q("#comparison-a8")
    const comparisonIrvd = q("#comparison-irvd")
    if (comparisonA8) {
      comparisonA8.textContent = `A(8) = ${formatNumber(a8Value, 2)} m.s⁻²`
      comparisonA8.style.color = LEVEL_COLORS[a8Level]
    }
    if (comparisonIrvd) {
      if (metrics.valid) {
        setHtmlIrvdSummary(
          comparisonIrvd,
          formatNumber(metrics.irvda, 2),
          formatNumber(metrics.irvdl, 2),
          metrics.level,
        )
      } else comparisonIrvd.textContent = "IRVD : à renseigner"
      comparisonIrvd.style.color = metrics.valid ? LEVEL_COLORS[metrics.level] : "#64748B"
      setElementHidden(comparisonIrvd, studyType !== "HAV")
    }

    const accelerationDescription = q("#aeq-description")
    const accelerationBase = q("#aeq-base")
    const accelerationSubscript = q("#aeq-subscript")
    const branchSubscript = q("#aeq-branch-subscript")
    const resultDescription = q("#a8-description")
    const resultTitle = q("#a8-title > tspan:first-child")
    const resultFormula = q("#a8-formula")
    const resultUnit = q("#a8-unit")
    if (accelerationDescription) accelerationDescription.textContent = irvdMode
      ? "Accélération efficace non pondérée" : "Accélération équivalente"
    if (accelerationBase) accelerationBase.textContent = "a"
    if (accelerationSubscript) accelerationSubscript.textContent = irvdMode ? "" : studyType === "HAV" ? "hv" : "eq"
    if (branchSubscript) branchSubscript.textContent = irvdMode ? "" : studyType === "HAV" ? "hv" : "eq"
    const accelerationControl = q("#aeq-control")
    if (accelerationControl) accelerationControl.setAttribute(
      "aria-label",
      irvdMode ? "Accélération efficace non pondérée a"
        : `Accélération équivalente ${accelerationSymbol}`,
    )
    Array.from(q("#aeq-value")?.parentElement?.querySelectorAll("button") || []).forEach(button => {
      button.setAttribute(
        "aria-label",
        `${Number(button.dataset.delta) < 0 ? "Diminuer" : "Augmenter"} ${irvdMode ? "l’accélération efficace non pondérée a" : "l’accélération équivalente"}`,
      )
    })
    if (resultDescription) resultDescription.textContent = irvdMode
      ? "Indice de risque vasculaire digital" : "Dose vibratoire journalière"
    if (resultTitle) resultTitle.textContent = irvdMode ? "IRVD" : "A(8)"
    if (resultFormula) resultFormula.textContent = irvdMode ? "" : `= ${accelerationSymbol} × √(T / 8)`
    if (resultUnit) {
      resultUnit.textContent = irvdMode ? "" : "m.s⁻²"
      setElementHidden(resultUnit, irvdMode)
    }
    const riskMapElement = q("#risk-map")
    const riskBase = q("#risk-x-base")
    const riskSubscript = q("#risk-x-subscript")
    if (riskMapElement) riskMapElement.setAttribute("aria-label", irvdMode
      ? "Carte des zones IRVD proposées" : "Carte interactive des zones réglementaires")
    if (riskBase) riskBase.textContent = "a"
    if (riskSubscript) riskSubscript.textContent = irvdMode ? "" : studyType === "HAV" ? "hv" : "eq"
    const selectedIsoLabel = q("#risk-selected-iso-label")
    if (selectedIsoLabel) {
      if (irvdMode) setSvgIrvdLabel(selectedIsoLabel, "A", " = constante")
      else selectedIsoLabel.textContent = "A(8) = Cst"
    }
    setElementHidden(q("#irvd-secondary-results"), true)

    activeAxisKeys().forEach((key, index) => {
      const letter = ["x", "y", "z"][index]
      const domKey = `aw${letter}`
      setAxisSymbolLabel(q(`#axis-title-${letter}`), key)
      const input = q(`#${domKey}-value`)
      if (input) input.setAttribute("aria-label", irvdMode
        ? `Saisir l’accélération RMS non pondérée a${letter}`
        : `Saisir ${key}`)
      const axisControl = q(`#axis-control-${letter}`)
      if (axisControl) axisControl.setAttribute(
        "aria-label",
        irvdMode ? `Composante a${letter}` : `Composante ${domKey}`,
      )
      ;[axisControl, ...qa(`.axis-interaction-zone`)].forEach(element => {
        if (element && (element.id === `axis-control-${letter}` || Number(element.getAttribute("x1")) === axisPositions[key])) {
          element.dataset.input = key
        }
      })
      Array.from(input?.parentElement?.querySelectorAll("button") || []).forEach(button => {
        button.dataset.stepKind = key
        button.setAttribute(
          "aria-label",
          `${Number(button.dataset.delta) < 0 ? "Diminuer" : "Augmenter"} ${irvdMode ? `a${letter}` : domKey}`,
        )
      })
    })
  }

  function updateInputModeControl() {
    const axesMode = effectiveAxesMode()
    root.classList.toggle("axes-mode", axesMode)
    const panel = q("#axes-panel")
    setElementHidden(panel, !axesMode)
    setElementHidden(q("#aeq-axes-formula-hav"), isIrvd() || !(axesMode && studyType === "HAV"))
    setElementHidden(q("#aeq-axes-formula-wbv"), isIrvd() || !(axesMode && studyType === "WBV"))
    setElementHidden(q("#aeq-irvd-formula"), !(isIrvd() && axesMode))
    qa("[data-input-mode]").forEach(button => {
      const isFirstChoice = button.dataset.inputMode === "equivalent"
      const selectedMode = isIrvd() ? selection.irvd_input_mode : selection.input_mode
      const buttonMode = isIrvd() && isFirstChoice ? "direct" : button.dataset.inputMode
      button.textContent = isIrvd() && isFirstChoice
        ? "Accélération résultante"
        : isIrvd() ? "Accélérations par axe"
        : isFirstChoice ? "Accélération équivalente" : "Accélérations pondérées par axe"
      button.setAttribute("aria-checked", String(buttonMode === selectedMode))
    })
    const aeqInput = q("#aeq-value")
    if (aeqInput) {
      aeqInput.readOnly = axesMode
      aeqInput.setAttribute(
        "aria-label",
        axesMode
          ? isIrvd() ? "Accélération efficace non pondérée calculée à partir de ax, ay et az" : `${accelerationSymbol} calculée à partir de awx, awy et awz`
          : isIrvd() ? "Saisir l’accélération efficace non pondérée a"
          : `Saisir l’accélération équivalente ${accelerationSymbol}`,
      )
    }
    const aeqHit = q("#aeq-hit")
    const aeqControl = q("#aeq-control")
    if (aeqHit) aeqHit.style.pointerEvents = axesMode ? "none" : "all"
    if (aeqControl) {
      aeqControl.style.pointerEvents = axesMode ? "none" : "all"
      aeqControl.setAttribute("tabindex", axesMode ? "-1" : "0")
      aeqControl.setAttribute("aria-disabled", String(axesMode))
    }
    const riskControl = q("#risk-point-control")
    if (riskControl) {
      riskControl.setAttribute(
        "aria-label",
        axesMode
          ? `${isIrvd() ? "Accélération résultante a" : accelerationSymbol} calculée. Déplacez verticalement le point pour modifier uniquement T.`
          : `Déplacer le point accélération et durée`,
      )
    }
  }

  function updateAxesVisuals(aeqPoint) {
    const axesMode = effectiveAxesMode()
    const calculation = applyAxesCalculation()
    const keys = activeAxisKeys()
    const contributionGroup = q("#hav-contribution-zones")
    const contributionLabels = q("#hav-contribution-labels")
    const contributionGuides = q("#hav-contribution-guides")
    const wbvAxisGuides = q("#wbv-axis-guides")
    const wbvDominantContribution = q("#wbv-dominant-contribution")
    setElementHidden(contributionGroup, !(axesMode && studyType === "HAV"))
    setElementHidden(contributionLabels, !(axesMode && studyType === "HAV"))
    setElementHidden(contributionGuides, !(axesMode && studyType === "HAV"))
    setElementHidden(wbvAxisGuides, isIrvd() || !(axesMode && studyType === "WBV"))
    setElementHidden(wbvDominantContribution, isIrvd() || !(axesMode && studyType === "WBV"))

    keys.forEach((key, index) => {
      const letter = axisLetters[key].toLowerCase()
      const rawPoint = axisPoint(selection[key])
      ;[q(`#axis-handle-${letter}`), q(`#axis-control-${letter}`)].forEach(element => {
        setAttributes(element, {cx: axisPositions[key], cy: rawPoint.y})
      })
      const input = q(`#${axisDomKey(key)}-value`)
      if (input && !editorDirty[key] && !input.matches(":focus")) {
        const formatted = formatNumber(selection[key], 2)
        if (input.value !== formatted) input.value = formatted
      }
      const weightedMarker = q(`#axis-weighted-${letter}`)
      const activeAxis = q(`#axis-active-${letter}`)
      const rawHandle = q(`#axis-handle-${letter}`)
      const weightedPoint = axisPoint(calculation.weighted[key])
      const dominant = calculation.dominant.includes(key)
      const displayedWeightedY = dominant ? aeqPoint.y : weightedPoint.y
      setElementHidden(rawHandle, false)
      if (activeAxis) {
        const showActiveAxis = axesMode && (studyType === "HAV" || studyType === "WBV")
        const activeAxisTop = studyType === "WBV" ? weightedPoint.y : rawPoint.y
        setElementHidden(activeAxis, !showActiveAxis)
        setAttributes(activeAxis, {y1: activeAxisTop, y2: yBottom})
      }
      if (weightedMarker) {
        setElementHidden(weightedMarker, !(axesMode && studyType === "WBV"))
        setAttributes(weightedMarker, {cx: axisPositions[key], cy: displayedWeightedY})
        weightedMarker.classList.toggle("is-dominant", axesMode && studyType === "WBV" && dominant)
      }
      const factor = !isIrvd() && studyType === "WBV" ? (key === "awz" ? 1.0 : 1.4) : 1.0
      const rawName = q(`#axis-raw-name-${letter}`)
      const rawValue = q(`#axis-raw-value-${letter}`)
      const weightedName = q(`#axis-weighted-name-${letter}`)
      const weightedValue = q(`#axis-weighted-value-${letter}`)
      const percentLabel = q(`#axis-percent-${letter}`)
      const rawY = clamp(rawPoint.y - 8, yTop + 11, yBottom - 7)
      const weightedY = clamp(
        displayedWeightedY + (Math.abs(displayedWeightedY - rawPoint.y) < 20 ? 13 : -8),
        yTop + 11,
        yBottom - 7,
      )
      if (rawName && rawValue) {
        setAxisSymbolLabel(rawName, key)
        rawValue.textContent = formatNumber(selection[key], 2)
        rawName.style.display = "block"
        rawValue.style.display = "block"
        setAttributes(rawName, {x: axisPositions[key] - 10, y: rawY, "text-anchor": "end"})
        setAttributes(rawValue, {x: axisPositions[key] + 10, y: rawY, "text-anchor": "start"})
      }
      if (percentLabel) {
        percentLabel.style.display = "none"
        percentLabel.textContent = ""
      }
      if (weightedName && weightedValue) {
        const showWeightedText = !isIrvd() && axesMode && studyType === "WBV" && key !== "awz"
        weightedName.style.display = showWeightedText ? "block" : "none"
        weightedValue.style.display = showWeightedText ? "block" : "none"
        setAxisSymbolLabel(weightedName, key, `${formatNumber(factor, 1)} × `)
        weightedValue.textContent = formatNumber(calculation.weighted[key], 2)
        setAttributes(weightedName, {x: axisPositions[key] - 10, y: weightedY, "text-anchor": "end"})
        setAttributes(weightedValue, {x: axisPositions[key] + 10, y: weightedY, "text-anchor": "start"})
      }
    })

    const dominantLabel = q("#dominant-axis-label")
    if (dominantLabel) {
      if (!isIrvd() && axesMode && studyType === "WBV" && calculation.equivalent > 0) {
        const names = calculation.dominant.map(key => axisLetters[key])
        dominantLabel.textContent = names.length > 1
          ? `Axes codominants : ${names.slice(0, -1).join(", ")} et ${names.at(-1)}`
          : `Axe dominant : ${names[0] || "—"}`
      } else dominantLabel.textContent = ""
    }

    if (axesMode && studyType === "HAV") {
      const active = currentGeom()
      const activeU = isIrvd()
        ? active.parabolic_k * Math.pow(1 / irvdActionDuration(Math.max(calculation.equivalent, 0)), active.parabolic_q)
        : active.parabolic_k * Math.pow(Math.max(calculation.equivalent, 0), active.parabolic_q)
      const activePath = parabolaSegmentPath(0, -activeU)
      let cumulative = 0
      keys.forEach((key, index) => {
        const path = q(`#hav-contribution-${axisLetters[key].toLowerCase()}`)
        if (!path) return
        path.setAttribute("d", activePath)
        const share = calculation.fractions[index] * 100
        path.style.strokeDasharray = `${share} ${100 - share}`
        path.style.strokeDashoffset = String(-cumulative)
        cumulative += share
      })
      const activeBranch = q("#hav-contribution-x")
      const totalLength = activeBranch?.getTotalLength?.() || 0
      cumulative = 0
      const labelPositions = keys.map((key, index) => {
        const label = q(`#hav-label-${axisLetters[key].toLowerCase()}`)
        const percent = calculation.percent[index]
        const middle = clamp(cumulative + calculation.fractions[index] * 50, 2, 98)
        const point = totalLength > 0
          ? activeBranch.getPointAtLength(totalLength * middle / 100)
          : aeqPoint
        cumulative += calculation.fractions[index] * 100
        return {
          label,
          key,
          text: `${formatNumber(percent, 1)} %`,
          point,
          x: point.x - 10,
          y: clamp(point.y - 8, yTop + 12, yBottom - 8),
        }
      }).filter(item => item.label).sort((a, b) => a.y - b.y)
      labelPositions.forEach((item, index) => {
        if (index > 0) item.y = Math.max(item.y, labelPositions[index - 1].y + 15)
      })
      const overflow = labelPositions.length
        ? Math.max(0, labelPositions.at(-1).y - (yBottom - 8))
        : 0
      labelPositions.forEach(item => {
        item.label.textContent = item.text
        setAttributes(item.label, {
          x: item.x,
          y: item.y - overflow,
          "text-anchor": "end",
        })
        const guide = q(`#hav-guide-${axisLetters[item.key].toLowerCase()}`)
        const componentValue = selection[item.key]
        if (!guide || componentValue <= 0 || !Number.isFinite(item.point.x) || !Number.isFinite(item.point.y)) {
          setElementHidden(guide, true)
          return
        }
        const startX = axisPositions[item.key]
        const startY = axisPoint(componentValue).y
        const endX = item.point.x
        const endY = item.point.y
        const span = endX - startX
        guide.setAttribute(
          "d",
          `M ${startX} ${startY} C ${startX + span * 0.36} ${startY}, ${endX - span * 0.28} ${endY}, ${endX} ${endY}`,
        )
        setElementHidden(guide, false)
      })
      keys.forEach(key => {
        const guide = q(`#hav-guide-${axisLetters[key].toLowerCase()}`)
        if (selection[key] <= 0) setElementHidden(guide, true)
      })
    } else if (!isIrvd() && axesMode && studyType === "WBV" && wbvDominantContribution) {
      const activeU = geom.parabolic_k * Math.pow(Math.max(selection.aeq, 0), geom.parabolic_q)
      const dominantKey = calculation.dominant[0] || "awz"
      const codominant = calculation.dominant.length > 1
      wbvDominantContribution.setAttribute("d", parabolaSegmentPath(0, -activeU))
      wbvDominantContribution.style.stroke = codominant ? "#64748B" : axisColors[dominantKey]
      const branchLength = wbvDominantContribution.getTotalLength?.() || 0
      const branchMiddle = branchLength > 0
        ? wbvDominantContribution.getPointAtLength(branchLength * 0.5)
        : aeqPoint
      keys.forEach(key => {
        const guide = q(`#wbv-guide-${axisLetters[key].toLowerCase()}`)
        const weightedValue = calculation.weighted[key]
        if (!guide || !calculation.dominant.includes(key) || weightedValue <= 0 || branchLength <= 0) {
          guide?.removeAttribute("d")
          setElementHidden(guide, true)
          return
        }
        const weightedPoint = axisPoint(weightedValue)
        const startX = axisPositions[key]
        const startY = weightedPoint.y
        const endX = branchMiddle.x
        const endY = branchMiddle.y
        const span = endX - startX
        guide.setAttribute(
          "d",
          `M ${startX} ${startY} C ${startX + span * 0.36} ${startY}, ${endX - span * 0.28} ${endY}, ${endX} ${endY}`,
        )
        setElementHidden(guide, false)
      })
      if (dominantLabel && calculation.equivalent > 0) {
        setAttributes(dominantLabel, {
          x: branchMiddle.x - 14,
          y: branchMiddle.y - 12,
          "text-anchor": "end",
        })
      }
    }

    const guidance = q("#axes-guidance")
    if (guidance) {
      const guidanceMessage = axesMode && calculation.equivalent > 0
        ? axesTransientMessage : ""
      guidance.textContent = guidanceMessage
      guidance.hidden = !guidanceMessage
    }
    return calculation
  }

  function updateAria(aeq, duration) {
    const aeqControl = q("#aeq-control")
    const durationControl = q("#duration-control")
    if (aeqControl) {
      aeqControl.setAttribute(
        "aria-valuemin",
        isIrvd() ? (effectiveAxesMode() ? 0 : irvd.acceleration_min)
          : effectiveAxesMode() ? 0 : limits.aeq_min,
      )
      aeqControl.setAttribute("aria-valuemax", isIrvd() ? irvd.resultant_acceleration_max : limits.aeq_max)
      aeqControl.setAttribute("aria-valuenow", aeq)
      aeqControl.setAttribute("aria-valuetext", formatAcceleration(aeq))
    }
    activeAxisKeys().forEach(key => {
      const control = q(`#axis-control-${axisLetters[key].toLowerCase()}`)
      if (!control) return
      control.setAttribute("aria-valuemin", "0")
      control.setAttribute("aria-valuemax", axisMaximumFor(key))
      control.setAttribute("aria-valuenow", selection[key])
      control.setAttribute("aria-valuetext", `${formatNumber(selection[key], 2)} m.s⁻²`)
    })
    if (durationControl) {
      durationControl.setAttribute("aria-valuemin", limits.duration_min)
      durationControl.setAttribute("aria-valuemax", limits.duration_max)
      durationControl.setAttribute("aria-valuenow", duration)
      durationControl.setAttribute("aria-valuetext", formatDuration(duration))
    }
  }

  function updateUI() {
    updateAssessmentControl()
    updateThresholdModeControl()
    updateInputModeControl()
    const calculation = applyAxesCalculation()
    const metrics = irvdMetrics(selection)
    const aeq = isIrvd() ? metrics.acceleration : selection.aeq
    const duration = selection.duration_minutes
    const a8 = isIrvd() ? metrics.irvda : aeq * Math.sqrt(duration / data.reference_duration_minutes)
    const validResult = !isIrvd() || metrics.valid
    const safeAcceleration = isIrvd()
      ? clamp(aeq, irvd.acceleration_min, irvd.resultant_acceleration_max)
      : aeq
    const aeqPoint = parabolicAeqPoint(safeAcceleration)
    const durationPoint = parabolicDurationPoint(duration)
    const a8Point = parabolicA8Point(a8)
    const level = isIrvd() ? metrics.level : levelFor(a8)
    const color = level === "neutral" ? "#64748B" : LEVEL_COLORS[level]

    if (isIrvd()) {
      // Les branches et les graduations d'entrée restent fixes pendant le geste.
      if (resultTickKey !== `${activeAssessmentMode()}:${metrics.limitThreshold}`) rebuildResultTicks()
      updateBands()
      if (riskMapVisible) configureRiskMap()
    }

    const aeqHandle = q("#aeq-handle")
    const durationHandle = q("#duration-handle")
    const aeqControl = q("#aeq-control")
    const durationControl = q("#duration-control")
    const branchLabelY = point => point.y < yTop + 30 ? point.y + 30 : point.y - 16
    ;[aeqHandle, aeqControl].forEach(element => setAttributes(element, {cx: aeqPoint.x, cy: aeqPoint.y}))
    ;[durationHandle, durationControl].forEach(element => setAttributes(element, {cx: durationPoint.x, cy: durationPoint.y}))
    setAttributes(q("#aeq-branch-label"), {
      x: clamp(aeqPoint.x - 36, 98, xA8 - 88),
      y: branchLabelY(aeqPoint),
      "text-anchor": "end",
    })
    setAttributes(q("#duration-branch-label"), {
      x: clamp(durationPoint.x + 36, xA8 + 88, 1018),
      y: branchLabelY(durationPoint),
      "text-anchor": "start",
    })
    const aeqBranchValue = q("#aeq-branch-value")
    if (aeqBranchValue) aeqBranchValue.textContent = formatNumber(aeq, 2)
    const durationBranchLabel = q("#duration-branch-label")
    if (durationBranchLabel) durationBranchLabel.textContent = `T = ${formatDuration(duration)}`

    const aeqValue = q("#aeq-value")
    const durationValue = q("#duration-value")
    if (aeqValue && !editorDirty.aeq && !aeqValue.matches(":focus")) {
      const formatted = formatNumber(aeq, 2)
      if (aeqValue.value !== formatted) aeqValue.value = formatted
    }
    if (durationValue && !editorDirty.duration && !durationValue.matches(":focus")) {
      const formatted = formatDuration(duration)
      if (durationValue.value !== formatted) durationValue.value = formatted
    }
    const durationFeedback = q("#duration-feedback")
    if (durationFeedback && !editorDirty.duration) {
      durationFeedback.textContent = duration > 720 ? data.duration_over_12_warning : ""
      durationFeedback.classList.toggle("input-error", duration > 720)
    }
    const aeqFeedback = q("#aeq-error")
    if (aeqFeedback && !editorDirty.aeq) {
      aeqFeedback.textContent = ""
      aeqFeedback.classList.toggle("input-error", false)
    }

    const relationCurve = q("#relation-curve")
    if (relationCurve) {
      const path = `M ${aeqPoint.x} ${aeqPoint.y} L ${durationPoint.x} ${durationPoint.y}`
      relationCurve.setAttribute("d", path)
      relationCurve.style.stroke = color
      setElementHidden(relationCurve, !validResult)
    }

    const resultPoint = q("#result-point")
    if (resultPoint) {
      setAttributes(resultPoint, {cx: a8Point.x, cy: a8Point.y})
      resultPoint.style.fill = color
      setElementHidden(resultPoint, !validResult)
    }
    setElementHidden(q("#a8-bands"), !validResult)
    setElementHidden(q("#a8-threshold-names"), !validResult)

    const resultCard = q("#result-card")
    if (resultCard) {
      resultCard.classList.remove("level-green", "level-orange", "level-red", "level-neutral")
      resultCard.classList.add(`level-${level}`)
    }
    const resultValue = q("#result-value")
    const resultValueSecondary = q("#result-value-secondary")
    if (resultValue) {
      resultValue.classList.remove("is-primary", "is-secondary")
      if (isIrvd() && validResult) setHtmlIrvdMetric(resultValue, "A", formatNumber(metrics.irvda, 2))
      else resultValue.textContent = isIrvd() ? "IRVD — hors domaine" : formatAcceleration(a8)
    }
    if (resultValueSecondary) {
      resultValueSecondary.classList.remove("is-primary", "is-secondary")
      setElementHidden(resultValueSecondary, !isIrvd() || !validResult)
      if (isIrvd() && validResult) {
        setHtmlIrvdMetric(resultValueSecondary, "L", formatNumber(metrics.irvdl, 2))
        const limitIsPrimary = level === "red"
        resultValue?.classList.add(limitIsPrimary ? "is-secondary" : "is-primary")
        resultValueSecondary.classList.add(limitIsPrimary ? "is-primary" : "is-secondary")
      } else {
        resultValueSecondary.textContent = ""
      }
    }
    setElementHidden(q("#irvd-secondary-results"), true)
    const resultMessage = q("#result-message")
    if (resultMessage) {
      resultMessage.classList.remove("level-green", "level-orange", "level-red", "level-neutral")
      resultMessage.classList.add(`level-${level}`)
      resultMessage.style.borderColor = color
    }
    const neutralText = "Renseignez une accélération RMS non pondérée appartenant au domaine de validité du modèle IRVD."
    const activeLevelText = isIrvd()
      ? validResult ? irvd.level_texts[level] : neutralText
      : levelText(level)
    const [primaryMessage, actionMessage = ""] = activeLevelText.split("\\n\\n")
    const messagePrimary = q("#result-message-primary")
    const messageAction = q("#result-message-action")
    setTextWithBreaks(messagePrimary, primaryMessage)
    setTextWithBreaks(messageAction, actionMessage)
    updateThresholdReferences(aeq, duration, a8, aeqPoint, durationPoint)
    if (!isIrvd() || riskMapVisible) updateRiskMap(aeq, duration, a8, color)
    updateAxesVisuals(aeqPoint)
    updateAria(aeq, duration)
  }

  function commitSelection() {
    const comparedKeys = [
      "assessment_mode", "input_mode", "irvd_input_mode", "irvd_a_direct",
      "aeq", "equivalent_aeq",
      "awx", "awy", "awz", "irvd_ax", "irvd_ay", "irvd_az", "duration_minutes",
    ]
    const unchanged = comparedKeys.every(key => selection[key] === lastCommitted[key])
    if (unchanged) return
    lastCommitted = { ...selection }
    try {
      window.sessionStorage.setItem(data.storage_key, JSON.stringify(selection))
      window.sessionStorage.setItem(data.input_mode_storage_key, selection.input_mode)
      window.sessionStorage.setItem(
        data.irvd_input_mode_storage_key,
        selection.irvd_input_mode,
      )
      window.sessionStorage.setItem(data.assessment_mode_storage_key, selection.assessment_mode)
    } catch (_error) {
      // Le composant reste fonctionnel si le stockage de session est indisponible.
    }
    setStateValue("selection", { ...selection })
  }

  function setAdvancedStatus(message, isError = false) {
    const status = q("#advanced-action-status")
    if (!status) return
    status.textContent = message
    status.classList.toggle("input-error", isError)
  }

  function resetSimulation() {
    const inputMode = selection.input_mode
    const irvdInputMode = selection.irvd_input_mode
    const assessmentMode = selection.assessment_mode
    selection = isIrvd()
      ? normalizedSelection({...selection, irvd_input_mode: irvdInputMode,
          irvd_a_direct: 2, irvd_ax: 0, irvd_ay: 0, irvd_az: 0,
          duration_minutes: limits.duration_min, assessment_mode: assessmentMode})
      : normalizedSelection({...data.reset_selection, input_mode: inputMode,
          assessment_mode: assessmentMode, irvd_ax: selection.irvd_ax,
          irvd_ay: selection.irvd_ay, irvd_az: selection.irvd_az})
    if (effectiveAxesMode()) applyAxesCalculation()
    axesTransientMessage = ""
    Object.keys(editorDirty).forEach(key => { editorDirty[key] = false })
    qa(".input-feedback, .axis-feedback").forEach(element => {
      element.textContent = ""
      element.classList.remove("input-error")
    })
    updateUI()
    commitSelection()
    setAdvancedStatus("Simulation réinitialisée.")
  }

  function inlineComputedSvgStyles(source, clone) {
    const properties = [
      "color", "fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity",
      "stroke-dasharray", "stroke-dashoffset", "stroke-linecap", "stroke-linejoin",
      "opacity", "display", "font-family", "font-size", "font-style", "font-weight",
      "letter-spacing", "text-anchor", "paint-order", "filter",
    ]
    const sourceNodes = [source, ...source.querySelectorAll("*")]
    const cloneNodes = [clone, ...clone.querySelectorAll("*")]
    sourceNodes.forEach((node, index) => {
      const target = cloneNodes[index]
      if (!target) return
      const computed = getComputedStyle(node)
      const inline = properties
        .map(property => `${property}:${computed.getPropertyValue(property)}`)
        .join(";")
      target.setAttribute("style", `${target.getAttribute("style") || ""};${inline}`)
    })
  }

  function replaceForeignObjectsForExport(clone) {
    const svgNamespace = "http://www.w3.org/2000/svg"
    const a8 = a8Acceleration(selection) * Math.sqrt(selection.duration_minutes / data.reference_duration_minutes)
    const metrics = irvdMetrics(selection)
    const activeAcceleration = isIrvd() ? metrics.acceleration : a8Acceleration(selection)
    const exportLevel = isIrvd() && metrics.valid ? metrics.level : levelFor(a8)
    const levelColor = exportLevel === "neutral" ? "#64748B" : LEVEL_COLORS[exportLevel]
    const valueFor = foreignObject => {
      if (foreignObject.id === "aeq-editor") return formatNumber(activeAcceleration, 2)
      if (foreignObject.id === "duration-editor") return formatDuration(selection.duration_minutes)
      if (foreignObject.id === "result-card-fo") return isIrvd() && metrics.valid
        ? `IRVDA ${formatNumber(metrics.irvda, 2)} · IRVDL ${formatNumber(metrics.irvdl, 2)}`
        : `${formatNumber(a8, 2)} m.s⁻²`
      const inputId = foreignObject.querySelector("input")?.id || ""
      const key = inputId.replace("-value", "")
      const resolvedKey = isIrvd() && a8AxisKeys.includes(key)
        ? irvdAxisKeys[a8AxisKeys.indexOf(key)]
        : key
      return activeAxisKeys().includes(resolvedKey) ? formatNumber(selection[resolvedKey], 2) : ""
    }
    const svgNode = (name, attributes = {}) => {
      const node = document.createElementNS(svgNamespace, name)
      Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, String(value)))
      return node
    }

    clone.querySelectorAll("foreignObject").forEach(foreignObject => {
      const x = Number(foreignObject.getAttribute("x") || 0)
      const y = Number(foreignObject.getAttribute("y") || 0)
      const width = Number(foreignObject.getAttribute("width") || 0)
      const height = Number(foreignObject.getAttribute("height") || 0)
      const isResult = foreignObject.id === "result-card-fo"
      const isMainEditor = foreignObject.id === "aeq-editor" || foreignObject.id === "duration-editor"
      const boxY = y + (isResult ? 0 : 3)
      const boxHeight = isResult ? height : Math.min(42, Math.max(30, height - 12))
      const group = svgNode("g", {
        "font-family": "-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
      })
      group.appendChild(svgNode("rect", {
        x, y: boxY, width, height: boxHeight, rx: isResult ? 10 : 7,
        fill: isResult ? "#FFFFFF" : "#F8FAFC",
        stroke: isResult ? levelColor : "#CBD5E1",
        "stroke-width": isResult ? 2.2 : 1.2,
      }))
      const value = svgNode("text", {
        x: x + width / 2,
        y: boxY + boxHeight / 2 + (isResult ? 7 : 5),
        "text-anchor": "middle",
        fill: isResult ? levelColor : "#12355B",
        "font-size": isResult ? 24 : (isMainEditor ? 14 : 11),
        "font-weight": isResult ? 760 : 700,
      })
      value.textContent = valueFor(foreignObject)
      group.appendChild(value)
      if (!isResult) {
        const minus = svgNode("text", {
          x: x + (isMainEditor ? 18 : 9), y: boxY + boxHeight / 2 + 5,
          "text-anchor": "middle", fill: "#0F6B8D", "font-size": isMainEditor ? 17 : 11,
          "font-weight": 750,
        })
        minus.textContent = "−"
        const plus = minus.cloneNode(false)
        plus.setAttribute("x", String(x + width - (isMainEditor ? 18 : 9)))
        plus.textContent = "+"
        group.append(minus, plus)
      }
      foreignObject.replaceWith(group)
    })
  }

  async function nomogramPngBlob() {
    const clone = svg.cloneNode(true)
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg")
    clone.setAttribute("xmlns:xhtml", "http://www.w3.org/1999/xhtml")
    inlineComputedSvgStyles(svg, clone)
    clone.querySelectorAll(".interaction-zone, .handle-control, .axis-interaction-zone, .axis-control")
      .forEach(element => element.remove())
    replaceForeignObjectsForExport(clone)
    const viewBox = svg.viewBox.baseVal
    clone.setAttribute("width", String(viewBox.width))
    clone.setAttribute("height", String(viewBox.height))
    const markup = new XMLSerializer().serializeToString(clone)
    const sourceUrl = URL.createObjectURL(new Blob([markup], {type: "image/svg+xml;charset=utf-8"}))
    try {
      const image = new Image()
      image.src = sourceUrl
      await image.decode()
      const scale = 2
      const canvas = document.createElement("canvas")
      canvas.width = Math.ceil(viewBox.width * scale)
      canvas.height = Math.ceil(viewBox.height * scale)
      const context = canvas.getContext("2d")
      if (!context) throw new Error("Rendu de l’image indisponible.")
      context.fillStyle = "#FFFFFF"
      context.fillRect(0, 0, canvas.width, canvas.height)
      context.drawImage(image, 0, 0, canvas.width, canvas.height)
      return await new Promise((resolve, reject) => {
        canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("Création PNG impossible.")), "image/png")
      })
    } finally {
      URL.revokeObjectURL(sourceUrl)
    }
  }

  async function copyNomogramImage() {
    if (!navigator.clipboard?.write || typeof ClipboardItem === "undefined") {
      throw new Error("La copie d’image n’est pas disponible dans ce navigateur.")
    }
    const blob = await nomogramPngBlob()
    await navigator.clipboard.write([new ClipboardItem({"image/png": blob})])
  }

  function exportExcelWorkbook() {
    const a8 = a8Acceleration(selection) * Math.sqrt(selection.duration_minutes / data.reference_duration_minutes)
    const calculation = axesCalculation(selection)
    const metrics = irvdMetrics(selection)
    const rows = isIrvd() ? [
      ["Domaine", "HAV"],
      ["Profil", "IRVD"],
      ["ax", formatNumber(selection.irvd_ax, 2)],
      ["ay", formatNumber(selection.irvd_ay, 2)],
      ["az", formatNumber(selection.irvd_az, 2)],
      ["Accélération résultante a", formatNumber(metrics.acceleration, 2)],
      ["T", formatDuration(selection.duration_minutes)],
      ["Durée (minutes)", String(selection.duration_minutes)],
      ["TA (heures)", formatNumber(metrics.ta, 6)],
      ["TL (heures)", formatNumber(metrics.tl, 6)],
      ["IRVDA", formatNumber(metrics.irvda, 6)],
      ["IRVDL", formatNumber(metrics.irvdl, 6)],
      ["Niveau", metrics.valid ? metrics.level : "Hors domaine expérimental"],
      ["Statut", "ISO/WD 5349-5 — projet de travail du 17/02/2026"],
    ] : [
      ["Domaine", studyType],
      ["Mode de saisie", selection.input_mode === "axes" ? "Accélérations pondérées par axe" : "Accélération équivalente"],
      [accelerationSymbol, formatNumber(selection.aeq, 2)],
      ["T", formatDuration(selection.duration_minutes)],
      ["Durée (minutes)", String(selection.duration_minutes)],
      ["A(8)", formatNumber(a8, 2)],
      ["Niveau", levelFor(a8)],
    ]
    if (!isIrvd() && selection.input_mode === "axes") {
      rows.push(["awx", formatNumber(selection.awx, 2)])
      rows.push(["awy", formatNumber(selection.awy, 2)])
      rows.push(["awz", formatNumber(selection.awz, 2)])
      if (studyType === "WBV") {
        rows.push([calculation.dominant.length > 1 ? "Axes codominants" : "Axe dominant", calculation.dominant.map(key => axisLetters[key]).join(", ")])
      }
    }
    const escapeXml = value => String(value)
      .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;")
    const body = rows.map(row => `<Row>${row.map(value => `<Cell><Data ss:Type="String">${escapeXml(value)}</Data></Cell>`).join("")}</Row>`).join("")
    const workbook = `<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet ss:Name="${isIrvd() ? "IRVD" : "Nomogramme A8"}"><Table>${body}</Table></Worksheet></Workbook>`
    const url = URL.createObjectURL(new Blob([workbook], {type: "application/vnd.ms-excel;charset=utf-8"}))
    const link = document.createElement("a")
    link.href = url
    link.download = isIrvd() ? "nomogramme_IRVD_hav.xls" : `nomogramme_A8_${studyType.toLowerCase()}.xls`
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 0)
  }

  function parseAccelerationEditor(
    text,
    allowZero = false,
    maximum = limits.aeq_max,
    minimum = limits.aeq_min,
  ) {
    const normalized = String(text ?? "").trim().replace(",", ".")
    if (!normalized || !/^\\d+(?:\\.\\d+)?$/.test(normalized)) {
      throw new Error("Saisissez une valeur numérique positive.")
    }
    const value = Number(normalized)
    if (!Number.isFinite(value) || value < 0 || (!allowZero && value === 0)) {
      throw new Error(allowZero ? "La valeur doit être finie et positive ou nulle." : "La valeur doit être finie et positive.")
    }
    const quantized = Math.floor(value * 100 + 0.5 + 1e-12) / 100
    if (!allowZero && quantized < minimum) {
      throw new Error(`La valeur minimale est ${formatNumber(minimum, 2)}.`)
    }
    if (quantized > maximum + 1e-12) {
      throw new Error(`Maximum compatible avec l’échelle : ${formatNumber(maximum, 2)}.`)
    }
    return quantized
  }

  function parseDurationEditor(text) {
    const normalized = String(text ?? "").trim().replace(",", ".")
    if (!normalized) throw new Error(data.duration_format_error)
    let totalMinutes = null
    let match = normalized.match(/^(\\d+(?:\\.\\d+)?)\\s*(?:min|mn|minute|minutes)$/i)
    if (match) totalMinutes = Math.round(Number(match[1]))
    if (totalMinutes === null) {
      match = normalized.match(/^(\\d+)\\s*(?::|h)\\s*(\\d*)$/i)
      if (match) totalMinutes = Number(match[1]) * 60 + Number(match[2] || 0)
    }
    if (totalMinutes === null && /^\\d+(?:\\.\\d+)?$/.test(normalized)) {
      totalMinutes = Math.round(Number(normalized) * 60)
    }
    if (!Number.isFinite(totalMinutes)) throw new Error(data.duration_format_error)
    totalMinutes = Math.floor(totalMinutes / limits.duration_step + 0.5 + 1e-12) * limits.duration_step
    if (totalMinutes < limits.duration_min) throw new Error("La durée minimale est 00:05.")
    return totalMinutes
  }

  function validateEditor(kind) {
    const axisKind = activeAxisKeys().includes(kind)
    const domKind = axisKind ? axisDomKey(kind) : kind
    const input = q(kind === "aeq" ? "#aeq-value" : kind === "duration" ? "#duration-value" : `#${domKind}-value`)
    const feedback = q(kind === "aeq" ? "#aeq-error" : kind === "duration" ? "#duration-feedback" : `#${domKind}-error`)
    if (!input) return
    try {
      if (kind === "aeq") {
        const parsedValue = parseAccelerationEditor(
          input.value,
          false,
          isIrvd() ? irvd.resultant_acceleration_max : limits.aeq_max,
          isIrvd() ? irvd.acceleration_min : limits.aeq_min,
        )
        const value = isIrvd() ? Math.floor(parsedValue * 10 + 0.5 + 1e-12) / 10 : parsedValue
        selection = isIrvd()
          ? {...selection, irvd_a_direct: clamp(
              value,
              irvd.acceleration_min,
              irvd.resultant_acceleration_max,
            )}
          : {...selection, aeq: value, equivalent_aeq: value}
      } else if (kind === "duration") {
        selection = {...selection, duration_minutes: parseDurationEditor(input.value)}
      } else {
        const parsedValue = parseAccelerationEditor(input.value, true, axisMaximumFor(kind))
        selection = {
          ...selection,
          [kind]: isIrvd()
            ? Math.floor(parsedValue * 10 + 0.5 + 1e-12) / 10
            : parsedValue,
        }
        axesTransientMessage = ""
      }
      editorDirty[kind] = false
      if (feedback) {
        feedback.textContent = kind === "duration" && selection.duration_minutes > 720
          ? data.duration_over_12_warning : ""
        feedback.classList.toggle("input-error", kind === "duration" && selection.duration_minutes > 720)
      }
      updateUI()
      commitSelection()
    } catch (error) {
      editorDirty[kind] = false
      selection = {...lastCommitted}
      input.value = kind === "aeq" ? formatNumber(selection.aeq, 2)
        : kind === "duration" ? formatDuration(selection.duration_minutes)
        : formatNumber(selection[kind], 2)
      if (feedback) {
        feedback.textContent = error instanceof Error ? error.message : "Saisie invalide."
        feedback.classList.add("input-error")
      }
      updateUI()
    }
  }

  function setIndex(kind, index) {
    if (kind === "aeq") {
      if (isIrvd()) {
        const next = clamp(
          index,
          Math.round(irvd.acceleration_min * 10),
          Math.round(irvd.resultant_acceleration_max * 10),
        )
        selection = {...selection, irvd_a_direct: next / 10}
      } else {
        const next = clamp(index, limits.aeq_index_min, limits.aeq_index_max)
        selection = {...selection, aeq: next / 10, equivalent_aeq: next / 10}
      }
      const feedback = q("#aeq-error")
      if (feedback) feedback.textContent = ""
    } else if (kind === "duration") {
      const next = clamp(index, limits.duration_index_min, limits.duration_index_max)
      selection = {...selection, duration_minutes: next * limits.duration_step}
      const feedback = q("#duration-feedback")
      if (feedback) {
        feedback.textContent = selection.duration_minutes > 720 ? data.duration_over_12_warning : ""
        feedback.classList.toggle("input-error", selection.duration_minutes > 720)
      }
    } else if (activeAxisKeys().includes(kind)) {
      const axisMaximum = axisMaximumFor(kind)
      const axisIndexMaximum = Math.floor(axisMaximum * 10 + 1e-10)
      const next = clamp(index, 0, axisIndexMaximum)
      const previousEquivalent = axesCalculation(selection).equivalent
      selection = {...selection, [kind]: next / 10}
      const calculation = axesCalculation(selection)
      const changedAxisDominates = calculation.dominant.includes(kind)
      axesTransientMessage = index > axisIndexMaximum
        ? `Maximum de l’échelle atteint pour ${kind}.`
        : studyType === "WBV" && !changedAxisDominates &&
        Math.abs(calculation.equivalent - previousEquivalent) < 1e-12
        ? `Cet axe reste inférieur à l’axe dominant ; ${accelerationSymbol} ne change pas.`
        : ""
    }
    updateUI()
  }

  function pointInSvg(event, targetSvg = svg) {
    const point = targetSvg.createSVGPoint()
    point.x = event.clientX
    point.y = event.clientY
    const matrix = targetSvg.getScreenCTM()
    return matrix ? point.matrixTransform(matrix.inverse()) : { x: 0, y: yBottom }
  }

  function findScrollContainer(element) {
    let current = element
    const visited = new Set()
    while (current && !visited.has(current)) {
      visited.add(current)
      if (current instanceof Element) {
        const style = window.getComputedStyle(current)
        if (/(auto|scroll)/.test(style.overflowY) && current.scrollHeight > current.clientHeight) {
          return current
        }
      }
      const nodeRoot = current.getRootNode ? current.getRootNode() : null
      current = current.parentElement || (nodeRoot instanceof ShadowRoot ? nodeRoot.host : null)
    }
    return document.scrollingElement
  }

  function closestParabolaAbscissa(point, lower, upper) {
    const active = currentGeom()
    const scaleX = active.parabolic_scale_x ?? active.parabolic_scale
    const scaleY = active.parabolic_scale_y ?? active.parabolic_scale
    const mathX = (point.x - active.parabolic_center_x) / scaleX
    const mathY = (yBottom - point.y) / scaleY
    const distanceSquared = value => {
      const dx = value - mathX
      const dy = value * value - mathY
      return dx * dx + dy * dy
    }
    let low = lower
    let high = upper
    for (let iteration = 0; iteration < 30; iteration += 1) {
      const left = low + (high - low) / 3
      const right = high - (high - low) / 3
      if (distanceSquared(left) <= distanceSquared(right)) high = right
      else low = left
    }
    return (low + high) / 2
  }

  function invertIrvdActionDuration(targetHours) {
    if (targetHours >= irvdActionDuration(0)) return 0
    if (targetHours <= irvdActionDuration(irvd.resultant_acceleration_max)) {
      return irvd.resultant_acceleration_max
    }
    let low = 0
    let high = irvd.resultant_acceleration_max
    for (let index = 0; index < 70; index += 1) {
      const middle = (low + high) / 2
      if (irvdActionDuration(middle) > targetHours) low = middle
      else high = middle
    }
    return (low + high) / 2
  }

  function invertIrvdThresholdDuration(targetHours, kind) {
    const durationFunction = kind === "limit" ? irvdLimitDuration : irvdActionDuration
    const lowerValue = durationFunction(irvd.acceleration_min)
    const upperValue = durationFunction(irvd.resultant_acceleration_max)
    if (targetHours > lowerValue || targetHours < upperValue) {
      throw new Error("Aucune solution IRVD dans le domaine expérimental.")
    }
    let low = irvd.acceleration_min
    let high = irvd.resultant_acceleration_max
    for (let index = 0; index < 70; index += 1) {
      const middle = (low + high) / 2
      if (durationFunction(middle) > targetHours) low = middle
      else high = middle
    }
    return (low + high) / 2
  }

  function updateFromPointer(kind, event) {
    if (kind === "risk") {
      const point = pointInSvg(event, riskSvg)
      const acceleration = clamp(
        riskMinAcceleration() +
          (point.x - risk.left) / (risk.right - risk.left) * riskAccelerationSpan(),
        isIrvd() ? irvd.acceleration_min : limits.aeq_min,
        risk.maxAcceleration,
      )
      const hours = clamp(
        (risk.bottom - point.y) / (risk.bottom - risk.top) * risk.maxHours,
        limits.duration_min / 60,
        risk.maxHours,
      )
      if (isIrvd()) {
        if (effectiveAxesMode()) {
          selection = {
            ...selection,
            duration_minutes: clamp(Math.round(hours * 60), limits.duration_min, limits.duration_max),
          }
        } else {
          selection = {
            ...selection,
            irvd_a_direct: clamp(
              Math.round(acceleration * 10) / 10,
              irvd.acceleration_min,
              irvd.resultant_acceleration_max,
            ),
            duration_minutes: clamp(Math.round(hours * 60), limits.duration_min, limits.duration_max),
          }
        }
      } else selection = selection.input_mode === "axes"
        ? {...selection, duration_minutes: clamp(Math.round(hours * 60), limits.duration_min, limits.duration_max)}
        : {
            ...selection,
            aeq: clamp(Math.round(acceleration * 100) / 100, limits.aeq_min, limits.aeq_max),
            equivalent_aeq: clamp(Math.round(acceleration * 100) / 100, limits.aeq_min, limits.aeq_max),
            duration_minutes: clamp(Math.round(hours * 60), limits.duration_min, limits.duration_max),
          }
      updateUI()
      return
    }
    const point = pointInSvg(event, svg)
    if (kind === "aeq") {
      if (effectiveAxesMode()) return
      const active = currentGeom()
      const abscissa = closestParabolaAbscissa(
        point,
        -active.parabolic_max_abscissa,
        -active.parabolic_min_left_abscissa,
      )
      const value = isIrvd()
        ? invertIrvdActionDuration(
            1 / Math.pow(
              Math.max(-abscissa / active.parabolic_k, 1e-12),
              1 / active.parabolic_q,
            ),
          )
        : Math.pow(-abscissa / active.parabolic_k, 1 / active.parabolic_q)
      selection = isIrvd()
        ? {...selection, irvd_a_direct: clamp(
            Math.round(value * 10) / 10,
            irvd.acceleration_min,
            irvd.resultant_acceleration_max,
          )}
        : {
            ...selection,
            aeq: clamp(Math.round(value * 100) / 100, limits.aeq_min, limits.aeq_max),
            equivalent_aeq: clamp(Math.round(value * 100) / 100, limits.aeq_min, limits.aeq_max),
          }
      updateUI()
    } else if (activeAxisKeys().includes(kind)) {
      const active = currentGeom()
      const minimumIrvdPoint = isIrvd() ? parabolicAeqPoint(irvd.acceleration_min) : null
      let value
      if (isIrvd() && point.y >= minimumIrvdPoint.y) {
        const ratio = clamp(
          (yBottom - point.y) / Math.max(yBottom - minimumIrvdPoint.y, 1e-9),
          0,
          1,
        )
        value = ratio * irvd.acceleration_min
      } else {
        const mathY = Math.max(
          0,
          (yBottom - point.y) / (active.parabolic_scale_y ?? active.parabolic_scale),
        )
        const u = Math.sqrt(mathY)
        value = isIrvd()
          ? invertIrvdActionDuration(1 / Math.pow(Math.max(u / active.parabolic_k, 1e-12), 1 / active.parabolic_q))
          : Math.pow(u / active.parabolic_k, 1 / active.parabolic_q)
      }
      const axisMaximum = axisMaximumFor(kind)
      const previousEquivalent = axesCalculation(selection).equivalent
      selection = {...selection, [kind]: clamp(
        Math.round(value * (isIrvd() ? 10 : 100)) / (isIrvd() ? 10 : 100),
        0,
        axisMaximum,
      )}
      const calculation = axesCalculation(selection)
      axesTransientMessage = value > axisMaximum + 1e-12
        ? `Maximum de l’échelle atteint pour ${kind}.`
        : studyType === "WBV" && !calculation.dominant.includes(kind) &&
        Math.abs(calculation.equivalent - previousEquivalent) < 1e-12
        ? `Cet axe reste inférieur à l’axe dominant ; ${accelerationSymbol} ne change pas.`
        : ""
      updateUI()
    } else {
      const active = currentGeom()
      const abscissa = closestParabolaAbscissa(
        point,
        active.parabolic_min_right_abscissa,
        active.parabolic_max_abscissa,
      )
      const minutes = isIrvd()
        ? 60 * Math.pow(abscissa * active.parabolic_k, 1 / active.parabolic_q)
        : data.reference_duration_minutes * Math.pow(
            abscissa * active.parabolic_k,
            2 / active.parabolic_q,
          )
      selection = {
        ...selection,
        duration_minutes: clamp(Math.round(minutes), limits.duration_min, limits.duration_max),
      }
      updateUI()
    }
  }

  function restorePointerScroll(pointer) {
    if (!pointer) return
    const scrollingElement = pointer.scrollingElement
    if (scrollingElement) {
      scrollingElement.scrollLeft = pointer.scrollLeft
      scrollingElement.scrollTop = pointer.scrollTop
    } else {
      window.scrollTo(pointer.scrollLeft, pointer.scrollTop)
    }
  }

  function pointerDown(event) {
    const target = event.currentTarget
    const kind = target.dataset.input
    if (!kind || activePointer) return
    event.preventDefault()
    const scrollingElement = findScrollContainer(target)
    target.setPointerCapture(event.pointerId)
    activePointer = {
      target,
      kind,
      pointerId: event.pointerId,
      scrollingElement,
      scrollLeft: scrollingElement ? scrollingElement.scrollLeft : window.scrollX,
      scrollTop: scrollingElement ? scrollingElement.scrollTop : window.scrollY,
    }
    if (kind === "risk" || activeAxisKeys().includes(kind)) target.focus({preventScroll: true})
    updateFromPointer(kind, event)
    restorePointerScroll(activePointer)
  }

  function pointerMove(event) {
    if (!activePointer || activePointer.pointerId !== event.pointerId) return
    event.preventDefault()
    if (isIrvd()) {
      // Un seul rendu par image ; le dernier mouvement reste prioritaire.
      pendingPointerEvent = {clientX: event.clientX, clientY: event.clientY}
      if (pointerFrame === null) pointerFrame = requestAnimationFrame(() => {
        pointerFrame = null
        if (!activePointer || !pendingPointerEvent) return
        updateFromPointer(activePointer.kind, pendingPointerEvent)
        pendingPointerEvent = null
        restorePointerScroll(activePointer)
      })
      return
    }
    updateFromPointer(activePointer.kind, event)
    restorePointerScroll(activePointer)
  }

  function pointerUp(event) {
    if (!activePointer || activePointer.pointerId !== event.pointerId) return
    event.preventDefault()
    if (pointerFrame !== null) cancelAnimationFrame(pointerFrame)
    pointerFrame = null
    pendingPointerEvent = null
    const completedPointer = activePointer
    updateFromPointer(completedPointer.kind, event)
    restorePointerScroll(completedPointer)
    if (completedPointer.target.hasPointerCapture(event.pointerId)) {
      completedPointer.target.releasePointerCapture(event.pointerId)
    }
    activePointer = null
    commitSelection()
    if (scrollRestoreFrame !== null) cancelAnimationFrame(scrollRestoreFrame)
    scrollRestoreFrame = requestAnimationFrame(() => {
      restorePointerScroll(completedPointer)
      scrollRestoreFrame = null
    })
  }

  function pointerCancel(event) {
    if (!activePointer || activePointer.pointerId !== event.pointerId) return
    if (pointerFrame !== null) cancelAnimationFrame(pointerFrame)
    pointerFrame = null
    pendingPointerEvent = null
    const cancelledPointer = activePointer
    if (cancelledPointer.target.hasPointerCapture(event.pointerId)) {
      cancelledPointer.target.releasePointerCapture(event.pointerId)
    }
    activePointer = null
    selection = { ...lastCommitted }
    updateUI()
    restorePointerScroll(cancelledPointer)
  }

  function step(kind, delta) {
    const scaled = kind === "aeq"
      ? (isIrvd() ? selection.irvd_a_direct : selection.aeq) * 10
      : kind === "duration" ? selection.duration_minutes / limits.duration_step
      : selection[kind] * 10
    const index = delta > 0
      ? Math.floor(scaled + 1e-10) + 1
      : Math.ceil(scaled - 1e-10) - 1
    setIndex(kind, index)
  }

  function keyDown(event) {
    const kind = event.currentTarget.dataset.input
    if (kind === "risk") {
      if (event.key === "ArrowRight" && !effectiveAxesMode()) step("aeq", 1)
      else if (event.key === "ArrowLeft" && !effectiveAxesMode()) step("aeq", -1)
      else if (event.key === "ArrowUp") step("duration", 1)
      else if (event.key === "ArrowDown") step("duration", -1)
      else if (event.key === "Home") {
        selection = isIrvd()
          ? effectiveAxesMode()
            ? {...selection, duration_minutes: limits.duration_min}
            : {...selection, irvd_a_direct: irvd.acceleration_min,
                duration_minutes: limits.duration_min}
          : effectiveAxesMode()
          ? {...selection, duration_minutes: limits.duration_min}
          : {
              ...selection,
              ...selectionFromIndices(limits.aeq_index_min, limits.duration_index_min),
              equivalent_aeq: limits.aeq_index_min / 10,
            }
        updateUI()
      } else if (event.key === "End") {
        selection = isIrvd()
          ? effectiveAxesMode()
            ? {...selection, duration_minutes: limits.duration_index_max * limits.duration_step}
            : {...selection, irvd_a_direct: irvd.resultant_acceleration_max,
                duration_minutes: limits.duration_index_max * limits.duration_step}
          : effectiveAxesMode()
          ? {...selection, duration_minutes: limits.duration_index_max * limits.duration_step}
          : {...selection, ...selectionFromIndices(limits.aeq_index_max, limits.duration_index_max), equivalent_aeq: limits.aeq_index_max / 10}
        updateUI()
      } else return
      event.preventDefault()
      keyboardDirty.risk = true
      return
    }
    if (event.key === "ArrowUp" || event.key === "ArrowRight") step(kind, 1)
    else if (event.key === "ArrowDown" || event.key === "ArrowLeft") step(kind, -1)
    else if (event.key === "Home") setIndex(
      kind,
      kind === "aeq"
        ? isIrvd() ? Math.round(irvd.acceleration_min * 10) : limits.aeq_index_min
        : kind === "duration" ? limits.duration_index_min : 0,
    )
    else if (event.key === "End") setIndex(
      kind,
      kind === "duration" ? limits.duration_index_max
        : activeAxisKeys().includes(kind) ? Math.floor(axisMaximumFor(kind) * 10 + 1e-10)
        : isIrvd() ? Math.round(irvd.resultant_acceleration_max * 10)
        : limits.aeq_index_max,
    )
    else return
    event.preventDefault()
    keyboardDirty[kind] = true
  }

  function finishKeyboard(event) {
    const kind = event.currentTarget.dataset.input
    if (!keyboardDirty[kind]) return
    keyboardDirty[kind] = false
    commitSelection()
  }

  qa("[data-input]").forEach(target => {
    listen(target, "pointerdown", pointerDown)
    listen(target, "pointermove", pointerMove)
    listen(target, "pointerup", pointerUp)
    listen(target, "pointercancel", pointerCancel)
    if (target.classList.contains("handle-control") ||
        target.classList.contains("axis-control") ||
        target.classList.contains("risk-point-control")) {
      listen(target, "keydown", keyDown)
      listen(target, "keyup", finishKeyboard)
      listen(target, "blur", finishKeyboard)
    }
  })

  ;[
    ["aeq", q("#aeq-value")], ["duration", q("#duration-value")],
    ["awx", q("#awx-value")], ["awy", q("#awy-value")], ["awz", q("#awz-value")],
  ].forEach(([kind, input]) => {
    if (!input) return
    listen(input, "input", () => {
      const resolvedKind = a8AxisKeys.includes(kind) && isIrvd()
        ? irvdAxisKeys[a8AxisKeys.indexOf(kind)] : kind
      editorDirty[resolvedKind] = true
      const feedback = q(kind === "aeq" ? "#aeq-error" : kind === "duration" ? "#duration-feedback" : `#${kind}-error`)
      if (feedback) feedback.textContent = ""
    })
    listen(input, "keydown", event => {
      const resolvedKind = a8AxisKeys.includes(kind) && isIrvd()
        ? irvdAxisKeys[a8AxisKeys.indexOf(kind)] : kind
      if (event.key === "Enter") {
        event.preventDefault()
        validateEditor(resolvedKind)
        input.blur()
      } else if (event.key === "Escape") {
        event.preventDefault()
        editorDirty[resolvedKind] = false
        selection = {...lastCommitted}
        updateUI()
        input.blur()
      }
    })
    listen(input, "blur", () => {
      const resolvedKind = a8AxisKeys.includes(kind) && isIrvd()
        ? irvdAxisKeys[a8AxisKeys.indexOf(kind)] : kind
      if (editorDirty[resolvedKind]) validateEditor(resolvedKind)
    })
  })

  qa("button[data-step-kind]").forEach(button => {
    listen(button, "pointerdown", event => event.stopPropagation())
    listen(button, "click", event => {
      event.preventDefault()
      event.stopPropagation()
      step(button.dataset.stepKind, Number(button.dataset.delta))
      if (buttonTimer !== null) clearTimeout(buttonTimer)
      buttonTimer = setTimeout(() => {
        buttonTimer = null
        commitSelection()
      }, 180)
    })
    listen(button, "blur", () => {
      if (buttonTimer !== null) {
        clearTimeout(buttonTimer)
        buttonTimer = null
        commitSelection()
      }
    })
  })

  qa("[data-threshold-mode]").forEach(button => {
    listen(button, "click", event => {
      event.preventDefault()
      thresholdReferenceMode = button.dataset.thresholdMode
      try {
        window.sessionStorage.setItem(thresholdModeStorageKey, thresholdReferenceMode)
      } catch (_error) {
        // La commande reste utilisable si le stockage de session est indisponible.
      }
      updateThresholdModeControl()
      updateUI()
    })
  })

  qa("[data-map-visible]").forEach(button => {
    listen(button, "click", event => {
      event.preventDefault()
      riskMapVisible = button.dataset.mapVisible === "true"
      try {
        window.sessionStorage.setItem(riskMapStorageKey, String(riskMapVisible))
      } catch (_error) {
        // La préférence reste locale au rendu si le stockage de session est indisponible.
      }
      updateRiskMapControl()
      updateUI()
    })
  })

  listen(q("#reset-selection"), "click", event => {
    event.preventDefault()
    resetSimulation()
  })

  listen(q("#copy-nomogram"), "click", async event => {
    event.preventDefault()
    setAdvancedStatus("Préparation de l’image…")
    try {
      await copyNomogramImage()
      setAdvancedStatus("Image copiée dans le presse-papiers.")
    } catch (_error) {
      setAdvancedStatus("La copie de l’image a échoué dans ce navigateur.", true)
    }
  })

  const exportExcelButton = q("#export-excel")
  const exportExcelHandler = event => {
    event.preventDefault()
    try {
      exportExcelWorkbook()
      setAdvancedStatus("Export Excel préparé.")
    } catch (error) {
      setAdvancedStatus(error instanceof Error ? error.message : "Export impossible.", true)
    }
  }
  if (exportExcelButton) {
    exportExcelButton.onclick = exportExcelHandler
    cleanups.push(() => {
      if (exportExcelButton.onclick === exportExcelHandler) exportExcelButton.onclick = null
    })
  }

  qa("[data-input-mode]").forEach(button => {
    listen(button, "click", event => {
      event.preventDefault()
      if (isIrvd()) {
        const nextMode = button.dataset.inputMode === "axes" ? "axes" : "direct"
        if (nextMode === selection.irvd_input_mode) {
          return
        }
        axesTransientMessage = ""
        selection = {
          ...selection,
          irvd_input_mode: nextMode,
          input_mode: nextMode === "axes" ? "axes" : "equivalent",
        }
        updateUI()
        commitSelection()
        return
      }
      const nextMode = validMode(button.dataset.inputMode)
      if (nextMode === selection.input_mode) {
        return
      }
      axesTransientMessage = ""
      if (nextMode === "equivalent") {
        selection = {
          ...selection,
          input_mode: nextMode,
          irvd_input_mode: "direct",
          aeq: selection.equivalent_aeq,
          dominant_axes: [],
        }
      } else {
        selection = {...selection, input_mode: nextMode, irvd_input_mode: "axes"}
        applyAxesCalculation()
      }
      updateUI()
      commitSelection()
    })
  })

  qa("[data-assessment-mode]").forEach(button => {
    listen(button, "click", event => {
      event.preventDefault()
      if (studyType !== "HAV") return
      const nextAssessment = button.dataset.assessmentMode === "irvd" ? "irvd" : "a8"
      if (nextAssessment === selection.assessment_mode) return
      const axesMode = effectiveAxesMode()
      selection = {
        ...selection,
        assessment_mode: nextAssessment,
        input_mode: axesMode ? "axes" : "equivalent",
        irvd_input_mode: axesMode ? "axes" : "direct",
      }
      axesTransientMessage = ""
      configureStaticGeometry()
      rebuildTicks()
      updateBands()
      configureRiskMap()
      updateUI()
      commitSelection()
    })
  })

  const advancedSettings = q("#advanced-settings")
  const advancedSettingsSummary = q("#advanced-settings-summary")
  if (advancedSettings && advancedSettingsSummary) {
    listen(advancedSettings, "toggle", () => {
      advancedSettingsSummary.setAttribute("aria-expanded", String(advancedSettings.open))
    })
  }
  listen(root, "pointerdown", event => {
    if (advancedSettings?.open && !advancedSettings.contains(event.target)) {
      advancedSettings.removeAttribute("open")
    }
  })
  listen(root, "keydown", event => {
    if (event.key !== "Escape") return
    if (advancedSettings?.open) {
      event.preventDefault()
      advancedSettings.removeAttribute("open")
      advancedSettingsSummary?.focus()
    }
  })

  configureStaticGeometry()
  rebuildTicks()
  updateBands()
  configureRiskMap()
  updateThresholdModeControl()
  updateRiskMapControl()
  updateUI()
  if (restoredSelection || restoredInputMode) commitSelection()

  return () => {
    if (buttonTimer !== null) clearTimeout(buttonTimer)
    if (pointerFrame !== null) cancelAnimationFrame(pointerFrame)
    if (scrollRestoreFrame !== null) cancelAnimationFrame(scrollRestoreFrame)
    cleanups.forEach(cleanup => cleanup())
  }
}
"""


_NOMOGRAM_COMPONENT = st.components.v2.component(
    "vibcalc_nomogramme_a8_wbv_v44",
    html=NOMOGRAM_HTML,
    css=NOMOGRAM_CSS,
    js=NOMOGRAM_JS,
    isolate_styles=True,
)


def render_nomogram(
    aeq_default: float = 2.0,
    duration_default_min: int = 120,
    *,
    study_type: str = STUDY_WBV,
    input_mode_default: str = INPUT_MODE_EQUIVALENT,
    axes_default: Mapping[str, float] | Sequence[float] | None = None,
    input_mode_storage_key: str | None = None,
    assessment_mode_default: str = ASSESSMENT_A8,
    assessment_mode_storage_key: str | None = None,
    key: str | None = None,
    show_header: bool = True,
) -> dict[str, object]:
    """Affiche un nomogramme HAV/WBV et renvoie la dernière sélection validée."""

    study = study_parameters(study_type)
    if key is None:
        key = f"nomogramme-a8-{study_type.lower()}"
    if not isinstance(key, str) or not key.strip():
        raise ValueError("La clé du composant doit être une chaîne non vide.")
    if not isinstance(show_header, bool):
        raise TypeError("show_header doit être un booléen.")
    if input_mode_storage_key is None:
        input_mode_storage_key = f"vibcalc-nomogram-input-mode-{key}"
    if not isinstance(input_mode_storage_key, str) or not input_mode_storage_key.strip():
        raise ValueError("La clé de persistance du mode doit être une chaîne non vide.")
    if assessment_mode_storage_key is None:
        assessment_mode_storage_key = f"vibcalc-nomogram-assessment-mode-v1-{key}"
    if not isinstance(assessment_mode_storage_key, str) or not assessment_mode_storage_key.strip():
        raise ValueError("La clé de persistance de l’évaluation doit être une chaîne non vide.")

    default_aeq, default_duration = _validate_defaults(
        aeq_default,
        duration_default_min,
        study_type,
    )
    default_input_mode = _validate_input_mode(input_mode_default)
    default_assessment_mode = _validate_assessment_mode(
        assessment_mode_default,
        study_type,
        assessment_mode_default,
    )
    default_axes = _validate_axes_default(axes_default, default_aeq, study_type)
    action_value = float(study["action"])
    limit_value = float(study["limit"])
    action, limit = _validate_thresholds(
        action_value,
        limit_value,
        require_representable=False,
    )
    a8_min = float(study["a8_min"])
    if not (a8_min <= action < limit):
        raise ValueError("Les seuils doivent appartenir à la plage représentable de A(8).")

    persisted_key = f"{key}--persisted-selection"
    component_state = st.session_state.get(key, {})
    has_component_selection = (
        isinstance(component_state, Mapping) and "selection" in component_state
    ) or getattr(component_state, "selection", None) is not None
    if not has_component_selection:
        component_state = {"selection": st.session_state.get(persisted_key)}
    selection = _validated_selection(
        component_state,
        default_aeq,
        default_duration,
        study_type,
        fallback_input_mode=default_input_mode,
        fallback_axes=default_axes,
        fallback_assessment_mode=default_assessment_mode,
    )
    st.session_state[persisted_key] = dict(selection)
    selected_acceleration = float(selection["aeq"])
    selected_duration = int(selection["duration_minutes"])
    display = display_scale_parameters(selected_acceleration, selected_duration, study_type)
    acceleration_max = float(study["acceleration_max"])
    duration_max = float(display["duration_max_minutes"])
    a8_max = acceleration_max * sqrt(duration_max / REFERENCE_DURATION_MINUTES)
    parabola = parabolic_parameters(study_type, acceleration_max, duration_max)
    irvd_parabola = irvd_parabolic_parameters(duration_max)
    risk_map = risk_map_display_parameters(selected_acceleration, selected_duration, study_type)
    reset_axis_value = (
        float(study["acceleration_min"]) if study_type == STUDY_HAV else 0.0
    )
    reset_selection = {
        "assessment_mode": str(selection["assessment_mode"]),
        "input_mode": default_input_mode,
        "aeq": float(study["acceleration_min"]),
        "equivalent_aeq": float(study["acceleration_min"]),
        "awx": reset_axis_value,
        "awy": reset_axis_value,
        "awz": reset_axis_value,
        "duration_minutes": DURATION_MINUTES_MIN,
        "dominant_axes": [],
        "irvd_ax": 0.0,
        "irvd_ay": 0.0,
        "irvd_az": 0.0,
        "irvd_input_mode": IRVD_INPUT_MODE_DIRECT,
        "irvd_a_direct": 2.0,
    }

    def persist_component_selection() -> None:
        current_state = st.session_state.get(key)
        if isinstance(current_state, Mapping):
            current_selection = current_state.get("selection")
        else:
            current_selection = getattr(current_state, "selection", None)
        if isinstance(current_selection, Mapping):
            st.session_state[persisted_key] = dict(current_selection)

    component_result = _NOMOGRAM_COMPONENT(
        key=key,
        data={
            "selection": selection,
            "reset_selection": reset_selection,
            "storage_key": f"vibcalc-nomogram-selection-{key}",
            "input_mode_storage_key": input_mode_storage_key,
            "assessment_mode_storage_key": assessment_mode_storage_key,
            "irvd_input_mode_storage_key": f"vibcalc-nomogram-irvd-input-mode-v1-{key}",
            "show_header": show_header,
            "study_type": study_type,
            "acceleration_symbol": study["symbol"],
            "axis_colors": AXIS_COLORS,
            "wbv_axis_factors": WBV_AXIS_FACTORS,
            "reference_duration_minutes": REFERENCE_DURATION_MINUTES,
            "geometry": {
                "parabolic_center_x": PARABOLIC_CENTER_X,
                "parabolic_left_label_x": PARABOLIC_LEFT_LABEL_X,
                "parabolic_right_label_x": PARABOLIC_RIGHT_LABEL_X,
                "parabolic_q": PARABOLIC_Q,
                "parabolic_k": parabola["k"],
                "parabolic_scale": parabola["scale"],
                "parabolic_max_abscissa": parabola["max_abscissa"],
                "parabolic_min_left_abscissa": parabola["k"]
                * float(study["acceleration_min"]) ** PARABOLIC_Q,
                "parabolic_min_right_abscissa": parabola["k"] ** -1
                * (DURATION_MINUTES_MIN / REFERENCE_DURATION_MINUTES)
                ** (PARABOLIC_Q / 2.0),
                "y_top": SVG_Y_TOP,
                "y_bottom": SVG_Y_BOTTOM,
            },
            "irvd": {
                "acceleration_min": IRVD_ACCELERATION_MIN,
                "acceleration_max": IRVD_ACCELERATION_MAX,
                "component_acceleration_max": IRVD_COMPONENT_ACCELERATION_MAX,
                "resultant_acceleration_max": IRVD_RESULTANT_ACCELERATION_MAX,
                "acceleration_step": IRVD_ACCELERATION_STEP,
                "acceleration_ticks": list(IRVD_ACCELERATION_TICKS),
                "component_ticks": list(IRVD_COMPONENT_TICKS),
                "irvda_ticks": list(IRVDA_TICK_VALUES),
                "reference_duration_hours": IRVD_REFERENCE_DURATION_HOURS,
                "working_draft_status": "",
                "geometry": {
                    "exponent": IRVD_PARABOLIC_R,
                    "k": irvd_parabola["k"],
                    "scale_x": irvd_parabola["scale_x"],
                    "scale_y": irvd_parabola["scale_y"],
                    "max_abscissa": irvd_parabola["max_abscissa"],
                    "min_left_abscissa": irvd_parabola["k"]
                    * (
                        IRVD_REFERENCE_DURATION_HOURS
                        / irvd_action_duration_hours(IRVD_ACCELERATION_MIN)
                    ) ** IRVD_PARABOLIC_R,
                    "min_right_abscissa": irvd_parabola["k"] ** -1
                    * ((DURATION_MINUTES_MIN / 60.0) / IRVD_REFERENCE_DURATION_HOURS)
                    ** IRVD_PARABOLIC_R,
                },
                "level_texts": {
                    LEVEL_GREEN: (
                        "Niveau d’Action non atteint.\n\n"
                        "Le seuil associé à 20 % de sténose à 15 ans n’est pas atteint.\n"
                        "Maintenir les mesures de prévention et surveiller l’évolution de l’exposition."
                    ),
                    LEVEL_ORANGE: (
                        "Niveau d’Action atteint ou dépassé.\n\n"
                        "Le seuil associé à 20 % de sténose à 15 ans est atteint.\n"
                        "Réduire l’accélération et la durée d’exposition, organiser des pauses "
                        "et renforcer la surveillance."
                    ),
                    LEVEL_RED: (
                        "Niveau Limite atteint ou dépassé.\n\n"
                        "Le seuil associé à 20 % de sténose à 12 ans est atteint.\n"
                        "Mettre en œuvre sans délai des mesures techniques et organisationnelles "
                        "pour réduire fortement l’exposition."
                    ),
                },
            },
            "limits": {
                "aeq_min": study["acceleration_min"],
                "aeq_max": acceleration_max,
                "aeq_index_min": study["acceleration_index_min"],
                "aeq_index_max": int(round(acceleration_max * 10)),
                "duration_min": DURATION_MINUTES_MIN,
                "duration_max": duration_max,
                "duration_step": DURATION_STEP_MINUTES,
                "duration_index_min": DURATION_INDEX_MIN,
                "duration_index_max": int(round(duration_max / DURATION_STEP_MINUTES)),
                "a8_min": a8_min,
                "a8_max": a8_max,
            },
            "acceleration_tick_step": bounded_tick_step(acceleration_max, 10),
            "duration_tick_step": bounded_tick_step(duration_max / 60.0, 9) * 60.0,
            "thresholds": {"action": action, "limit": limit},
            "duration_labels": list(DURATION_LABEL_MINUTES),
            "a8_ticks": list(dynamic_a8_tick_values(a8_max)),
            "level_texts": LEVEL_TEXTS,
            "duration_format_error": SIMPLE_DURATION_FORMAT_ERROR_MESSAGE,
            "duration_over_12_warning": DURATION_OVER_12_WARNING,
            "risk_map": {
                **risk_map,
                "acceleration_tick_step": float(risk_map["acceleration_max"]) / 20.0,
                "duration_tick_step_hours": 1.0
                if float(risk_map["duration_max_hours"]) <= 12.0
                else bounded_tick_step(float(risk_map["duration_max_hours"]), 10),
            },
        },
        default={"selection": selection},
        on_selection_change=persist_component_selection,
        width="stretch",
        height="content",
    )

    result_selection = _validated_selection(
        {"selection": getattr(component_result, "selection", None)},
        selected_acceleration,
        selected_duration,
        study_type,
        fallback_input_mode=default_input_mode,
        fallback_axes=default_axes,
        fallback_assessment_mode=str(selection["assessment_mode"]),
        fallback_irvd_axes={
            "irvd_ax": float(selection["irvd_ax"]),
            "irvd_ay": float(selection["irvd_ay"]),
            "irvd_az": float(selection["irvd_az"]),
        },
        fallback_irvd_input_mode=str(selection["irvd_input_mode"]),
        fallback_irvd_direct=float(selection["irvd_a_direct"]),
    )
    st.session_state[persisted_key] = dict(result_selection)
    aeq = float(result_selection["aeq"])
    duration_minutes = int(result_selection["duration_minutes"])
    a8_value = calculate_a8(aeq, duration_minutes, study_type)
    input_mode = str(result_selection["input_mode"])
    awx = float(result_selection["awx"])
    awy = float(result_selection["awy"])
    awz = float(result_selection["awz"])
    wbv_axes = wbv_equivalent_from_axes(awx, awy, awz) if study_type == STUDY_WBV else None
    hav_axes = hav_axis_contributions(awx, awy, awz) if study_type == STUDY_HAV else None
    irvd_ax = float(result_selection["irvd_ax"])
    irvd_ay = float(result_selection["irvd_ay"])
    irvd_az = float(result_selection["irvd_az"])
    irvd_input_mode = str(result_selection["irvd_input_mode"])
    irvd_a_direct = float(result_selection["irvd_a_direct"])
    irvd_acceleration = (
        irvd_resultant_acceleration(irvd_ax, irvd_ay, irvd_az)
        if irvd_input_mode == IRVD_INPUT_MODE_AXES
        else irvd_a_direct
    )
    irvd_valid = (
        study_type == STUDY_HAV
        and IRVD_ACCELERATION_MIN
        <= irvd_acceleration
        <= IRVD_RESULTANT_ACCELERATION_MAX
    )
    irvd_metrics = calculate_irvd_from_resultant(
        irvd_acceleration,
        duration_minutes,
    )
    return {
        "aeq": aeq,
        "acceleration": aeq,
        "acceleration_symbol": study["symbol"],
        "study_type": study_type,
        "duration_minutes": duration_minutes,
        "a8": a8_value,
        "level": classify_a8(a8_value, action, limit),
        "input_mode": input_mode,
        "awx": awx,
        "awy": awy,
        "awz": awz,
        "dominant_axes": list(wbv_axes["dominant_axes"]) if wbv_axes else [],
        "axis_contributions_percent": dict(hav_axes["percent"]) if hav_axes else {},
        "assessment_mode": str(result_selection["assessment_mode"]),
        "irvd_ax": irvd_ax,
        "irvd_ay": irvd_ay,
        "irvd_az": irvd_az,
        "irvd_input_mode": irvd_input_mode,
        "irvd_a_direct": irvd_a_direct,
        "irvd_acceleration": irvd_acceleration,
        "irvda": float(irvd_metrics["irvda"]),
        "irvdl": float(irvd_metrics["irvdl"]),
        "irvd_action_duration_hours": float(irvd_metrics["ta_hours"]),
        "irvd_limit_duration_hours": float(irvd_metrics["tl_hours"]),
        "irvd_level": str(irvd_metrics["level"]) if irvd_valid else None,
        "irvd_valid": irvd_valid,
    }

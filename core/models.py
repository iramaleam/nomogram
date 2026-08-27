"""Modèles de données du domaine vibration.

Ce module ne dépend volontairement ni de Streamlit ni d'un format de fichier.
"""

from dataclasses import dataclass, field
from typing import Optional


STUDY_HAV = "HAV"
STUDY_WBV = "WBV"


@dataclass(frozen=True)
class ExposureLine:
    description: str
    study_type: str
    acceleration_ms2: float
    duration_hours: float
    axis: Optional[str] = None


@dataclass(frozen=True)
class AxisResult:
    x: float
    y: float
    z: float
    dominant_axis: str
    a8: float


@dataclass(frozen=True)
class LineResult:
    description: str
    a8: float
    contribution_percent: float
    duration_hours: float
    acceleration_ms2: float
    ax_ms2: Optional[float] = None
    ay_ms2: Optional[float] = None
    az_ms2: Optional[float] = None
    a8_x: Optional[float] = None
    a8_y: Optional[float] = None
    a8_z: Optional[float] = None


@dataclass(frozen=True)
class StudyResult:
    study_type: str
    global_a8: float
    action_value: float
    limit_value: float
    line_results: list[LineResult] = field(default_factory=list)
    dominant_axis: Optional[str] = None
    axis_results: Optional[AxisResult] = None

    @property
    def status(self) -> str:
        if self.global_a8 >= self.limit_value:
            return "limit"
        if self.global_a8 >= self.action_value:
            return "action"
        return "ok"

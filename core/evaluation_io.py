"""Import/export JSON .vib pour les évaluations VibCalc."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any


APP_NAME = "VibCalc"
SCHEMA_VERSION = "1"
COMPATIBLE_SCHEMA_VERSIONS = {SCHEMA_VERSION, "1.0"}


class VibImportError(ValueError):
    """Erreur contrôlée d'import .vib affichable à l'utilisateur."""


def current_timestamp() -> datetime:
    return datetime.now().replace(microsecond=0)


def build_vib_payload(
    *,
    domain: str,
    tool: str,
    tool_label: str,
    inputs: dict[str, Any],
    created_at: datetime | None = None,
) -> dict[str, Any]:
    timestamp = created_at or current_timestamp()
    return {
        "app": APP_NAME,
        "schema_version": SCHEMA_VERSION,
        "created_at": timestamp.isoformat(timespec="seconds"),
        "domain": domain,
        "tool": tool,
        "tool_label": tool_label,
        "inputs": inputs,
    }


def vib_payload_to_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def vib_filename(tool_label: str, domain: str, *, created_at: datetime | None = None) -> str:
    timestamp = created_at or current_timestamp()
    safe_tool_label = " ".join(str(tool_label).replace("/", " ").replace("\\", " ").split())
    return f"{timestamp:%Y-%m-%d - %H-%M-%S} - {domain} - {safe_tool_label}.vib"


def read_vib_file(uploaded_file: Any) -> dict[str, Any]:
    try:
        raw = uploaded_file.getvalue() if hasattr(uploaded_file, "getvalue") else uploaded_file.read()
        text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
        payload = json.loads(text)
    except Exception as exc:
        raise VibImportError("Le fichier importé n’est pas une évaluation VibCalc valide.") from exc
    if not isinstance(payload, dict):
        raise VibImportError("Le fichier importé n’est pas une évaluation VibCalc valide.")
    return payload


def validate_vib_container(payload: dict[str, Any]) -> None:
    if payload.get("app") != APP_NAME:
        raise VibImportError("Ce fichier ne semble pas être une sauvegarde VibCalc valide.")
    if str(payload.get("schema_version", "")) not in COMPATIBLE_SCHEMA_VERSIONS:
        raise VibImportError("Cette version de fichier n’est pas compatible avec cette version de VibCalc.")


def vib_created_at_display(payload: dict[str, Any]) -> str:
    created_at = payload.get("created_at")
    if not created_at:
        return "Date de création non disponible"
    try:
        timestamp = datetime.fromisoformat(str(created_at))
    except ValueError:
        return str(created_at)
    return timestamp.strftime("%d/%m/%Y à %H:%M")


def validate_vib_payload(
    payload: dict[str, Any],
    *,
    expected_domain: str,
    expected_tool: str,
    expected_tool_label: str,
) -> dict[str, Any]:
    validate_vib_container(payload)

    domain = payload.get("domain")
    if domain != expected_domain:
        displayed_domain = domain if domain in {"HAV", "WBV"} else "inconnu"
        raise VibImportError(
            f"Ce fichier correspond au domaine {displayed_domain} et ne peut pas être chargé dans le domaine courant."
        )

    tool = payload.get("tool")
    if tool != expected_tool:
        tool_label = payload.get("tool_label") or tool or "inconnu"
        raise VibImportError(
            f"Ce fichier correspond à l’outil {tool_label} et ne peut pas être chargé dans {expected_tool_label}."
        )

    inputs = payload.get("inputs", {})
    if not isinstance(inputs, dict):
        raise VibImportError("Le fichier importé n’est pas une évaluation VibCalc valide.")
    return inputs

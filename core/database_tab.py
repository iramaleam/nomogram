"""Prototype autonome de comparaison de deux bases d'émission vibratoire."""

from __future__ import annotations

from io import BytesIO
from math import ceil, exp, lgamma, log
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from core.evaluation_io import (
    build_vib_payload,
    current_timestamp,
    vib_filename,
    vib_payload_to_bytes,
)
from core.print_pdf import render_print_pdf_button

BASE_DIR = Path(__file__).resolve().parent.parent / "database"
DATA_SOURCES = {
    "Colphy (France)": BASE_DIR / "colphy.xlsx",
    "UMU (Suède)": BASE_DIR / "umu.xlsx",
    "INSST (Espagne)": BASE_DIR / "insst.xlsx",
    "NIOSH (États-Unis)": BASE_DIR / "niosh.xlsx",
    "Stoydata (Danemark)": BASE_DIR / "stoydata.xlsx",
    "INAIL (Italie)": BASE_DIR / "inail.xlsx",
}
ALL_SOURCES_SEPARATED_LABEL = "Toutes les bases - séparées"
ALL_SOURCES_FUSED_LABEL = "Toutes les bases - fusionnées"
OTHER_SOURCES_SEPARATED_LABEL = "Autres bases - séparées"
OTHER_SOURCES_FUSED_LABEL = "Autres bases - fusionnées"
ALL_SOURCES_LABEL = ALL_SOURCES_SEPARATED_LABEL
NO_COMPLEMENT_LABEL = "Aucune"
SOURCE_OPTIONS = list(DATA_SOURCES) + [ALL_SOURCES_SEPARATED_LABEL, ALL_SOURCES_FUSED_LABEL]
VALUE_TYPE_OPTIONS = ["Mesure réalisée en entreprise", "Valeur déclarée fabricant"]
VALUE_TYPE_FILTERS = {
    "Mesure réalisée en entreprise": "Émission mesurée",
    "Valeur déclarée fabricant": "Valeur déclarée",
}
DOMAIN = {
    "HAV": {"sheet": "hav_a", "bin_width": 0.5, "subtitle": "Vibrations main-bras"},
    "WBV": {"sheet": "wbv_a", "bin_width": 0.1, "subtitle": "Vibrations corps entier"},
}
UNIT = "m.s⁻²"
A_COLOR = "#176B87"
B_COLOR = "#7157A5"
SOURCE_COLORS = {
    "Colphy (France)": A_COLOR,
    "UMU (Suède)": B_COLOR,
    "INSST (Espagne)": "#4C78A8",
    "NIOSH (États-Unis)": "#59A14F",
    "Stoydata (Danemark)": "#9C755F",
    "INAIL (Italie)": "#F28E2B",
}
INK = "#252A31"
SECONDARY = "#69727D"
FIT_COLOR = "#59636E"
ENTERED_VALUE_COLOR = "#111111"
PLOT_WIDTH = 900
DATABASE_EXPORT_TOOL = "bases_de_donnees"
DATABASE_EXPORT_TOOL_LABEL = "Bases de données"


def render_database_vib_save_button(domain: str, inputs: dict) -> None:
    export_timestamp = current_timestamp()
    key = f"database_export_vib_{domain}"
    payload = build_vib_payload(
        domain=domain,
        tool=DATABASE_EXPORT_TOOL,
        tool_label=DATABASE_EXPORT_TOOL_LABEL,
        inputs=inputs,
        created_at=export_timestamp,
    )
    st.markdown(
        f"""
        <style>
        .st-key-{key} button {{
            height: 38px;
            border-radius: 0.5rem;
            border: 1px solid rgba(49, 51, 63, 0.2);
            background: #ffffff;
            color: rgb(49, 51, 63);
            font-size: 0.95rem;
            font-weight: 400;
            line-height: 1;
            padding: 0 0.75rem;
        }}
        .st-key-{key} button:hover {{
            border-color: rgba(49, 51, 63, 0.35);
            background: #f7f9fc;
            color: rgb(49, 51, 63);
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.download_button(
        "Sauvegarder",
        data=vib_payload_to_bytes(payload),
        file_name=vib_filename(DATABASE_EXPORT_TOOL_LABEL, domain, created_at=export_timestamp),
        mime="application/json",
        key=key,
        help="Télécharger les données saisies dans un fichier .vib.",
        width="stretch",
    )


@st.cache_data(show_spinner=False)
def load_source_emissions(path: str, domain: str, source: str, value_type: str = "Mesure réalisée en entreprise") -> pd.DataFrame:
    if not Path(path).exists():
        raise FileNotFoundError(f"Le fichier de données demandé est introuvable : {Path(path).name}")

    expected_value_type = VALUE_TYPE_FILTERS.get(value_type, VALUE_TYPE_FILTERS["Mesure réalisée en entreprise"])
    workbook = pd.ExcelFile(path)
    expected_new_columns = {
        "hav ou wbv",
        "type de machine",
        "emission mesurée ou valeur déclarée",
        "acceleration",
    }
    data = None
    for sheet_name in workbook.sheet_names:
        candidate = pd.read_excel(path, sheet_name=sheet_name)
        if expected_new_columns.issubset(set(candidate.columns)):
            candidate = candidate.copy()
            candidate = candidate[
                candidate["hav ou wbv"].astype("string").str.strip().str.upper() == domain
            ]
            candidate = candidate[
                candidate["emission mesurée ou valeur déclarée"].astype("string").str.strip()
                == expected_value_type
            ]
            data = candidate.rename(
                columns={"type de machine": "machine", "acceleration": "emission"}
            )[["machine", "emission"]].copy()
            break

    if data is None:
        if expected_value_type != "Émission mesurée":
            raise ValueError(f"Aucune donnée valide n’est disponible pour {source} et le domaine {domain}.")
        cfg = DOMAIN[domain]
        raw = pd.read_excel(path, sheet_name=cfg["sheet"], usecols=["machine", "a"])
        data = raw.rename(columns={"a": "emission"}).copy()

    data["machine"] = data["machine"].astype("string").str.strip()
    data["emission"] = pd.to_numeric(data["emission"], errors="coerce")
    data = data.dropna(subset=["machine", "emission"])
    data = data[(data["machine"] != "") & (data["emission"] >= 0)]
    data["source"] = source
    data["type_valeur"] = value_type
    if data.empty:
        raise ValueError(f"Aucune donnée valide n’est disponible pour {source} et le domaine {domain}.")
    return data.reset_index(drop=True)


def available_source_names(domain: str, value_type: str) -> list[str]:
    available: list[str] = []
    for source, path in DATA_SOURCES.items():
        try:
            data = load_source_emissions(str(path), domain, source, value_type)
        except (FileNotFoundError, ValueError):
            continue
        if not data.empty:
            available.append(source)
    return available


def selected_source_names(
    primary_source: str,
    complementary_source: str = NO_COMPLEMENT_LABEL,
    available_sources: list[str] | None = None,
) -> list[str]:
    source_pool = list(available_sources) if available_sources is not None else list(DATA_SOURCES)
    if primary_source in (ALL_SOURCES_SEPARATED_LABEL, ALL_SOURCES_FUSED_LABEL):
        return source_pool
    sources = [primary_source] if primary_source in source_pool else []
    if complementary_source in (
        ALL_SOURCES_FUSED_LABEL,
        OTHER_SOURCES_SEPARATED_LABEL,
        OTHER_SOURCES_FUSED_LABEL,
    ):
        sources.extend(source for source in source_pool if source not in sources)
    elif complementary_source != NO_COMPLEMENT_LABEL and complementary_source in source_pool and complementary_source not in sources:
        sources.append(complementary_source)
    return sources


def source_display_specs(
    primary_source: str,
    complementary_source: str,
    available_sources: list[str],
) -> list[tuple[str, list[str], bool]]:
    """Décrit les distributions à afficher : label, sources incluses, fusion ou non."""
    source_pool = list(available_sources)
    if primary_source == ALL_SOURCES_SEPARATED_LABEL:
        return [(source, [source], False) for source in source_pool]
    if primary_source == ALL_SOURCES_FUSED_LABEL:
        return [(ALL_SOURCES_FUSED_LABEL, source_pool, True)] if source_pool else []
    if primary_source not in source_pool:
        return []

    if complementary_source == NO_COMPLEMENT_LABEL:
        return [(primary_source, [primary_source], False)]
    if complementary_source in source_pool:
        return [
            (primary_source, [primary_source], False),
            (complementary_source, [complementary_source], False),
        ]

    other_sources = [source for source in source_pool if source != primary_source]
    if complementary_source == OTHER_SOURCES_SEPARATED_LABEL:
        return [(primary_source, [primary_source], False)] + [
            (source, [source], False) for source in other_sources
        ]
    if complementary_source == OTHER_SOURCES_FUSED_LABEL:
        specs = [(primary_source, [primary_source], False)]
        if other_sources:
            specs.append((OTHER_SOURCES_FUSED_LABEL, other_sources, True))
        return specs
    if complementary_source == ALL_SOURCES_FUSED_LABEL:
        return [(ALL_SOURCES_FUSED_LABEL, source_pool, True)] if source_pool else []
    return [(primary_source, [primary_source], False)]


def display_mode_label(primary_source: str, complementary_source: str) -> str:
    if primary_source == ALL_SOURCES_SEPARATED_LABEL:
        return "affichage : toutes les bases séparées"
    if primary_source == ALL_SOURCES_FUSED_LABEL:
        return "affichage : toutes les bases fusionnées"
    if complementary_source == OTHER_SOURCES_SEPARATED_LABEL:
        return f"affichage : {primary_source} + autres bases séparées"
    if complementary_source == OTHER_SOURCES_FUSED_LABEL:
        return f"affichage : {primary_source} + autres bases fusionnées"
    if complementary_source == ALL_SOURCES_FUSED_LABEL:
        return f"affichage : {primary_source} + toutes les bases fusionnées"
    if complementary_source != NO_COMPLEMENT_LABEL:
        return f"affichage : {primary_source} + {complementary_source}"
    return f"affichage : {primary_source}"


def collect_database_evaluation_inputs(domain: str) -> dict:
    return {
        "value_type": st.session_state.get(
            f"database_entered_value_type_{domain}",
            VALUE_TYPE_OPTIONS[0],
        ),
        "primary_source": st.session_state.get(f"database_primary_source_{domain}"),
        "complementary_source": st.session_state.get(
            f"database_complementary_source_{domain}",
            NO_COMPLEMENT_LABEL,
        ),
        "machine": st.session_state.get(f"database_machine_{domain}"),
        "entered_acceleration": st.session_state.get(
            f"database_entered_acceleration_{domain}",
            "",
        ),
    }


def load_emissions(
    source_selection: str | list[str],
    domain: str,
    value_type: str = "Mesure réalisée en entreprise",
    complementary_source: str = NO_COMPLEMENT_LABEL,
    available_sources: list[str] | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    frames: list[pd.DataFrame] = []
    warnings: list[str] = []
    sources = (
        source_selection
        if isinstance(source_selection, list)
        else selected_source_names(source_selection, complementary_source, available_sources)
    )
    for source in sources:
        try:
            frames.append(load_source_emissions(str(DATA_SOURCES[source]), domain, source, value_type))
        except FileNotFoundError as exc:
            warnings.append(str(exc))
        except (KeyError, ValueError) as exc:
            warnings.append(str(exc))
    if not frames:
        return pd.DataFrame(columns=["machine", "emission", "source"]), warnings
    return pd.concat(frames, ignore_index=True), warnings


def parse_optional_nonnegative(text: object) -> tuple[float | None, str | None]:
    raw = str(text).strip().replace(",", ".")
    if not raw:
        return None, None
    try:
        value = float(raw)
    except ValueError:
        return None, "Saisissez un nombre positif, avec un point ou une virgule."
    if not np.isfinite(value) or value < 0:
        return None, "La valeur négative ou non finie a été ignorée."
    return value, None


def machine_values(data: pd.DataFrame, machine: str, source: str | None = None) -> np.ndarray:
    mask = data["machine"] == machine
    if source is not None:
        mask = mask & (data["source"] == source)
    return data.loc[mask, "emission"].to_numpy(dtype=float)


def empirical_percentile(values: np.ndarray, value: float) -> float:
    """Rang médian des égalités : (strictement inférieurs + 0,5 égaux) / n."""
    x = np.asarray(values, dtype=float)
    return float((np.sum(x < value) + 0.5 * np.sum(x == value)) / x.size * 100)


def summary(values: np.ndarray, machine: str) -> pd.DataFrame:
    q = np.quantile(values, [0.05, 0.25, 0.50, 0.75, 0.95])
    return pd.DataFrame([dict(machine=machine, n=len(values), p05=q[0], p25=q[1], median=q[2], mean=float(np.mean(values)), p75=q[3], p95=q[4])])


def robust_upper_bound(values: np.ndarray) -> float | None:
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    if x.size < 4:
        return None
    q1, q3 = np.quantile(x, [0.25, 0.75])
    iqr = q3 - q1
    if not np.isfinite(iqr) or iqr <= 0:
        return None
    upper = q3 + 3 * iqr
    return float(upper) if np.isfinite(upper) else None


def split_usual_and_extreme_values(values: np.ndarray) -> tuple[np.ndarray, np.ndarray, float | None]:
    x = np.asarray(values, dtype=float)
    upper = robust_upper_bound(x)
    if upper is None:
        return x, np.asarray([], dtype=float), None
    usual = x[x <= upper]
    extreme = x[x > upper]
    if usual.size == 0:
        return x, np.asarray([], dtype=float), None
    return usual, extreme, upper


def histogram(values: np.ndarray, width: float, axis_max: float) -> pd.DataFrame:
    # Classes fixes [k*w, (k+1)*w[, ancrées à zéro.
    edges = np.arange(0, axis_max + width * 1.001, width)
    if edges[-1] < axis_max:
        edges = np.append(edges, edges[-1] + width)
    counts, edges = np.histogram(values, bins=edges)
    return pd.DataFrame({
        "lower": edges[:-1], "upper": edges[1:], "count": counts,
        "percentage": counts / len(values) * 100,
    })


def gamma_parameters(values: np.ndarray) -> tuple[float, float]:
    """Ajustement Gamma à origine nulle par moments, robuste et sans dépendance SciPy."""
    x = np.asarray(values, dtype=float)
    positive = x[np.isfinite(x) & (x > 0)]
    if positive.size < 10 or np.ptp(positive) <= 0:
        raise ValueError("Données insuffisantes pour l'ajustement Gamma.")
    mean = float(positive.mean())
    variance = float(positive.var(ddof=1))
    if not np.isfinite(mean) or mean <= 0 or not np.isfinite(variance) or variance <= 0:
        raise ValueError("Variance nulle.")
    shape = mean * mean / variance
    scale = variance / mean
    if not np.isfinite(shape) or shape <= 0 or not np.isfinite(scale) or scale <= 0:
        raise ValueError("Paramètres Gamma non calculables.")
    return shape, scale


def gamma_density(grid: np.ndarray, shape: float, scale: float) -> np.ndarray:
    result = np.zeros_like(grid, dtype=float)
    mask = grid > 0
    z = grid[mask]
    result[mask] = np.exp((shape - 1) * np.log(z) - z / scale - lgamma(shape) - shape * log(scale))
    return result


def gamma_data(values: np.ndarray, axis_max: float, bin_width: float, *, bootstrap: int = 120) -> tuple[pd.DataFrame, pd.DataFrame]:
    grid = np.linspace(max(axis_max / 1500, 1e-7), axis_max, 600)
    try:
        shape, scale = gamma_parameters(values)
    except (ValueError, FloatingPointError):
        return pd.DataFrame(columns=["x", "fit"]), pd.DataFrame(columns=["x", "lower", "upper"])
    curve = gamma_density(grid, shape, scale) * bin_width * 100
    if not np.all(np.isfinite(curve)):
        return pd.DataFrame(columns=["x", "fit"]), pd.DataFrame(columns=["x", "lower", "upper"])
    fit = pd.DataFrame({"x": grid, "fit": curve})
    rng, curves = np.random.default_rng(20260710), []
    for _ in range(bootstrap):
        sample = rng.choice(values, size=len(values), replace=True)
        try:
            k, theta = gamma_parameters(sample)
            candidate = gamma_density(grid, k, theta) * bin_width * 100
            if np.all(np.isfinite(candidate)):
                curves.append(candidate)
        except (ValueError, FloatingPointError):
            pass
    if len(curves) < max(20, bootstrap // 2):
        return fit, pd.DataFrame(columns=["x", "lower", "upper"])
    matrix = np.asarray(curves)
    return fit, pd.DataFrame({"x": grid, "lower": np.quantile(matrix, .025, axis=0), "upper": np.quantile(matrix, .975, axis=0)})


def common_axis(values: list[np.ndarray], entered: list[float | None]) -> tuple[float, list[float]]:
    displayed_maxima = []
    for sample in values:
        usual, _extreme, _upper = split_usual_and_extreme_values(sample)
        if len(usual):
            displayed_maxima.append(float(np.max(usual)))
    maximum = max(displayed_maxima + [0.1])
    raw = maximum / 8
    magnitude = 10 ** np.floor(np.log10(raw))
    step = next(x * magnitude for x in (1, 2, 2.5, 5, 10) if x * magnitude >= raw)
    upper = float(ceil(maximum / step) * step)
    return upper, np.arange(0, upper + step / 2, step).round(10).tolist()


def x_encoding(field: str, axis_max: float, ticks: list[float], *, axis: bool = True) -> alt.X:
    return alt.X(field, title=None, scale=alt.Scale(domain=[0, axis_max], nice=False),
                 axis=alt.Axis(values=ticks, format=".2~f", grid=True, labelPadding=18) if axis else None)


def explicit_x_title_layers(axis_suffix: str, y_position: float) -> list[alt.Chart]:
    """Reproduit visuellement a<sub>hv/eq</sub>, comme dans app.py."""
    start = PLOT_WIDTH / 2 - 40

    def title_part(text: str, x: float, dy: float, font_size: int) -> alt.Chart:
        return (
            alt.Chart(pd.DataFrame({"label": [text]}))
            .mark_text(
                color="#3F4650", align="left", baseline="top",
                dy=dy, fontSize=font_size, fontWeight="normal", clip=False,
            )
            .encode(x=alt.value(x), y=alt.value(y_position), text="label:N")
        )

    return [
        title_part("a", start, 42, 12),
        title_part(axis_suffix, start + 7, 47, 9),
        title_part(f"({UNIT})", start + 23, 42, 12),
    ]


def distribution_y_max(values: np.ndarray, bin_width: float, axis_max: float) -> float:
    usual_values, _extreme_values, _upper = split_usual_and_extreme_values(values)
    hist = histogram(values, bin_width, axis_max)
    fit, band = gamma_data(usual_values, axis_max, bin_width)
    return max(1.0, float(hist.percentage.max()),
               float(fit.fit.max()) if not fit.empty else 0,
               float(band.upper.max()) if not band.empty else 0)


def distribution_chart(values: np.ndarray, entered: float | None, color: str, label: str,
                       bin_width: float, axis_max: float, ticks: list[float],
                       shared_y_max: float | None = None,
                       axis_suffix: str = "eq") -> tuple[alt.Chart, dict[str, pd.DataFrame]]:
    usual_values, extreme_values, robust_bound = split_usual_and_extreme_values(values)
    hist = histogram(values, bin_width, axis_max)
    fit, band = gamma_data(usual_values, axis_max, bin_width)
    qs = summary(values, label).iloc[0]
    natural_ymax = max(1.0, float(hist.percentage.max()), float(fit.fit.max()) if not fit.empty else 0,
                       float(band.upper.max()) if not band.empty else 0)
    ymax = (shared_y_max if shared_y_max is not None else natural_ymax) * 1.12
    y = alt.Y(
        "percentage:Q",
        title="Part par classe (%)",
        scale=alt.Scale(domain=[0, ymax], nice=False),
        axis=alt.Axis(
            orient="left", format=".0f", tickCount=5,
            titleFontWeight="bold",
        ),
    )
    layers = [alt.Chart(hist).mark_bar(
        color=color, opacity=.52, stroke="white", strokeWidth=1, clip=True
    ).encode(
        x=x_encoding("lower:Q", axis_max, ticks),
        x2="upper:Q",
        y=y,
        y2=alt.Y2(datum=0),
        tooltip=[
            alt.Tooltip("lower:Q", title="Borne basse", format=".2f"),
            alt.Tooltip("upper:Q", title="Borne haute", format=".2f"),
            alt.Tooltip("count:Q", title="Nombre de mesures", format="d"),
            alt.Tooltip("percentage:Q", title="Part des observations (%)", format=".1f"),
        ],
    )]
    if not band.empty:
        layers.append(alt.Chart(band).mark_area(color=SECONDARY, opacity=.15).encode(
            x=x_encoding("x:Q", axis_max, ticks, axis=False), y=alt.Y("lower:Q", scale=alt.Scale(domain=[0, ymax])), y2="upper:Q"))
    if not fit.empty:
        marker_x = [qs.p05, qs.p25, qs["median"], qs.p75, qs.p95, float(np.mean(values))]
        marker_y = [float(np.interp(value, fit.x, fit.fit, left=0, right=0)) for value in marker_x]
        fit_markers = pd.DataFrame({
            "x": marker_x,
            "y": marker_y,
            "kind": ["percentile", "percentile", "median", "percentile", "percentile", "mean"],
        })
        percentile_markers = fit_markers[fit_markers["kind"] == "percentile"]
        median_marker = fit_markers[fit_markers["kind"] == "median"]
        mean_marker = fit_markers[fit_markers["kind"] == "mean"]
        layers.extend([
            alt.Chart(fit_markers).mark_rule(
                color=FIT_COLOR, opacity=.55, strokeDash=[4, 3], strokeWidth=1
            ).encode(
                x="x:Q",
                y=alt.Y("y:Q", scale=alt.Scale(domain=[0, ymax])),
                y2=alt.Y2(datum=0),
            ),
            alt.Chart(fit).mark_line(color=FIT_COLOR, strokeWidth=2).encode(
                x="x:Q", y=alt.Y("fit:Q", scale=alt.Scale(domain=[0, ymax]))
            ),
            alt.Chart(percentile_markers).mark_point(
                filled=True, color=FIT_COLOR, size=28, opacity=.78, clip=True
            ).encode(x="x:Q", y=alt.Y("y:Q", scale=alt.Scale(domain=[0, ymax]))),
            alt.Chart(median_marker).mark_point(
                filled=True, color="white", stroke=FIT_COLOR, strokeWidth=2, size=68, clip=True
            ).encode(x="x:Q", y=alt.Y("y:Q", scale=alt.Scale(domain=[0, ymax]))),
            alt.Chart(mean_marker).mark_point(
                shape="cross", filled=True, color=FIT_COLOR, strokeWidth=2, size=105, clip=True
            ).encode(x="x:Q", y=alt.Y("y:Q", scale=alt.Scale(domain=[0, ymax]))),
        ])
    else:
        gamma_note = pd.DataFrame({
            "x": [axis_max],
            "y": [ymax],
            "label": ["Courbe d’ajustement non affichée : données insuffisantes ou distribution peu adaptée."],
        })
        layers.append(
            alt.Chart(gamma_note)
            .mark_text(
                color=SECONDARY,
                align="right",
                baseline="top",
                dx=-4,
                dy=4,
                fontSize=10,
            )
            .encode(x="x:Q", y="y:Q", text="label:N")
        )
    # Graduations explicites : Vega-Lite peut fusionner les axes d'une
    # composition verticale malgré des axes déclarés indépendants.
    tick_labels = pd.DataFrame({
        "x": ticks,
        "label": [f"{value:g}".replace(".", ",") for value in ticks],
    })
    layers.append(
        alt.Chart(tick_labels)
        .mark_text(
            color="#3F4650",
            baseline="top",
            dy=18,
            fontSize=11,
            clip=False,
        )
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, axis_max], nice=False), axis=None),
            y=alt.value(270),
            text="label:N",
        )
    )
    layers.extend(explicit_x_title_layers(axis_suffix, 270))
    outlier_count = int(np.sum(values > axis_max))
    entered_out_of_scale = entered is not None and entered > axis_max
    if outlier_count or entered_out_of_scale:
        label_parts = []
        if outlier_count:
            label_parts.append(f"{outlier_count} valeurs hors échelle")
        if entered_out_of_scale:
            label_parts.append("valeur saisie hors échelle")
        overflow = pd.DataFrame({"x": [axis_max], "y": [ymax], "label": [" · ".join(label_parts)]})
        layers.append(alt.Chart(overflow).mark_text(
            color=SECONDARY, align="right", baseline="top", dx=-4,
            dy=20 if fit.empty else 4, fontSize=10
        ).encode(x="x:Q", y="y:Q", text="label:N"))
    if entered is not None and entered <= axis_max:
        entered_label = f"{entered:g}".replace(".", ",")
        value_df = pd.DataFrame({"x": [entered], "y": [0], "label": [entered_label]})
        layers += [alt.Chart(value_df).mark_rule(color=ENTERED_VALUE_COLOR, strokeWidth=2.4).encode(x="x:Q"),
                   alt.Chart(value_df).mark_text(
                       color=ENTERED_VALUE_COLOR, baseline="top", dy=5, fontWeight="bold", clip=False
                   ).encode(x="x:Q", y=alt.value(270), text="label:N")]
        if not fit.empty:
            height = float(np.interp(entered, fit.x, fit.fit, left=0, right=0))
            marker = pd.DataFrame({"x": [entered], "y": [height]})
            layers.append(
                alt.Chart(marker)
                .mark_point(filled=True, color=ENTERED_VALUE_COLOR, size=62, clip=False)
                .encode(x="x:Q", y="y:Q")
            )
            pct = empirical_percentile(values, entered)
            note = pd.DataFrame({"x": [entered], "y": [height], "label": [f"P{pct:.1f}".replace(".", ",")]})
            layers.append(alt.Chart(note).mark_text(color=ENTERED_VALUE_COLOR, align="left", dx=6, fontWeight="bold").encode(x="x:Q", y="y:Q", text="label:N"))
    chart = alt.layer(*layers).properties(
        width=PLOT_WIDTH,
        height=270,
    )
    return chart, {
        "histogramme": hist,
        "gamma": fit,
        "incertitude_gamma": band,
        "percentiles": summary(values, label),
        "valeurs_extremes": pd.DataFrame({"emission_m_s2": extreme_values}),
        "borne_haute_robuste": pd.DataFrame({"borne_haute_robuste_m_s2": [robust_bound]}),
    }


def forest_chart(values: np.ndarray, machine: str, entered: float | None, color: str, label: str,
                 axis_max: float, ticks: list[float], axis_suffix: str = "eq") -> alt.Chart:
    stats = summary(values, machine)
    stats["panel"] = f"{label} · n={len(values)}"
    mean_text = f"{float(stats.iloc[0]['mean']):.2f}".replace(".", ",")
    stats["mean_label"] = mean_text
    qs = stats.iloc[0]
    labels = pd.DataFrame({
        "x": [qs.p05, qs.p25, qs["median"], qs.p75, qs.p95],
        "label": [
            f"{qs.p05:.2f}".replace(".", ","),
            f"{qs.p25:.2f}".replace(".", ","),
            f"{qs['median']:.2f}".replace(".", ","),
            f"{qs.p75:.2f}".replace(".", ","),
            f"{qs.p95:.2f}".replace(".", ","),
        ],
        "y": [0] * 5,
    })
    scale = alt.Scale(domain=[0, axis_max], nice=False)
    base_y = alt.Y(
        "panel:N",
        title="Boxplot",
        axis=alt.Axis(
            orient="left", ticks=False, domain=False, labels=False,
            titleAngle=-90, titlePadding=14, titleFontWeight="bold",
        ),
    )
    outer = alt.Chart(stats).mark_rule(color=color, strokeWidth=1.5).encode(x=x_encoding("p05:Q", axis_max, ticks), x2="p95:Q", y=base_y)
    inner = alt.Chart(stats).mark_rule(color=color, strokeWidth=7).encode(x=alt.X("p25:Q", scale=scale), x2="p75:Q", y=base_y)
    median = alt.Chart(stats).mark_point(filled=True, color="white", stroke=color, strokeWidth=2, size=70).encode(x=alt.X("median:Q", scale=scale), y=base_y)
    mean_cross = alt.Chart(stats).mark_point(shape="cross", filled=True, color=color, size=115, strokeWidth=2).encode(x=alt.X("mean:Q", scale=scale), y=base_y)
    mean_value = alt.Chart(stats).mark_text(color=color, align="left", baseline="bottom", dx=7, dy=-7, fontSize=10, fontWeight="bold").encode(x=alt.X("mean:Q", scale=scale), y=base_y, text="mean_label:N")
    sample_size = pd.DataFrame({"label": [f"N = {len(values)}"]})
    sample_size_label = alt.Chart(sample_size).mark_text(
        color=SECONDARY, align="right", baseline="middle",
        fontSize=10, fontWeight="bold"
    ).encode(x=alt.value(PLOT_WIDTH), y=alt.value(48), text="label:N")
    layers = [outer, inner, median, mean_cross, mean_value, sample_size_label, alt.Chart(labels).mark_text(color=SECONDARY, baseline="bottom", dy=-3).encode(x=alt.X("x:Q", scale=scale), y=alt.value(78), text="label:N")]
    layers.extend(explicit_x_title_layers(axis_suffix, 96))
    if entered is not None and entered <= axis_max:
        entered_label = f"{entered:g}".replace(".", ",")
        value = pd.DataFrame({"x": [entered], "label": [entered_label]})
        value_marker = pd.DataFrame({"x": [entered], "panel": [stats.iloc[0]["panel"]]})
        layers += [alt.Chart(value).mark_rule(color=INK, strokeWidth=2.2).encode(x=alt.X("x:Q", scale=scale)),
                   alt.Chart(value_marker).mark_point(filled=True, color=INK, size=62, clip=False).encode(x=alt.X("x:Q", scale=scale), y=base_y),
                   alt.Chart(value).mark_text(
                       color=INK, baseline="top", dy=5, fontWeight="bold", clip=False
                   ).encode(x=alt.X("x:Q", scale=scale), y=alt.value(96), text="label:N")]
    return alt.layer(*layers).properties(
        width=PLOT_WIDTH,
        height=96,
    )


def chart_spec_has_interaction(chart: alt.Chart) -> bool:
    spec = chart.to_dict()
    text = str(spec).lower()
    return any(token in text for token in ("selection", "params", "zoom", "pan"))


def export_workbook(items: dict[str, pd.DataFrame]) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        used_sheet_names: set[str] = set()
        for name, frame in items.items():
            base_name = "".join(char if char not in r'[]:*?/\\' else "_" for char in name)[:31] or "Feuille"
            sheet_name = base_name
            suffix = 1
            while sheet_name in used_sheet_names:
                suffix_text = f"_{suffix}"
                sheet_name = f"{base_name[:31 - len(suffix_text)]}{suffix_text}"
                suffix += 1
            used_sheet_names.add(sheet_name)
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
    return output.getvalue()


def centered_chart(chart: alt.Chart) -> None:
    left, middle, right = st.columns([1, 6, 1])
    with middle:
        st.altair_chart(chart, use_container_width=False)


def emission_database_figure(
    charts: dict[str, tuple[alt.Chart, alt.Chart]],
) -> alt.VConcatChart:
    """Une figure unique garantit une géométrie X identique entre panneaux."""
    def source_subtitle(label: str) -> alt.Chart:
        return (
            alt.Chart(pd.DataFrame({"label": [label]}))
            .mark_text(
                color=INK, align="left", baseline="middle",
                fontSize=16, fontWeight="bold"
            )
            .encode(x=alt.value(0), y=alt.value(14), text="label:N")
            .properties(width=PLOT_WIDTH, height=28)
        )

    panels: list[alt.Chart] = []
    for source, source_charts in charts.items():
        panels.extend([source_subtitle(source), source_charts[0], source_charts[1]])
    return (
        alt.vconcat(*panels, spacing=26)
        .resolve_scale(x="shared")
        .resolve_axis(x="independent")
        .configure_view(stroke=None)
        .configure_axis(labelFontSize=11, titleFontSize=12, titlePadding=10)
    )


def render_compact_excel_export(exports: dict[str, pd.DataFrame], domain: str, *, align_right: bool = True) -> None:
    """Petit bouton d'export, aligné sur les boutons des tableaux de app.py."""
    def render_button() -> None:
        st.download_button(
            "📥",
            data=export_workbook(exports),
            file_name=f"comparaison_bases_{domain.lower()}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            help="Télécharger les valeurs et les données des figures au format Excel",
            key=f"machine_pair_export_{domain}",
        )

    if align_right:
        _, button_col = st.columns([0.94, 0.06])
        with button_col:
            render_button()
    else:
        render_button()


def distribution_indicators(source: str, machine: str, values: np.ndarray) -> dict:
    stats = summary(values, machine).iloc[0]
    median = float(stats["median"])
    p25 = float(stats["p25"])
    p75 = float(stats["p75"])
    p95 = float(stats["p95"])
    iqr = p75 - p25
    return {
        "source": source,
        "type_machine": machine,
        "n": int(stats["n"]),
        "p25": p25,
        "mediane": median,
        "p75": p75,
        "p95": p95,
        "moyenne": float(stats["mean"]),
        "iqr": iqr,
        "dispersion_relative": iqr / median if median > 0 else None,
        "queue_haute": p95 / median if median > 0 else None,
    }


def relative_gap(reference: float, candidate: float) -> float | None:
    return abs(candidate - reference) / reference if reference > 0 else None


def central_overlap(first: dict, second: dict) -> float | None:
    intersection = max(0.0, min(first["p75"], second["p75"]) - max(first["p25"], second["p25"]))
    union = max(first["p75"], second["p75"]) - min(first["p25"], second["p25"])
    return intersection / union if union > 0 else None


def quantile_distance(first: dict, second: dict) -> float | None:
    gaps = [
        relative_gap(first[key], second[key])
        for key in ["p25", "mediane", "p75"]
        if first[key] > 0
    ]
    return float(np.mean(gaps)) if gaps else None


def distribution_comparison_indicators(first: dict, second: dict) -> dict:
    median_gap = relative_gap(first["mediane"], second["mediane"])
    iqr_ratio = second["iqr"] / first["iqr"] if first["iqr"] > 0 else None
    overlap = central_overlap(first, second)
    q_distance = quantile_distance(first, second)
    criteria = [
        median_gap is not None and median_gap <= 0.20,
        iqr_ratio is not None and 0.67 <= iqr_ratio <= 1.50,
        overlap is not None and overlap >= 0.50,
        q_distance is not None and q_distance <= 0.25,
    ]
    score = sum(criteria)
    if score >= 3:
        verdict = "Distributions proches."
    elif score == 2:
        verdict = "Distributions partiellement proches."
    else:
        verdict = "Distributions différentes."
    return {
        "ecart_mediane_relatif": median_gap,
        "rapport_iqr": iqr_ratio,
        "recouvrement_iqr": overlap,
        "distance_quantiles": q_distance,
        "criteres_satisfaits": score,
        "verdict": verdict,
    }


def consolidated_export_sheets(
    selected: list[tuple[str, str, np.ndarray, float | None, str]],
    detailed_sheets: dict[str, pd.DataFrame],
    source_selection: str,
    value_type: str,
) -> dict[str, pd.DataFrame]:
    """Place les informations essentielles au début du classeur."""
    summary_rows: list[dict] = []
    observation_frames: list[pd.DataFrame] = []
    for source, machine, values, entered, _ in selected:
        stats = summary(values, machine).iloc[0]
        indicators = distribution_indicators(source, machine, values)
        summary_rows.append({
            "source": source,
            "source_selection": source_selection,
            "type_machine": machine,
            "acceleration_saisie_m_s2": entered,
            "type_valeur_saisie": value_type if entered is not None else None,
            "n": int(stats["n"]),
            "moyenne_m_s2": float(stats["mean"]),
            "p05_m_s2": float(stats["p05"]),
            "p25_m_s2": float(stats["p25"]),
            "mediane_m_s2": float(stats["median"]),
            "p75_m_s2": float(stats["p75"]),
            "p95_m_s2": float(stats["p95"]),
            "iqr_m_s2": indicators["iqr"],
            "dispersion_relative": indicators["dispersion_relative"],
            "queue_haute": indicators["queue_haute"],
        })
        detailed_observations = detailed_sheets.get(f"{source}_observations")
        if detailed_observations is not None and "source" in detailed_observations.columns:
            observation_frame = detailed_observations.rename(
                columns={"emission_m_s2": "observation_m_s2"}
            ).copy()
            observation_frame = observation_frame.rename(columns={"machine": "type_machine"})
        else:
            observation_frame = pd.DataFrame({
                "source": source,
                "type_machine": machine,
                "observation_m_s2": values,
            })
        observation_frames.append(observation_frame)
    consolidated = {
        "00_Synthese": pd.DataFrame(summary_rows),
        "01_Observations": pd.concat(observation_frames, ignore_index=True),
        "02_Indicateurs": pd.DataFrame(
            [distribution_indicators(source, machine, values) for source, machine, values, _entered, _color in selected]
        ),
    }
    if len(selected) == 2:
        first = distribution_indicators(selected[0][0], selected[0][1], selected[0][2])
        second = distribution_indicators(selected[1][0], selected[1][1], selected[1][2])
        consolidated["03_Comparaison"] = pd.DataFrame([distribution_comparison_indicators(first, second)])
    consolidated.update(detailed_sheets)
    return consolidated


def format_summary_value(value: float) -> str:
    return f"{float(value):.2f}".replace(".", ",")


def format_duration_minutes(minutes: float) -> str:
    return (
        f"{minutes:.1f}".replace(".", ",")
        if minutes < 10
        else str(int(round(minutes)))
    )


def value_type_label(value_type: str) -> str:
    return (
        "valeur déclarée fabricant"
        if value_type == "Valeur déclarée fabricant"
        else "émission mesurée"
    )


def format_percent(value: float | None, digits: int = 0, signed: bool = False) -> str:
    if value is None or not np.isfinite(value):
        return "non calculé"
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{value * 100:.{digits}f} %".replace(".", ",")


def format_ratio(value: float | None) -> str:
    if value is None or not np.isfinite(value):
        return "non calculé"
    return f"×{value:.2f}".replace(".", ",")


def short_position_reading(percentile: float) -> str:
    if percentile < 25:
        return "La valeur saisie se situe dans la partie basse de la distribution."
    if percentile <= 75:
        return "La valeur saisie se situe dans la zone centrale de la distribution."
    return "La valeur saisie se situe dans la partie haute de la distribution."


def render_single_source_summary(
    source: str,
    machine: str,
    values: np.ndarray,
    entered: float | None,
    value_type: str,
) -> None:
    st.subheader("Position dans la base")
    indicators = distribution_indicators(source, machine, values)
    if entered is None:
        st.info(
            f"Distribution affichée : {source}. "
            f"Nombre d’observations : {indicators['n']}. "
            f"Médiane : {format_summary_value(indicators['mediane'])} {UNIT}. "
            f"Moitié centrale : {format_summary_value(indicators['p25'])} – "
            f"{format_summary_value(indicators['p75'])} {UNIT}."
        )
        return

    percentile = empirical_percentile(values, entered)
    st.info(
        f"Valeur saisie : {format_summary_value(entered)} {UNIT}. "
        f"Position : percentile empirique {format_percent(percentile / 100, 1)}. "
        f"{short_position_reading(percentile)}"
    )
    if value_type == "Valeur déclarée fabricant":
        st.info(
            "La valeur saisie est une valeur déclarée fabricant. "
            "Les valeurs déclarées sont obtenues dans des conditions d’essai normalisées."
        )


def source_with_higher_value(first: dict, second: dict, key: str) -> str:
    return second["source"] if second[key] > first[key] else first["source"]


def median_gap_result(first: dict, second: dict) -> str:
    if first["mediane"] <= 0:
        return "non calculé"
    gap = (second["mediane"] - first["mediane"]) / first["mediane"]
    return f"{second['source']} : {format_percent(gap, signed=True)} par rapport à {first['source']}"


def median_gap_reading(first: dict, second: dict, comparison: dict) -> str:
    if comparison["ecart_mediane_relatif"] is None:
        return "comparaison non calculée"
    if comparison["ecart_mediane_relatif"] <= 0.20:
        return "médianes d’émission vibratoire proches"
    higher_source = source_with_higher_value(first, second, "mediane")
    return f"médiane d’émission vibratoire plus élevée dans {higher_source}"


def iqr_ratio_reading(first: dict, second: dict, comparison: dict) -> str:
    ratio = comparison["rapport_iqr"]
    if ratio is None:
        return "comparaison non calculée"
    if 0.67 <= ratio <= 1.50:
        return "dispersion centrale comparable"
    wider_source = second["source"] if ratio > 1 else first["source"]
    return f"plage centrale p25-p75 plus large dans {wider_source}"


def comparison_verdict_text(first: dict, second: dict, comparison: dict) -> str:
    source_pair = f"{first['source']} et {second['source']}"
    if comparison["verdict"] == "Distributions proches.":
        return (
            f"Verdict : les émissions vibratoires disponibles dans {source_pair} "
            "décrivent des niveaux globalement proches pour ce type de machine."
        )
    if comparison["verdict"] == "Distributions partiellement proches.":
        return (
            f"Verdict : les sources {source_pair} donnent une lecture partiellement concordante. "
            "Comparer la médiane, la moitié centrale et l’effectif avant de retenir une source comme repère."
        )
    return (
        f"Verdict : les sources {source_pair} décrivent des distributions différentes "
        "pour ce type de machine. Le choix de la source influence donc l’interprétation documentaire."
    )


def comparison_reading(first: dict, second: dict, comparison: dict) -> str:
    if comparison["ecart_mediane_relatif"] is not None and comparison["ecart_mediane_relatif"] > 0.20:
        higher_source = source_with_higher_value(first, second, "mediane")
        return f"La différence porte sur le niveau central : la médiane d’émission vibratoire est plus élevée dans {higher_source}."
    if comparison["recouvrement_iqr"] is not None and comparison["recouvrement_iqr"] < 0.50:
        return (
            "Les moitiés centrales p25-p75 se recouvrent peu : les valeurs usuelles observées "
            "ne couvrent pas la même plage dans les deux sources."
        )
    if comparison["rapport_iqr"] is not None and not (0.67 <= comparison["rapport_iqr"] <= 1.50):
        wider_source = second["source"] if comparison["rapport_iqr"] > 1 else first["source"]
        return f"La différence porte surtout sur la dispersion : la plage p25-p75 est plus large dans {wider_source}."
    if comparison["ecart_mediane_relatif"] is not None and comparison["ecart_mediane_relatif"] <= 0.20:
        return "Les valeurs centrales d’émission vibratoire sont proches dans les deux sources."
    if first["queue_haute"] and second["queue_haute"] and abs(second["queue_haute"] - first["queue_haute"]) > 0.25:
        higher_tail_source = second["source"] if second["queue_haute"] > first["queue_haute"] else first["source"]
        return f"Les valeurs élevées sont plus marquées dans {higher_tail_source}."
    return (
        "Les indicateurs ne donnent pas une conclusion nette : utiliser cette comparaison "
        "comme un repère documentaire, pas comme une hiérarchie certaine entre sources."
    )


def render_two_source_summary(
    selected: list[tuple[str, str, np.ndarray, float | None, str]],
) -> None:
    st.subheader("Comparaison des distributions")
    first = distribution_indicators(selected[0][0], selected[0][1], selected[0][2])
    second = distribution_indicators(selected[1][0], selected[1][1], selected[1][2])
    comparison = distribution_comparison_indicators(first, second)
    st.info(comparison_verdict_text(first, second, comparison))
    rows = [
        {
            "Indicateur métier": "Médiane des émissions",
            "Résultat": median_gap_result(first, second),
            "Lecture": median_gap_reading(first, second, comparison),
        },
        {
            "Indicateur métier": "Dispersion centrale p25-p75",
            "Résultat": f"{second['source']} / {first['source']} = {format_ratio(comparison['rapport_iqr'])}",
            "Lecture": iqr_ratio_reading(first, second, comparison),
        },
        {
            "Indicateur métier": "Recouvrement des moitiés centrales",
            "Résultat": format_percent(comparison["recouvrement_iqr"]),
            "Lecture": (
                "plages usuelles bien recouvertes"
                if comparison["recouvrement_iqr"] is not None and comparison["recouvrement_iqr"] >= 0.50
                else "plages usuelles peu recouvertes"
            ),
        },
        {
            "Indicateur métier": "Écart moyen p25-médiane-p75",
            "Résultat": format_percent(comparison["distance_quantiles"]),
            "Lecture": (
                "quantiles observés proches"
                if comparison["distance_quantiles"] is not None and comparison["distance_quantiles"] <= 0.25
                else "quantiles observés éloignés"
            ),
        },
    ]
    st.table(pd.DataFrame(rows))
    st.info(comparison_reading(first, second, comparison))
    if first["n"] < 10 or second["n"] < 10:
        weak_sources = " et ".join(item["source"] for item in [first, second] if item["n"] < 10)
        st.info(
            f"Effectif faible dans {weak_sources} : la comparaison des émissions vibratoires "
            "pour ce type de machine doit être lue comme un repère documentaire fragile."
        )


def render_multi_source_summary(
    selected: list[tuple[str, str, np.ndarray, float | None, str]],
) -> None:
    st.subheader("Synthèse des distributions")
    indicators = [distribution_indicators(source, machine, values) for source, machine, values, _entered, _color in selected]
    table = pd.DataFrame(
        {
            "Source": [item["source"] for item in indicators],
            "n": [item["n"] for item in indicators],
            "Médiane": [format_summary_value(item["mediane"]) for item in indicators],
            "p25-p75": [
                f"{format_summary_value(item['p25'])} – {format_summary_value(item['p75'])}"
                for item in indicators
            ],
            "p95": [format_summary_value(item["p95"]) for item in indicators],
        }
    )
    st.table(table)
    lowest_median = min(indicators, key=lambda item: item["mediane"])
    strongest_dispersion = max(indicators, key=lambda item: item["iqr"])
    st.info(
        f"Les médianes les plus faibles sont observées dans {lowest_median['source']}. "
        f"La dispersion la plus forte est observée dans {strongest_dispersion['source']}."
    )


def render_comparison_summary(
    selected: list[tuple[str, str, np.ndarray, float | None, str]],
    value_type: str,
    source_selection_label: str,
    *,
    show_method_caption: bool = True,
) -> None:
    if show_method_caption:
        st.caption("Les distributions sont comparées sur leurs quantiles observés. La courbe d’ajustement est indicative.")
    if len(selected) == 1:
        source, machine, values, entered, _color = selected[0]
        render_single_source_summary(source, machine, values, entered, value_type)
    elif len(selected) == 2:
        render_two_source_summary(selected)
        if any(entered is not None for *_prefix, entered, _color in selected) and value_type == "Valeur déclarée fabricant":
            st.info(
                "La valeur saisie est une valeur déclarée fabricant. "
                "Les valeurs déclarées sont obtenues dans des conditions d’essai normalisées."
            )
    else:
        render_multi_source_summary(selected)
        if any(entered is not None for *_prefix, entered, _color in selected) and value_type == "Valeur déclarée fabricant":
            st.info(
                "La valeur saisie est une valeur déclarée fabricant. "
                "Les valeurs déclarées sont obtenues dans des conditions d’essai normalisées."
            )


def render_database_tab(study_type: str) -> None:
    """Affiche l'onglet Base de données dans l'application principale."""
    domain = "HAV" if str(study_type).upper() == "HAV" else "WBV"
    cfg = DOMAIN[domain]
    item_type_label = "Type de machine" if domain == "HAV" else "Type d’engin"
    item_label = "machine" if domain == "HAV" else "engin"
    acceleration_symbol = "aₕᵥ" if domain == "HAV" else "aₑq"
    no_machine = "— Sélectionner —"

    title_col, export_col = st.columns([3.1, 1.25])
    with title_col:
        st.subheader("Bases de données")
    with export_col:
        pdf_col, save_col = st.columns(2, gap="small")
        with pdf_col:
            render_print_pdf_button("Bases de donnees", key=f"machine_pair_export_pdf_{domain}")
        with save_col:
            render_database_vib_save_button(
                domain,
                collect_database_evaluation_inputs(domain),
            )
    equivalent_symbol = "ahv" if domain == "HAV" else "aeq"
    st.markdown(
        '<div class="screen-only" style="white-space:pre-line;">'
        "Explorez les distributions d’émissions vibratoires disponibles.  \n"
        "Choisissez un type de machine ou d’engin et les sources de données à afficher.  \n"
        f"Saisissez éventuellement l’accélération équivalente {equivalent_symbol} (m.s⁻²) pour la situer dans la distribution."
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown("#### Sélection des données")

    primary_key = f"database_primary_source_{domain}"
    complementary_key = f"database_complementary_source_{domain}"
    machine_key = f"database_machine_{domain}"
    value_type = st.selectbox(
        "Type de valeur saisie",
        VALUE_TYPE_OPTIONS,
        index=0,
        key=f"database_entered_value_type_{domain}",
    )
    available_sources = available_source_names(domain, value_type)
    if not available_sources:
        st.error("Aucune base ne contient ce type de donnée pour le domaine courant.")
        st.stop()

    primary_options = available_sources + [ALL_SOURCES_SEPARATED_LABEL, ALL_SOURCES_FUSED_LABEL]
    if primary_key not in st.session_state or st.session_state[primary_key] not in primary_options:
        st.session_state[primary_key] = available_sources[0]
    primary_state = st.session_state[primary_key]
    primary_source = st.selectbox(
        "Base de données principale",
        primary_options,
        index=primary_options.index(primary_state),
        key=primary_key,
        help="Choisissez une base seule, toutes les bases affichées séparément, ou une distribution fusionnée.",
    )
    if primary_source in (ALL_SOURCES_SEPARATED_LABEL, ALL_SOURCES_FUSED_LABEL):
        complementary_source = NO_COMPLEMENT_LABEL
    else:
        other_sources = [source for source in available_sources if source != primary_source]
        complementary_options = [NO_COMPLEMENT_LABEL] + other_sources
        if other_sources:
            complementary_options.extend([
                OTHER_SOURCES_SEPARATED_LABEL,
                OTHER_SOURCES_FUSED_LABEL,
                ALL_SOURCES_FUSED_LABEL,
            ])
        if (
            complementary_key not in st.session_state
            or st.session_state[complementary_key] not in complementary_options
        ):
            st.session_state[complementary_key] = NO_COMPLEMENT_LABEL
        complementary_source = st.selectbox(
            "Base de données complémentaire",
            complementary_options,
            index=complementary_options.index(st.session_state[complementary_key]),
            key=complementary_key,
            help="Ajoutez une base à comparer, les autres bases séparées, ou une distribution fusionnée.",
        )

    display_specs = source_display_specs(primary_source, complementary_source, available_sources)
    selected_sources = selected_source_names(primary_source, complementary_source, available_sources)
    source_selection_label = display_mode_label(primary_source, complementary_source).replace("affichage : ", "")

    data, source_warnings = load_emissions(selected_sources, domain, value_type)
    for warning in source_warnings:
        st.warning(warning)
    if data.empty:
        st.error("Aucune donnée valide n’est disponible pour cette source et ce domaine.")
        st.stop()

    machines = sorted(data.machine.unique(), key=str.casefold)
    machine_options = [no_machine] + machines
    if machine_key in st.session_state and st.session_state[machine_key] not in machine_options:
        st.session_state[machine_key] = no_machine

    st.subheader("Machine")
    selected_machine = st.selectbox(
        item_type_label,
        machine_options,
        key=machine_key,
    )
    raw_value = st.text_input(
        f"Accélération équivalente {acceleration_symbol} ({UNIT})",
        placeholder="optionnelle",
        disabled=selected_machine == no_machine,
        key=f"database_entered_acceleration_{domain}",
        help="Accélération équivalente à situer dans la distribution, en m.s⁻².",
    )

    entered_value, value_error = parse_optional_nonnegative(raw_value)
    if value_error:
        st.warning(value_error)
    if selected_machine != no_machine:
        st.caption(
            f"{selected_machine} · {value_type[:1].lower()}{value_type[1:]} · "
            f"{display_mode_label(primary_source, complementary_source)}"
        )

    selected: list[tuple[str, str, np.ndarray, float | None, str]] = []
    selected_source_members: dict[str, list[str]] = {}
    missing_machine_sources: list[str] = []
    if selected_machine != no_machine:
        for source_label, member_sources, is_fused in display_specs:
            values = data.loc[
                (data["machine"] == selected_machine) & (data["source"].isin(member_sources)),
                "emission",
            ].to_numpy(dtype=float)
            if len(values) == 0:
                missing_machine_sources.append(source_label)
                continue
            selected_source_members[source_label] = member_sources
            selected.append((
                source_label,
                selected_machine,
                values,
                entered_value,
                B_COLOR if is_fused else SOURCE_COLORS.get(source_label, A_COLOR),
            ))
    if missing_machine_sources:
        st.warning(
            "Aucune donnée disponible pour cette machine dans : "
            + ", ".join(missing_machine_sources)
            + "."
        )

    st.subheader("Émission")
    exports: dict[str, pd.DataFrame] = {}
    charts: dict[str, tuple[alt.Chart, alt.Chart]] = {}
    if selected:
        axis_suffix = "hv" if domain == "HAV" else "eq"
        axis_max, ticks = common_axis([item[2] for item in selected], [item[3] for item in selected])
        shared_y_max = max(distribution_y_max(item[2], cfg["bin_width"], axis_max) for item in selected)
        total_extreme_values = 0
        for source, machine, values, entered, color in selected:
            member_sources = selected_source_members.get(source, [source])
            _usual_values, extreme_values, _robust_bound = split_usual_and_extreme_values(values)
            total_extreme_values += len(extreme_values)
            dist, parts = distribution_chart(
                values, entered, color, source, cfg["bin_width"], axis_max, ticks,
                shared_y_max, axis_suffix
            )
            forest = forest_chart(
                values, machine, entered, color, source, axis_max, ticks, axis_suffix
            )
            charts[source] = (dist, forest)
            observations = data.loc[
                (data["machine"] == machine) & (data["source"].isin(member_sources)),
                ["machine", "emission", "source", "type_valeur"],
            ].rename(columns={"emission": "emission_m_s2"})
            observations["distribution"] = source
            observations["distribution_fusionnee"] = len(member_sources) > 1
            observations["sources_contribuantes"] = " + ".join(member_sources)
            _usual_values, _extreme_values, robust_bound = split_usual_and_extreme_values(values)
            observations["valeur_extreme"] = (
                observations["emission_m_s2"] > robust_bound
                if robust_bound is not None
                else False
            )
            exports[f"{source}_observations"] = observations.reset_index(drop=True)
            for name, frame in parts.items():
                exports[f"{source}_{name}"] = frame
            exports[f"{source}_forest"] = summary(values, machine)
            exports[f"{source}_valeur_saisie"] = pd.DataFrame({
                "machine": [machine],
                "source": [source],
                "sources_contribuantes": [" + ".join(member_sources)],
                "distribution_fusionnee": [len(member_sources) > 1],
                "valeur_m_s2": [entered],
                "type_valeur_saisie": [value_type if entered is not None else None],
            })
        centered_chart(emission_database_figure(charts))
        message_col, export_col = st.columns([0.88, 0.12])
        with message_col:
            if total_extreme_values:
                st.caption(
                    f"Courbes d’ajustement calculées hors valeurs extrêmes "
                    f"({total_extreme_values} valeurs). Statistiques calculées sur toutes les données."
                )
            st.caption("Les distributions sont comparées sur leurs quantiles observés. La courbe d’ajustement est indicative.")
        with export_col:
            render_compact_excel_export(
                consolidated_export_sheets(selected, exports, source_selection_label, value_type),
                domain,
                align_right=False,
            )
    elif selected_machine == no_machine:
        st.info(f"Sélectionnez un {item_label} pour afficher les figures.")
    else:
        st.info("Aucune distribution ne peut être affichée pour la sélection actuelle.")

    if selected:
        render_comparison_summary(selected, value_type, source_selection_label, show_method_caption=False)

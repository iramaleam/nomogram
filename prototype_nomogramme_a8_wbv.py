"""Lanceur autonome d’un futur onglet métier de calcul A(8)."""

import base64
import html
from collections.abc import Mapping
from pathlib import Path

import streamlit as st

from nomogramme_a8_wbv import (
    INPUT_MODE_AXES,
    INPUT_MODE_EQUIVALENT,
    STUDY_HAV,
    STUDY_WBV,
    render_nomogram,
)


PROTOTYPE_INPUT_MODE_KEY = "prototype-nomogramme-input-mode-v1"
PROTOTYPE_INPUT_MODE_STORAGE_KEY = "vibcalc-nomogram-input-mode-prototype-v1"
VALID_INPUT_MODES = {INPUT_MODE_EQUIVALENT, INPUT_MODE_AXES}


st.set_page_config(
    page_title="Calculatrice",
    page_icon=":material/straighten:",
    layout="wide",
)

st.markdown(
    """
    <style>
    html {overflow-y: scroll;}
    body,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"] {scrollbar-gutter: stable;}
    .block-container {max-width: 1240px; padding-top: 2rem;}
    div[data-testid="stMarkdownContainer"] h4 {
      margin-top: 2.1rem !important;
      margin-bottom: 0.8rem !important;
      line-height: 1.25 !important;
    }
    .hero {padding: 24px 28px; border-radius: 18px; color: white;
      background: linear-gradient(120deg, #12355b, #176b87); margin-bottom: 20px;
      display:flex; align-items:center; justify-content:space-between; gap:24px;}
    .hero-text {min-width:0;}
    .hero h1 {margin: 0; font-size: 2.15rem;}
    .hero p {opacity: .88; margin: 7px 0 0;}
    .hero-logo {display:flex; align-items:center; justify-content:flex-end; flex:0 0 auto;}
    .hero-logo img {display:block; max-height:96px; max-width:360px; object-fit:contain;}
    @media (max-width: 760px) {
      .hero {gap:14px; padding:20px 22px;}
      .hero-logo img {max-height:64px; max-width:210px;}
      .hero h1 {font-size:1.75rem;}
    }
    a[href^="#"] {display: none !important;}
    .st-key-prototype_nomogram_export_pdf_hav button,
    .st-key-prototype_nomogram_export_pdf_wbv button,
    .st-key-prototype_nomogram_save_hav button,
    .st-key-prototype_nomogram_save_wbv button {
      height: 38px;
      border-radius: 0.5rem;
      border: 1px solid rgba(49, 51, 63, 0.2);
      background: #ffffff;
      color: rgb(49, 51, 63);
      font-size: 0.95rem;
      font-weight: 400;
      line-height: 1;
      white-space: nowrap;
      padding: 0 0.75rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def image_data_uri(path: Path) -> str:
    """Encode une image locale existante sans dépendance externe."""

    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def header_logo(study_type: str) -> tuple[str, str]:
    """Reprend en lecture seule la convention de logo de l’application hôte."""

    if study_type == STUDY_HAV:
        preferred_path = Path("pics/logo_hav.png")
        fallback_path = Path("pics/HAV.png")
        alt_text = "Logo vibrations main-bras"
    else:
        preferred_path = Path("pics/logo_wbv.png")
        fallback_path = Path("pics/WBV.png")
        alt_text = "Logo vibrations corps entier"
    logo_path = preferred_path if preferred_path.exists() else fallback_path
    if not logo_path.exists():
        return "", alt_text
    return image_data_uri(logo_path), alt_text


def render_header(study_type: str) -> None:
    """Affiche le bandeau autonome calé sur celui de l’application hôte."""

    subtitle = (
        "Vibrations transmises aux membres supérieurs"
        if study_type == STUDY_HAV
        else "Vibrations transmises à l'ensemble du corps"
    )
    logo_data_uri, logo_alt = header_logo(study_type)
    logo_html = (
        f'<div class="hero-logo"><img src="{logo_data_uri}" alt="{html.escape(logo_alt)}"></div>'
        if logo_data_uri
        else ""
    )
    st.markdown(
        f"""
        <div class="hero">
          <div class="hero-text">
            <h1>Outils d'évaluation de l'exposition aux vibrations</h1>
            <p>{subtitle}</p>
          </div>
          {logo_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _selection_from_state(state: object) -> dict[str, object] | None:
    """Lit sans effet de bord la sélection d'un état Components v2."""

    if isinstance(state, Mapping):
        selection = state.get("selection")
    else:
        selection = getattr(state, "selection", None)
    return dict(selection) if isinstance(selection, Mapping) else None


def _set_study_input_mode(study_type: str, input_mode: str) -> None:
    """Propage uniquement le mode, sans écraser les valeurs propres au domaine."""

    component_key = f"nomogramme-a8-{study_type.lower()}"
    persisted_key = f"{component_key}--persisted-selection"
    for state_key in (component_key, persisted_key):
        state = st.session_state.get(state_key)
        selection = _selection_from_state(state)
        if selection is None and state_key == persisted_key and isinstance(state, Mapping):
            selection = dict(state)
        if selection is None:
            continue
        selection["input_mode"] = input_mode
        st.session_state[state_key] = (
            {"selection": selection} if state_key == component_key else selection
        )


def render_nomogram_tab(study_type: str, input_mode: str) -> str:
    """Rend le contenu métier prêt à être monté dans un onglet HAV ou WBV."""

    if study_type not in {STUDY_HAV, STUDY_WBV}:
        raise ValueError(f"Domaine d’étude inconnu : {study_type!r}")

    situation_instruction = (
        "Utilisez cet outil pour une seule machine tenue ou guidée à la main."
        if study_type == STUDY_HAV
        else "Utilisez cet outil pour un seul engin ou une seule situation de conduite."
    )
    assessment_instruction = (
        "L’évaluation réglementaire utilise l’accélération équivalente pondérée aₕᵥ "
        "et calcule A(8), comparée aux VLA et VLE.\n"
        "L’évaluation du risque vasculaire utilise l’accélération efficace non pondérée a "
        "et calcule IRVDₐ et IRVDₗ, comparés aux Niveaux d’Action et Limite.\n"
        "Réalisez les deux évaluations et retenez la conclusion la plus défavorable pour évaluer le risque."
        if study_type == STUDY_HAV
        else "L’évaluation réglementaire utilise l’accélération équivalente pondérée aₑq "
        "et calcule A(8), comparée aux VLA et VLE."
    )
    section_title = (
        "Évaluation réglementaire et risque vasculaire"
        if study_type == STUDY_HAV
        else "Évaluation réglementaire"
    )

    title_col, export_col = st.columns([3.1, 1.25])
    with title_col:
        st.subheader("Calculatrice")
    with export_col:
        pdf_col, save_col = st.columns(2, gap="small")
        with pdf_col:
            st.button(
                "Exporter en PDF",
                key=f"prototype_nomogram_export_pdf_{study_type.lower()}",
                help="Disponible lors de l’intégration dans l’application principale.",
                disabled=True,
                width="stretch",
            )
        with save_col:
            st.button(
                "Sauvegarder",
                key=f"prototype_nomogram_save_{study_type.lower()}",
                help="Disponible lors de l’intégration dans l’application principale.",
                disabled=True,
                width="stretch",
            )
    st.markdown(
        f"""<div class="screen-only" style="white-space:pre-line;">
{situation_instruction}
Ajustez la durée effective d’exposition T (hh:mm).
{assessment_instruction}

Les représentations graphiques sont interactives.

Les durées ou accélérations indiquées aux seuils sont données à titre indicatif.
</div>""",
        unsafe_allow_html=True,
    )

    st.markdown(f"#### {section_title}")

    result = render_nomogram(
        study_type=study_type,
        input_mode_default=input_mode,
        input_mode_storage_key=PROTOTYPE_INPUT_MODE_STORAGE_KEY,
        key=f"nomogramme-a8-{study_type.lower()}",
        show_header=False,
    )
    return str(result["input_mode"])


for domain_code in ("hav", "wbv"):
    # Interrompt le nettoyage automatique des widgets momentanément masqués.
    # Les deux domaines retrouvent ainsi leur sélection propre.
    for state_key in (f"nomogramme-a8-{domain_code}",):
        if state_key in st.session_state:
            st.session_state[state_key] = st.session_state[state_key]


def preserve_previous_domain_selection() -> None:
    previous_study = st.session_state.get("prototype-nomogramme-previous-study")
    if previous_study not in {STUDY_HAV, STUDY_WBV}:
        return
    previous_key = f"nomogramme-a8-{previous_study.lower()}"
    previous_state = st.session_state.get(previous_key)
    if isinstance(previous_state, dict):
        previous_selection = previous_state.get("selection")
    else:
        previous_selection = getattr(previous_state, "selection", None)
    if isinstance(previous_selection, dict):
        st.session_state[f"{previous_key}--persisted-selection"] = dict(previous_selection)
        previous_mode = previous_selection.get("input_mode")
        if previous_mode in VALID_INPUT_MODES:
            st.session_state[PROTOTYPE_INPUT_MODE_KEY] = previous_mode


study_label = st.sidebar.radio(
    "Domaine d’évaluation",
    ["Membres supérieurs (HAV)", "Ensemble du corps (WBV)"],
    key="prototype-nomogramme-study-selector",
    on_change=preserve_previous_domain_selection,
)
active_study_type = STUDY_HAV if study_label.endswith("(HAV)") else STUDY_WBV
previous_study_type = st.session_state.get("prototype-nomogramme-previous-study")
domain_changed = (
    previous_study_type in {STUDY_HAV, STUDY_WBV}
    and previous_study_type != active_study_type
)
if PROTOTYPE_INPUT_MODE_KEY not in st.session_state:
    active_key = f"nomogramme-a8-{active_study_type.lower()}"
    existing = _selection_from_state(st.session_state.get(active_key))
    if existing is None:
        persisted = st.session_state.get(f"{active_key}--persisted-selection")
        existing = dict(persisted) if isinstance(persisted, Mapping) else None
    existing_mode = existing.get("input_mode") if existing else None
    st.session_state[PROTOTYPE_INPUT_MODE_KEY] = (
        existing_mode if existing_mode in VALID_INPUT_MODES else INPUT_MODE_EQUIVALENT
    )
shared_input_mode = st.session_state[PROTOTYPE_INPUT_MODE_KEY]
if domain_changed:
    _set_study_input_mode(active_study_type, shared_input_mode)
st.session_state["prototype-nomogramme-previous-study"] = active_study_type
render_header(active_study_type)
(nomogram_tab,) = st.tabs(
    ["Calculatrice"],
    key="prototype-nomogramme-main-tabs",
)
with nomogram_tab:
    st.session_state[PROTOTYPE_INPUT_MODE_KEY] = render_nomogram_tab(
        active_study_type,
        shared_input_mode,
    )

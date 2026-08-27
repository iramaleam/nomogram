"""Bouton d'impression navigateur pour les exports PDF."""

from __future__ import annotations

import json

import streamlit as st
import streamlit.components.v1 as components


def render_print_pdf_button(tool_name: str, key: str) -> None:
    """Affiche un bouton Streamlit natif qui lance l'impression PDF."""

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
            white-space: nowrap;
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
    if not st.button(
        "Exporter en PDF",
        key=key,
        help="Exporter l’onglet affiché en PDF.",
        width="stretch",
    ):
        return

    safe_tool_name = json.dumps(tool_name, ensure_ascii=False)
    components.html(
        f"""
        <!doctype html>
        <html>
        <body>
          <script>
            const toolName = {safe_tool_name};
            function pad(value) {{
              return String(value).padStart(2, "0");
            }}
            function printTimestamp() {{
              const now = new Date();
              return [
                now.getFullYear(),
                pad(now.getMonth() + 1),
                pad(now.getDate())
              ].join("-") + " - " + [
                pad(now.getHours()),
                pad(now.getMinutes()),
                pad(now.getSeconds())
              ].join("-");
            }}
            function generatedAtText() {{
              const now = new Date();
              return "Document généré le " + [
                pad(now.getDate()),
                pad(now.getMonth() + 1),
                now.getFullYear()
              ].join("/") + " à " + [
                pad(now.getHours()),
                pad(now.getMinutes())
              ].join(":");
            }}
            function cleanWindowsFileName(value) {{
              return value.replace(/[<>:"/\\\\|?*]+/g, " ").replace(/\\s+/g, " ").trim();
            }}
            function ensureGeneratedAt(targetDocument) {{
              let element = targetDocument.querySelector(".print-generated-at");
              if (!element) {{
                element = targetDocument.createElement("div");
                element.className = "print-generated-at";
                const hero = targetDocument.querySelector(".hero");
                if (hero && hero.parentNode) {{
                  hero.insertAdjacentElement("afterend", element);
                }} else {{
                  targetDocument.body.prepend(element);
                }}
              }}
              element.textContent = generatedAtText();
            }}
            const targetWindow = window.parent || window;
            const targetDocument = targetWindow.document || document;
            const previousTitle = targetDocument.title;
            targetDocument.title = cleanWindowsFileName(`${{printTimestamp()}} - ${{toolName}}`);
            ensureGeneratedAt(targetDocument);
            targetWindow.focus();
            setTimeout(() => {{
              targetWindow.print();
            }}, 80);
            setTimeout(() => {{
              targetDocument.title = previousTitle;
            }}, 1500);
          </script>
        </body>
        </html>
        """,
        height=0,
        scrolling=False,
    )

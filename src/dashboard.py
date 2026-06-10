"""Streamlit dashboard for SACO."""

from __future__ import annotations

import asyncio
import os
from html import escape
from typing import Iterable, List

import httpx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.models import AssessmentRequest, AssessmentRun, Framework
from src.orchestrator import AssessmentOrchestrator


EXECUTIVE_COLORS = {
    "bg": "#f6f4ef",
    "ink": "#102a43",
    "accent": "#d97706",
    "good": "#1f7a4d",
    "warn": "#b45309",
    "bad": "#b42318",
    "panel": "#fffdf8",
    "line": "#d8d2c4",
}

FRAMEWORK_COLORS = {
    "ISO27001": "#1f6fba",
    "HITRUST": "#0f766e",
    "NIST": "#d97706",
}


def main() -> None:
    st.set_page_config(
        page_title="SACO",
        page_icon="🛡️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_styles()

    st.markdown(
        """
        <div class="hero-card">
          <h1>SENTINEL AI COMPLIANCE ORCHESTRATOR</h1>
          <p class="hero-subtitle">
            Deterministic compliance evidence with AI limited to explanation.<br/>
            Streamlit front-end for Microsoft Sentinel telemetry, ISO 27001 mapping, AI governance checks, and auditor-ready reporting.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("## Controls")
        selected_frameworks = st.multiselect(
            "Framework scope",
            options=[framework.value for framework in Framework],
            default=[framework.value for framework in Framework],
        )
        run_assessment = st.button("Run Assessment", type="primary", use_container_width=True)
        refresh_data = st.button("Refresh Latest Report", use_container_width=True)
        st.caption("The UI uses the API when available and falls back to local orchestration if needed.")

    if run_assessment:
        st.cache_data.clear()
        assessment = trigger_assessment(selected_frameworks)
    else:
        if refresh_data:
            st.cache_data.clear()
        assessment = get_latest_assessment(selected_frameworks)

    if assessment is None:
        st.error("Unable to load an assessment. Check whether the API is running or rerun the assessment locally.")
        return

    sidebar_metrics(assessment)
    overview_tab, findings_tab, narratives_tab, evidence_tab = st.tabs(
        ["Executive Summary", "Gap Analyzer", "AI Narratives", "Evidence and Walkthrough"]
    )

    with overview_tab:
        render_overview(assessment)

    with findings_tab:
        render_findings(assessment)

    with narratives_tab:
        render_narratives(assessment)

    with evidence_tab:
        render_evidence_and_walkthrough(assessment)


def sidebar_metrics(assessment: AssessmentRun) -> None:
    with st.sidebar:
        st.markdown('<div class="sidebar-section-title">Current Run</div>', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="sidebar-run-grid">
              <div class="sidebar-run-card">
                <div class="sidebar-run-label">Run ID</div>
                <div class="sidebar-run-value sidebar-run-id">{escape(assessment.run_id)}</div>
              </div>
              <div class="sidebar-run-card">
                <div class="sidebar-run-label">Overall Readiness</div>
                <div class="sidebar-run-value">{assessment.overall_score:.1f}%</div>
              </div>
              <div class="sidebar-run-card">
                <div class="sidebar-run-label">Critical / High Gaps</div>
                <div class="sidebar-run-value">{assessment.critical_gap_count}</div>
              </div>
              <div class="sidebar-run-card">
                <div class="sidebar-run-label">Controls Scored</div>
                <div class="sidebar-run-value">{assessment.control_count}</div>
              </div>
            </div>
            <div class="sidebar-status-pill">Status: {escape(assessment.status.value.title())}</div>
            """,
            unsafe_allow_html=True,
        )


def render_overview(assessment: AssessmentRun) -> None:
    framework_df = pd.DataFrame(
        [
            {
                "Framework": framework,
                "Average Score": round(
                    sum(score.score for score in assessment.scores if score.framework.value == framework)
                    / max(1, len([score for score in assessment.scores if score.framework.value == framework])),
                    2,
                ),
            }
            for framework in sorted({score.framework.value for score in assessment.scores})
        ]
    )

    score_df = pd.DataFrame(
        [
            {
                "Control": score.control_id,
                "Framework": score.framework.value,
                "Score": score.score,
                "Maturity": score.maturity.value.replace("_", " ").title(),
            }
            for score in assessment.scores
        ]
    )

    trend_df = history_dataframe()

    col1, col2 = st.columns([1.2, 1.0])
    with col1:
        framework_fig = px.bar(
            framework_df,
            x="Framework",
            y="Average Score",
            text="Average Score",
            color="Framework",
            color_discrete_map=FRAMEWORK_COLORS,
            range_y=[0, 100],
        )
        framework_fig.update_traces(
            texttemplate="%{y:.0f}",
            textposition="outside",
            cliponaxis=False,
            marker_line_color="rgba(16, 42, 67, 0.18)",
            marker_line_width=1.2,
        )
        _style_plotly_figure(framework_fig, xaxis_title="Framework", yaxis_title="Average Score")
        st.plotly_chart(framework_fig, use_container_width=True)

    with col2:
        maturity_counts = score_df["Maturity"].value_counts().reset_index()
        maturity_counts.columns = ["Maturity", "Count"]
        maturity_fig = px.pie(
            maturity_counts,
            names="Maturity",
            values="Count",
            hole=0.55,
            color="Maturity",
            color_discrete_map={
                "Audit Ready": "#1f7a4d",
                "Mostly Ready": "#7aa95c",
                "Partial": "#f59e0b",
                "Not Ready": "#b42318",
            },
        )
        maturity_fig.update_traces(
            textposition="inside",
            textinfo="percent+label",
            textfont={"size": 14, "color": "#102a43"},
            marker={"line": {"color": "#fffdf8", "width": 2}},
        )
        _style_plotly_figure(maturity_fig)
        st.plotly_chart(maturity_fig, use_container_width=True)

    st.markdown("### Control Heatmap")
    heatmap_fig = px.bar(
        score_df.sort_values(by="Score"),
        x="Control",
        y="Score",
        color="Framework",
        color_discrete_map=FRAMEWORK_COLORS,
        range_y=[0, 100],
        text="Maturity",
    )
    heatmap_fig.update_traces(
        textposition="outside",
        cliponaxis=False,
        marker_line_color="rgba(16, 42, 67, 0.18)",
        marker_line_width=1.2,
    )
    _style_plotly_figure(heatmap_fig, xaxis_title="Control", yaxis_title="Score")
    st.plotly_chart(heatmap_fig, use_container_width=True)

    if not trend_df.empty:
        st.markdown("### Assessment Trend")
        trend_fig = px.line(
            trend_df.sort_values("timestamp"),
            x="timestamp",
            y="overall_score",
            markers=True,
        )
        trend_fig.update_traces(
            line_color=EXECUTIVE_COLORS["accent"],
            marker_color=EXECUTIVE_COLORS["ink"],
            line_width=3,
            marker_size=10,
        )
        _style_plotly_figure(trend_fig, xaxis_title="Assessment Timestamp", yaxis_title="Overall Score")
        st.plotly_chart(trend_fig, use_container_width=True)


def render_findings(assessment: AssessmentRun) -> None:
    findings_df = pd.DataFrame(
        [
            {
                "Gap ID": gap.id,
                "Control": gap.control_id,
                "Framework": gap.framework.value,
                "Gap Type": gap.gap_type.value,
                "Risk": gap.risk.value,
                "Description": gap.description,
                "Remediation": gap.remediation,
                "Evidence ID": gap.evidence.get("evidence_id", ""),
            }
            for gap in assessment.gaps
        ]
    )
    st.markdown("### Findings Table")
    st.dataframe(findings_df, use_container_width=True, hide_index=True)

    risk_counts = findings_df["Risk"].value_counts().reset_index()
    risk_counts.columns = ["Risk", "Count"]
    fig = px.bar(
        risk_counts,
        x="Risk",
        y="Count",
        color="Risk",
        color_discrete_map={
            "critical": EXECUTIVE_COLORS["bad"],
            "high": "#d92d20",
            "medium": EXECUTIVE_COLORS["warn"],
            "low": EXECUTIVE_COLORS["good"],
        },
        text="Count",
    )
    fig.update_traces(
        textposition="outside",
        cliponaxis=False,
        marker_line_color="rgba(16, 42, 67, 0.18)",
        marker_line_width=1.2,
    )
    _style_plotly_figure(fig, xaxis_title="Risk", yaxis_title="Count")
    st.plotly_chart(fig, use_container_width=True)


def render_narratives(assessment: AssessmentRun) -> None:
    narrative_lookup = {narrative.control_id: narrative for narrative in assessment.narratives}
    score_lookup = {score.control_id: score for score in assessment.scores}

    for control_id in score_lookup:
        score = score_lookup[control_id]
        narrative = narrative_lookup[control_id]
        with st.container(border=True):
            st.markdown(f"### {control_id} · {score.framework.value}")
            summary_col, score_col = st.columns([0.62, 0.38], gap="large")

            with summary_col:
                st.markdown(
                    f'<div class="narrative-summary">{escape(narrative.summary)}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="narrative-explanation">{escape(score.explanation)}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    (
                        '<div class="narrative-badge-row">'
                        f'<span class="narrative-badge">Framework: {escape(score.framework.value)}</span>'
                        f'<span class="narrative-badge">Maturity: {escape(score.maturity.value.replace("_", " ").title())}</span>'
                        f'<span class="narrative-badge">Confidence: {score.confidence}%</span>'
                        "</div>"
                    ),
                    unsafe_allow_html=True,
                )

            with score_col:
                st.markdown(
                    (
                        '<div class="narrative-score-panel-head">'
                        '<div class="narrative-score-kicker">Readiness Score</div>'
                        f'<div class="narrative-score-caption">{escape(control_id)} performance snapshot</div>'
                        "</div>"
                    ),
                    unsafe_allow_html=True,
                )
                gauge = go.Figure(
                    go.Indicator(
                        mode="gauge+number",
                        value=score.score,
                        number={"font": {"size": 48, "color": EXECUTIVE_COLORS["ink"]}},
                        gauge={
                            "axis": {"range": [0, 100]},
                            "bar": {"color": EXECUTIVE_COLORS["accent"]},
                            "steps": [
                                {"range": [0, 40], "color": "#fde2e1"},
                                {"range": [40, 70], "color": "#fff1cc"},
                                {"range": [70, 90], "color": "#e5f2d8"},
                                {"range": [90, 100], "color": "#cde7d3"},
                            ],
                        },
                    )
                )
                gauge.update_layout(
                    paper_bgcolor=EXECUTIVE_COLORS["panel"],
                    height=280,
                    margin={"l": 10, "r": 10, "t": 20, "b": 0},
                )
                st.plotly_chart(
                    gauge,
                    use_container_width=True,
                    key=f"narrative-gauge-{control_id}",
                )
                stat_left, stat_right = st.columns(2, gap="small")
                with stat_left:
                    st.markdown(
                        f'<div class="narrative-mini-card"><span>Residual Risk</span><strong>{escape(narrative.residual_risk)}</strong></div>',
                        unsafe_allow_html=True,
                    )
                with stat_right:
                    st.markdown(
                        f'<div class="narrative-mini-card"><span>Gaps Cited</span><strong>{len(narrative.gaps_cited)}</strong></div>',
                        unsafe_allow_html=True,
                    )

            detail_left, detail_right = st.columns([0.45, 0.55], gap="large")
            with detail_left:
                st.markdown(
                    (
                        '<div class="narrative-detail-card">'
                        '<div class="narrative-detail-title">Evidence and Gaps</div>'
                        f'<div class="narrative-detail-line"><strong>Evidence cited:</strong> {_format_reference_list(narrative.evidence_cited)}</div>'
                        f'<div class="narrative-detail-line"><strong>Gaps cited:</strong> {_format_reference_list(narrative.gaps_cited)}</div>'
                        "</div>"
                    ),
                    unsafe_allow_html=True,
                )
            with detail_right:
                st.markdown(
                    (
                        '<div class="narrative-detail-card narrative-detail-card-accent">'
                        '<div class="narrative-detail-title">Recommendation</div>'
                        f'<div class="narrative-detail-line"><strong>Residual risk:</strong> {escape(narrative.residual_risk)}</div>'
                        f'<div class="narrative-detail-line"><strong>Recommended action:</strong> {escape(narrative.recommendation)}</div>'
                        "</div>"
                    ),
                    unsafe_allow_html=True,
                )


def render_evidence_and_walkthrough(assessment: AssessmentRun) -> None:
    evidence_df = pd.DataFrame(
        [
            {
                "Evidence ID": evidence.id,
                "Source": evidence.source,
                "Type": evidence.evidence_type,
                "Summary": evidence.summary,
                "Collected At": evidence.collected_at.isoformat(),
            }
            for evidence in assessment.evidence_catalog
        ]
    )
    st.markdown("### Evidence Catalog")
    st.dataframe(evidence_df, use_container_width=True, hide_index=True)

    st.markdown("### CISO Walkthrough")
    st.markdown(
        """
        **ISO/IEC 27001:2013 A.12.4 and ISO/IEC 27001:2022 A.8.15 Logging**

        This platform continuously verifies that the log sources a CISO expects to rely on for audit and detection are actually present, fresh, retained, and operational. The deterministic engine checks required Sentinel tables, ingestion freshness, connector failures, alert-to-incident linkage, and retention settings. Those findings are persisted as evidence, scored in code, and surfaced in a report auditors can trace back to specific evidence IDs.

        **ISO/IEC 27001:2022 A.5.1 Policies for Information Security, adapted here to AI policy governance**

        SACO itself uses AI, so it must prove that AI use is governed. The platform evaluates the local AI policy artifact for ownership, approval, review cadence, and required governance sections. The LLM is constrained to explanation only, protected against prompt injection, and every assessment run is audit-logged. That combination shows both policy existence and disciplined execution of the policy.
        """
    )

    score_lookup = {score.control_id: score for score in assessment.scores}
    walkthrough_controls = [control for control in ("ISO27001-A.12.4", "ISO27001-A.5.1") if control in score_lookup]
    for control_id in walkthrough_controls:
        score = score_lookup[control_id]
        st.markdown(
            (
                '<div class="walkthrough-callout">'
                f'<div class="walkthrough-callout-title">{escape(control_id)}</div>'
                f'<div class="walkthrough-callout-body">'
                f'Readiness <strong>{score.score}%</strong> '
                f'({escape(score.maturity.value.replace("_", " "))}) '
                f'with confidence <strong>{score.confidence}%</strong>.'
                "</div></div>"
            ),
            unsafe_allow_html=True,
        )


@st.cache_data(ttl=15, show_spinner=False)
def get_latest_assessment(selected_frameworks: Iterable[str]) -> AssessmentRun | None:
    frameworks = list(selected_frameworks)
    assessment = call_api_latest()
    if assessment is not None:
        return assessment
    return run_local_assessment(frameworks, force_refresh=False)


def trigger_assessment(selected_frameworks: Iterable[str]) -> AssessmentRun | None:
    frameworks = list(selected_frameworks)
    assessment = call_api_run(frameworks)
    if assessment is not None:
        return assessment
    return run_local_assessment(frameworks, force_refresh=True)


def api_base_url() -> str:
    return os.getenv("SACO_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def call_api_latest() -> AssessmentRun | None:
    try:
        with httpx.Client(timeout=20.0) as client:
            response = client.get(f"{api_base_url()}/api/v1/latest")
            response.raise_for_status()
            return AssessmentRun.model_validate(response.json())
    except Exception:
        return None


def call_api_run(frameworks: List[str]) -> AssessmentRun | None:
    payload = {
        "frameworks": frameworks,
        "force_refresh": True,
    }
    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(f"{api_base_url()}/api/v1/run", json=payload)
            response.raise_for_status()
            return AssessmentRun.model_validate(response.json())
    except Exception:
        return None


def history_dataframe() -> pd.DataFrame:
    try:
        with httpx.Client(timeout=20.0) as client:
            response = client.get(f"{api_base_url()}/api/v1/history")
            response.raise_for_status()
            payload = response.json()
            return pd.DataFrame(payload)
    except Exception:
        return pd.DataFrame()


def run_local_assessment(frameworks: List[str], force_refresh: bool) -> AssessmentRun:
    request = AssessmentRequest(
        frameworks=[Framework(item) for item in frameworks] or list(Framework),
        force_refresh=force_refresh,
    )
    orchestrator = AssessmentOrchestrator()
    return asyncio.run(orchestrator.run(request) if force_refresh else orchestrator.latest_or_run())


def _format_reference_list(values: List[str]) -> str:
    cleaned = [escape(value) for value in values if value]
    if not cleaned:
        return "None"
    return ", ".join(cleaned)


def _style_plotly_figure(
    fig: go.Figure,
    xaxis_title: str | None = None,
    yaxis_title: str | None = None,
) -> None:
    fig.update_layout(
        paper_bgcolor=EXECUTIVE_COLORS["panel"],
        plot_bgcolor=EXECUTIVE_COLORS["panel"],
        font={
            "family": "Avenir Next, IBM Plex Sans, sans-serif",
            "color": EXECUTIVE_COLORS["ink"],
            "size": 15,
        },
        margin={"l": 24, "r": 24, "t": 24, "b": 24},
        legend={
            "font": {"size": 14, "color": EXECUTIVE_COLORS["ink"]},
            "title": {"font": {"size": 14, "color": EXECUTIVE_COLORS["ink"]}},
        },
    )
    fig.update_xaxes(
        title_text=xaxis_title,
        title_font={"size": 15, "color": EXECUTIVE_COLORS["ink"]},
        tickfont={"size": 13, "color": EXECUTIVE_COLORS["ink"]},
        color=EXECUTIVE_COLORS["ink"],
        linecolor="rgba(16, 42, 67, 0.35)",
        tickcolor="rgba(16, 42, 67, 0.35)",
        showgrid=False,
        automargin=True,
    )
    fig.update_yaxes(
        title_text=yaxis_title,
        title_font={"size": 15, "color": EXECUTIVE_COLORS["ink"]},
        tickfont={"size": 13, "color": EXECUTIVE_COLORS["ink"]},
        color=EXECUTIVE_COLORS["ink"],
        gridcolor="rgba(16, 42, 67, 0.30)",
        zerolinecolor="rgba(16, 42, 67, 0.35)",
        linecolor="rgba(16, 42, 67, 0.35)",
        tickcolor="rgba(16, 42, 67, 0.35)",
        automargin=True,
    )
    fig.update_coloraxes(
        colorbar={
            "tickfont": {"size": 13, "color": EXECUTIVE_COLORS["ink"]},
            "title": {"font": {"size": 14, "color": EXECUTIVE_COLORS["ink"]}},
        }
    )


def _inject_styles() -> None:
    st.markdown(
        f"""
        <style>
        .stApp {{
            background:
                radial-gradient(circle at top left, rgba(217, 119, 6, 0.18), transparent 24%),
                linear-gradient(180deg, #f7f4ed 0%, #efe8dc 100%);
            color: {EXECUTIVE_COLORS["ink"]};
            font-family: Avenir Next, IBM Plex Sans, sans-serif;
        }}
        .hero-card {{
            background: linear-gradient(135deg, rgba(16, 42, 67, 0.97), rgba(26, 95, 122, 0.93));
            padding: 1.8rem 2rem 1.6rem;
            border-radius: 22px;
            color: #fff8ef;
            margin-bottom: 1.2rem;
            box-shadow: 0 24px 60px rgba(16, 42, 67, 0.22);
        }}
        .hero-card h1 {{
            margin: 0;
            font-family: "Iowan Old Style", "Palatino Linotype", serif;
            font-size: clamp(2rem, 4vw, 3.35rem);
            line-height: 1.06;
            letter-spacing: 0.04em;
            text-transform: uppercase;
        }}
        .hero-subtitle {{
            margin: 0.85rem 0 0;
            max-width: 980px;
            font-size: 1rem;
            line-height: 1.65;
            font-weight: 500;
            color: rgba(255, 248, 239, 0.88);
        }}
        .stTabs [data-baseweb="tab-list"] {{
            gap: 0.65rem;
            background: rgba(255, 253, 248, 0.72);
            padding: 0.45rem;
            border: 1px solid rgba(16, 42, 67, 0.08);
            border-radius: 18px;
            margin: 0.15rem 0 1rem;
        }}
        .stTabs [data-baseweb="tab"] {{
            height: auto;
            min-height: 0;
            padding: 0.8rem 1rem;
            border-radius: 14px;
            background: transparent;
            color: rgba(16, 42, 67, 0.72);
            font-size: 0.98rem;
            font-weight: 700;
            border: 1px solid transparent;
            transition: all 120ms ease;
        }}
        .stTabs [data-baseweb="tab"]:hover {{
            background: rgba(16, 42, 67, 0.06);
            color: {EXECUTIVE_COLORS["ink"]};
        }}
        .stTabs [aria-selected="true"] {{
            background: linear-gradient(135deg, rgba(16, 42, 67, 0.96), rgba(26, 95, 122, 0.9));
            color: #fff8ef !important;
            border-color: rgba(16, 42, 67, 0.18);
            box-shadow: 0 10px 24px rgba(16, 42, 67, 0.14);
        }}
        .stTabs [data-baseweb="tab-highlight"] {{
            background: transparent;
        }}
        .sidebar-section-title {{
            margin: 1.1rem 0 0.8rem;
            font-size: 1.55rem;
            font-weight: 800;
            color: #ffffff;
        }}
        .sidebar-run-grid {{
            display: grid;
            gap: 0.8rem;
        }}
        .sidebar-run-card {{
            background: linear-gradient(180deg, rgba(255,255,255,0.96), rgba(244, 240, 231, 0.93));
            border: 1px solid rgba(16, 42, 67, 0.14);
            border-radius: 18px;
            padding: 0.9rem 0.95rem;
            box-shadow: 0 12px 30px rgba(7, 18, 31, 0.18);
        }}
        .sidebar-run-label {{
            font-size: 0.77rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: rgba(16, 42, 67, 0.62);
            margin-bottom: 0.38rem;
        }}
        .sidebar-run-value {{
            color: #102a43;
            font-size: 2rem;
            line-height: 1.1;
            font-weight: 800;
        }}
        .sidebar-run-id {{
            font-size: 1.2rem;
            word-break: break-word;
        }}
        .sidebar-status-pill {{
            margin-top: 0.85rem;
            padding: 0.7rem 0.9rem;
            border-radius: 999px;
            text-align: center;
            font-size: 0.92rem;
            font-weight: 700;
            color: #eaf6ef;
            background: linear-gradient(135deg, rgba(31, 122, 77, 0.95), rgba(24, 94, 61, 0.96));
            box-shadow: 0 10px 24px rgba(11, 52, 33, 0.25);
        }}
        .walkthrough-callout {{
            background: linear-gradient(135deg, rgba(16, 42, 67, 0.96), rgba(26, 95, 122, 0.88));
            border-left: 6px solid #d97706;
            border-radius: 14px;
            padding: 0.95rem 1rem;
            margin: 0.7rem 0;
            box-shadow: 0 16px 34px rgba(16, 42, 67, 0.12);
        }}
        .walkthrough-callout-title {{
            color: #fff8ef;
            font-size: 0.96rem;
            font-weight: 800;
            margin-bottom: 0.28rem;
        }}
        .walkthrough-callout-body {{
            color: rgba(255, 248, 239, 0.94);
            font-size: 0.98rem;
            line-height: 1.55;
        }}
        .narrative-summary {{
            font-size: 1.08rem;
            line-height: 1.65;
            font-weight: 700;
            color: #102a43;
            margin-bottom: 0.7rem;
        }}
        .narrative-explanation {{
            font-size: 0.98rem;
            line-height: 1.7;
            color: rgba(16, 42, 67, 0.86);
            margin-bottom: 0.85rem;
        }}
        .narrative-badge-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.55rem;
            margin: 0.2rem 0 0.45rem;
        }}
        .narrative-badge {{
            display: inline-flex;
            align-items: center;
            padding: 0.45rem 0.7rem;
            border-radius: 999px;
            background: rgba(16, 42, 67, 0.08);
            border: 1px solid rgba(16, 42, 67, 0.10);
            color: #102a43;
            font-size: 0.88rem;
            font-weight: 700;
        }}
        .narrative-score-panel-head {{
            background: linear-gradient(135deg, rgba(16, 42, 67, 0.96), rgba(26, 95, 122, 0.9));
            border-radius: 16px;
            padding: 0.95rem 1rem;
            margin-bottom: 0.55rem;
            box-shadow: 0 16px 28px rgba(16, 42, 67, 0.12);
        }}
        .narrative-score-kicker {{
            color: rgba(255, 248, 239, 0.78);
            font-size: 0.78rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            margin-bottom: 0.2rem;
        }}
        .narrative-score-caption {{
            color: #fff8ef;
            font-size: 1rem;
            font-weight: 700;
            line-height: 1.4;
        }}
        .narrative-mini-card {{
            background: linear-gradient(180deg, rgba(255,255,255,0.96), rgba(244, 240, 231, 0.93));
            border: 1px solid rgba(16, 42, 67, 0.10);
            border-radius: 14px;
            padding: 0.75rem 0.85rem;
            min-height: 84px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            box-shadow: 0 12px 24px rgba(16, 42, 67, 0.08);
        }}
        .narrative-mini-card span {{
            color: rgba(16, 42, 67, 0.62);
            font-size: 0.78rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.25rem;
        }}
        .narrative-mini-card strong {{
            color: #102a43;
            font-size: 1.15rem;
            font-weight: 800;
        }}
        .narrative-detail-card {{
            background: rgba(255, 253, 248, 0.9);
            border: 1px solid rgba(16, 42, 67, 0.10);
            border-radius: 16px;
            padding: 1rem 1.05rem;
            min-height: 150px;
            box-shadow: 0 14px 28px rgba(16, 42, 67, 0.08);
        }}
        .narrative-detail-card-accent {{
            background: linear-gradient(135deg, rgba(16, 42, 67, 0.96), rgba(26, 95, 122, 0.9));
            border-color: rgba(16, 42, 67, 0.18);
        }}
        .narrative-detail-title {{
            color: #102a43;
            font-size: 0.98rem;
            font-weight: 800;
            margin-bottom: 0.55rem;
        }}
        .narrative-detail-card-accent .narrative-detail-title,
        .narrative-detail-card-accent .narrative-detail-line {{
            color: #fff8ef;
        }}
        .narrative-detail-line {{
            color: rgba(16, 42, 67, 0.88);
            font-size: 0.96rem;
            line-height: 1.65;
            margin-bottom: 0.45rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()

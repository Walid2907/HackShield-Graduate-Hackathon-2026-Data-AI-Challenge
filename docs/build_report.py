"""Generates docs/VeriClaim_Report.pdf -- the short presentation BRIEF.md's "Livrables
attendus" asks for (approach, architecture, results), in English. Not part of the graded
pipeline:
needs `pip install reportlab` separately (not a `vericlaim` runtime dependency), and is not
covered by `make lint`/`make test`. Pulls real numbers from results/metrics.json rather
than hardcoding them, so the report can't silently drift from the actual pipeline output.

Run: python3 docs/build_report.py  (or `make report`)
"""

from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = REPO_ROOT / "results" / "metrics.json"
OUTPUT_PATH = REPO_ROOT / "docs" / "VeriClaim_Report.pdf"

_GREEN = colors.HexColor("#1b5e20")
_AMBER = colors.HexColor("#7a5c00")
_RED = colors.HexColor("#7a1020")
_GREY = colors.HexColor("#555555")

_ROUTE_COLOR = {"automatic": _GREEN, "human_review": _AMBER, "fraud_review": _RED}


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="VCTitle",
            parent=styles["Title"],
            fontSize=22,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCSubtitle",
            parent=styles["Normal"],
            fontSize=12,
            textColor=_GREY,
            alignment=TA_CENTER,
            spaceAfter=18,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCH1",
            parent=styles["Heading1"],
            fontSize=15,
            spaceBefore=9,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCH2",
            parent=styles["Heading2"],
            fontSize=12,
            spaceBefore=6,
            spaceAfter=3,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCBody",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
        )
    )
    styles.add(
        ParagraphStyle(
            name="VCMuted",
            parent=styles["Normal"],
            fontSize=9,
            textColor=_GREY,
            leading=12,
        )
    )
    return styles


def _load_metrics() -> dict:
    if not METRICS_PATH.exists():
        raise FileNotFoundError(f"{METRICS_PATH} missing -- run `make eval` first.")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def _bullets(items: list[str], styles) -> ListFlowable:
    return ListFlowable(
        [ListItem(Paragraph(item, styles["VCBody"]), spaceBefore=2) for item in items],
        bulletType="bullet",
        leftIndent=14,
    )


def _case_table(metrics: dict, styles) -> Table:
    header = ["Claim", "Decision", "Route", "Risk", "References"]
    rows = [header]
    for case in metrics["cases"]:
        rows.append(
            [
                case["claim_id"],
                case["decision"],
                case["route"],
                case["fraud_risk"],
                "valid" if case["citations_ok"] else "missing",
            ]
        )
    table = Table(rows, colWidths=[3.1 * cm, 3.0 * cm, 3.2 * cm, 3.0 * cm, 2.5 * cm])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f8")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for i, case in enumerate(metrics["cases"], start=1):
        route_color = _ROUTE_COLOR.get(case["route"], colors.black)
        style.append(("TEXTCOLOR", (2, i), (2, i), route_color))
    table.setStyle(TableStyle(style))
    return table


def _confusion_table(matrix: dict) -> Table:
    buckets = ("low", "unknown", "high")
    rows = [["expected \\ predicted", *buckets]]
    for expected in buckets:
        row = matrix.get(expected, {})
        rows.append([expected, *(str(row.get(b, 0)) for b in buckets)])
    table = Table(rows, colWidths=[3.5 * cm] + [2.2 * cm] * 3)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
                ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    return table


def _perturbation_table(perturbations: list[dict]) -> Table:
    rows = [["Trap", "Decision", "Route", "Result"]]
    for p in perturbations:
        rows.append([p["name"], p["decision"], p["route"], "caught" if p["passed"] else "missed"])
    table = Table(rows, colWidths=[4.5 * cm, 3.5 * cm, 3.5 * cm, 2.5 * cm])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
    ]
    for i, p in enumerate(perturbations, start=1):
        style.append(("TEXTCOLOR", (3, i), (3, i), _GREEN if p["passed"] else _RED))
    table.setStyle(TableStyle(style))
    return table


def build(output_path: Path | None = None) -> Path:
    output_path = output_path or OUTPUT_PATH
    metrics = _load_metrics()
    styles = _styles()
    story = []
    code = "<font face='Courier'>{}</font>".format
    auto = code('"auto"')

    story.append(Paragraph("VeriClaim", styles["VCTitle"]))
    story.append(
        Paragraph(
            "Multimodal triage of car insurance claims -- Advanced level of the HackShield "
            "Graduate Hackathon 2026 (Data &amp; AI Challenge)",
            styles["VCSubtitle"],
        )
    )

    story.append(Paragraph("1. Overview", styles["VCH1"]))
    story.append(
        Paragraph(
            "VeriClaim receives a multimodal car insurance claim (form, damage pictures, "
            "repair quote) and produces a traceable decision file: a coverage decision "
            "backed by citations of the policy, an explainable fraud risk score and a "
            "draft settlement letter. Research prototype; VeriClaim Mutual is fictional "
            "and all data is synthetic.",
            styles["VCBody"],
        )
    )

    story.append(Paragraph("2. Architecture", styles["VCH1"]))
    story.append(
        Paragraph(
            "A complete multimodal chain, parallel orchestration by a coordinator that is "
            "code (never a language model), an arbiter blind to the raw documents, a review "
            "portal and an evaluation dashboard: the full scope of the Advanced level "
            "(BRIEF.md).",
            styles["VCBody"],
        )
    )
    story.append(Paragraph("Static graph (orchestrator.py):", styles["VCH2"]))
    story.append(
        Paragraph(
            "input check &rarr; specialised agents form / quote / image / audio (in "
            "parallel) &rarr; risk signals / consistency audit (in parallel) &rarr; policy "
            "clauses &rarr; blind arbiter &rarr; citation check &rarr; letter writer",
            styles["VCBody"],
        )
    )
    story.append(Spacer(1, 6))
    story.append(
        _bullets(
            [
                "<b>EvidenceStore</b>: a typed schema boundary (Pydantic + JSON Schema) -- "
                "the specialists write to it, the downstream steps read only from it.",
                f"<b>Blind arbiter</b> ({code('arbiter.py')}): a single input, the "
                f"{code('EvidenceStore')} -- no file/IO import, checked by an AST-level "
                "test and by a test that deletes every raw file before replaying the "
                "decision.",
                "<b>Citation validator</b>: any citation of an unknown id is rejected "
                f"explicitly ({code('citation_invalid')}), never silently fixed.",
                "<b>5 named error states</b> (invalid_input, low_quality, "
                "extraction_failed, citation_invalid, needs_human_review) -- the graph "
                "always runs to the end; a failure becomes an observable state, not a "
                "crash.",
                f"<b>Jury portal</b>: a Next.js / TypeScript / Tailwind app ({code('frontend/')}) "
                "-- the 4 claims, the full pipeline, submitting a new claim through the "
                f"local API ({code('make api')}) -- plus a self-contained static page "
                f"({code('make portal')}). Citations always resolved to their real text.",
            ],
            styles,
        )
    )

    story.append(
        Paragraph("3. Technical choices: deterministic over probabilistic", styles["VCH1"])
    )
    story.append(
        Paragraph(
            "The system runs as deterministic Python, with no API key and no model call, "
            "wherever a rule is enough (details per milestone: "
            f"{code('docs/decisions.md')}):",
            styles["VCBody"],
        )
    )
    story.append(
        _bullets(
            [
                f"A single possible domain ({auto}) in the schema: an assertion, not a "
                "zero-shot classifier.",
                "5 known policy clauses: a deterministic lookup table, no BM25/dense "
                "retrieval.",
                "Fraud score: 4 named, weighted signals, each documented -- never presented "
                "as proof (\"risk signals\", never \"fraud detected\").",
                "Pictures: rules first -- the demo drawings are read by a lexicon of damage "
                "areas and colours; only a picture the rules cannot read goes to the local "
                f"vision model (see {code('docs/limits.md')}).",
            ],
            styles,
        )
    )
    story.append(
        Paragraph(
            f"<b>Local models</b> (Ollama on the machine, {code('/pick-model')}, "
            f"Apache-2.0/MIT licenses in {code('models/')}): an alternative arbiter, "
            "picture reader and letter writer, each under the same safety net -- "
            "citations checked and regenerated (at most 2 attempts, otherwise "
            f"{code('citation_invalid')}), a letter rejected if it breaks a rule "
            "(fraud accusation, uncited clause), a closed picture vocabulary. Arbiter and "
            "letter: only on request; vision: on by default, but only for what the rules "
            f"cannot read. No cloud API; {code('make test')} and {code('make eval')} never "
            "call a model.",
            styles["VCBody"],
        )
    )

    story.append(
        KeepTogether(
            [
                Paragraph("4. Results on the 4 synthetic cases", styles["VCH1"]),
                Paragraph(
                    f"The 4 cases in {code('data/synthetic-dataset')} reproduce the "
                    f"expected behaviour exactly, checked by {code('make run')} and by the "
                    "test suite:",
                    styles["VCBody"],
                ),
                Spacer(1, 4),
                _case_table(metrics, styles),
            ]
        )
    )

    story.append(Paragraph("5. Evaluation measures", styles["VCH1"]))
    story.append(
        Paragraph(
            "<b>Dev set only</b>: these 4 cases are the only labelled data, used "
            "throughout development -- not a separate held-out set. Said explicitly here "
            f"rather than presented as generalisation (see {code('results/report.md')}, "
            f"{code('docs/limits.md')}).",
            styles["VCBody"],
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        _bullets(
            [
                f"Decision accuracy: <b>{metrics['decision_accuracy']:.0%}</b>",
                f"Route accuracy: <b>{metrics['route_accuracy']:.0%}</b>",
                f"Risk-level accuracy: <b>{metrics['fraud_confusion_accuracy']:.0%}</b>",
                f"Invalid citations: <b>{metrics['invalid_citation_rate']:.0%}</b> "
                "(must be 0%)",
                f"Mean latency per claim: <b>{metrics['latency_mean_ms']:.2f} ms</b> "
                "(deterministic Python, no model or network call)",
            ],
            styles,
        )
    )
    story.append(
        KeepTogether(
            [
                Paragraph("Confusion matrix (fraud risk)", styles["VCH2"]),
                _confusion_table(metrics["fraud_confusion_matrix"]),
            ]
        )
    )
    story.append(
        KeepTogether(
            [
                Paragraph("Traps (variants of the dev set)", styles["VCH2"]),
                _perturbation_table(metrics["perturbations"]),
            ]
        )
    )
    story.append(
        Paragraph(
            "Precision, recall and F1 are not computed on 4 labelled cases: at this scale "
            "they would be a ratio of small integers that looks more rigorous than it is. "
            "The confusion matrix above is the honest version of the same information.",
            styles["VCMuted"],
        )
    )

    story.append(Paragraph("6. Known limits and next steps", styles["VCH1"]))
    story.append(
        _bullets(
            [
                "No separate held-out set (top-priority next step).",
                f"Local models are never required: {code('make test')} and "
                f"{code('make run')} on the demo claims stay 100% deterministic without a "
                "model. No audio agent (BONUS, no audio data available).",
                "Pictures: the local vision model reads 2 of the 3 demo drawings and can "
                "wrongly pick a known area; it is therefore only used for what the rules "
                f"cannot read, otherwise {code('extraction_failed')}.",
                "Portal: a minimal local API (standard library, 127.0.0.1, no "
                f"authentication) and claims stored in {code('data/inbox/')}, no "
                "database: built for a demo on a single machine.",
            ],
            styles,
        )
    )

    story.append(Paragraph("Going further", styles["VCH2"]))
    story.append(
        Paragraph(
            f"{code('make install &amp;&amp; make test')} -- "
            f"{code('make run CLAIM=CLM-SYN-001')} -- {code('make eval')} -- "
            f"{code('make api')} + {code('make web')}. Demo video: "
            f"{code('demo/vericlaim-demo.mp4')}. Full details: {code('README.md')}, "
            f"{code('docs/decisions.md')}, {code('docs/limits.md')}, "
            f"{code('docs/demo-script.md')}.",
            styles["VCBody"],
        )
    )

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=1.7 * cm,
        rightMargin=1.7 * cm,
        topMargin=1.3 * cm,
        bottomMargin=1.3 * cm,
        title="VeriClaim -- Report",
        author="VeriClaim team",
    )
    doc.build(story)
    return output_path


if __name__ == "__main__":
    path = build()
    print(f"wrote {path}")

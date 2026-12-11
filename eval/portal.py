"""Static review portal + eval dashboard (PLAN.md M13).

BRIEF.md's Advanced level names "portail de revue et tableau de bord d'evaluation" as part
of the target architecture (CLAUDE.md: "a human review portal and an evaluation
dashboard"). No Next.js this session: PLAN.md's own 2-hour strategy already named this
exact fallback -- "a single static HTML page rendering results/report.md is a cheaper
substitute than a full app." One self-contained HTML file, no JS framework, no network
asset, no server: `make portal` -> `results/portal.html`.

Reads `results/metrics.json` (written by `make eval`) for the dashboard section, and runs
the 4 synthetic cases fresh through the real pipeline for the review cards -- metrics.json
doesn't carry full evidence text, trace detail or letter text, only the aggregate numbers.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

from vericlaim.contract.retriever import clause_evidence_id
from vericlaim.ingest import REPO_ROOT
from vericlaim.orchestrator import ClaimOutcome, run_claim
from vericlaim.schemas import Decision, EvidenceStore

RESULTS_DIR = REPO_ROOT / "results"
METRICS_PATH = RESULTS_DIR / "metrics.json"
CASE_IDS = ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"]

_ROUTE_BADGE = {
    "automatic": "badge-auto",
    "human_review": "badge-review",
    "fraud_review": "badge-fraud",
}


def _esc(value: object) -> str:
    return html.escape(str(value))


def _load_metrics() -> dict:
    if not METRICS_PATH.exists():
        raise FileNotFoundError(
            f"{METRICS_PATH} does not exist -- run `make eval` before `make portal`."
        )
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


def _citation_text(citation_id: str, store: EvidenceStore) -> str:
    """Resolves a citation id (an evidence id or a clause id like "C-01") to the actual
    text a human reviewer would check it against -- never just the bare id."""
    evidence_id = citation_id if citation_id.startswith("ev-") else clause_evidence_id(citation_id)
    evidence = store.get(evidence_id)
    return evidence.claim if evidence is not None else "(introuvable dans l'EvidenceStore)"


def _render_citations(decision: Decision, store: EvidenceStore) -> str:
    if not decision.citations:
        return "<p class=\"muted\">Aucune citation.</p>"
    items = "".join(
        f"<li><code>{_esc(cid)}</code> &mdash; {_esc(_citation_text(cid, store))}</li>"
        for cid in decision.citations
    )
    return f"<ul class=\"citations\">{items}</ul>"


def _render_signals(decision: Decision) -> str:
    if not decision.fraud_signals:
        return "<p class=\"muted\">Aucun signal de risque.</p>"
    items = "".join(f"<li>{_esc(signal)}</li>" for signal in decision.fraud_signals)
    return f"<ul class=\"signals\">{items}</ul>"


def _render_trace(outcome: ClaimOutcome) -> str:
    rows = []
    for step in outcome.trace:
        row_class = "trace-error" if step.status == "error" else ""
        rows.append(
            f"<tr class=\"{row_class}\"><td>{_esc(step.name)}</td>"
            f"<td>{_esc(step.status)}</td><td>{step.latency_ms:.3f} ms</td>"
            f"<td>{_esc(step.detail or '')}</td></tr>"
        )
    return (
        "<table class=\"trace\"><thead><tr><th>Etape</th><th>Statut</th>"
        f"<th>Latence</th><th>Detail</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def _render_case_card(outcome: ClaimOutcome) -> str:
    decision = outcome.decision
    badge_class = _ROUTE_BADGE.get(decision.route, "")
    error_badge = (
        f"<span class=\"badge badge-error\">agent error: "
        f"{_esc(', '.join(e.value for e in decision.error_states))}</span>"
        if decision.error_states
        else ""
    )
    return f"""
    <section class="case-card">
      <h3>{_esc(outcome.claim_id)}</h3>
      <p class="summary">
        <span class="badge {badge_class}">{_esc(decision.route)}</span>
        <strong>{_esc(decision.decision)}</strong>
        &mdash; fraude {decision.fraud_score:.2f}, confiance {decision.confidence:.2f}
        {error_badge}
      </p>
      <p class="explanation">{_esc(decision.explanation)}</p>
      <h4>Signaux de fraude (jamais une preuve)</h4>
      {_render_signals(decision)}
      <h4>Citations (resolues vers leur texte)</h4>
      {_render_citations(decision, outcome.store)}
      <h4>Trace d'execution</h4>
      {_render_trace(outcome)}
      <h4>Lettre generee</h4>
      <pre class="letter">{_esc(outcome.letter_text)}</pre>
    </section>
    """


def _render_confusion_matrix(matrix: dict) -> str:
    buckets = ("low", "unknown", "high")
    header = "".join(f"<th>{b}</th>" for b in buckets)
    rows = []
    for expected in buckets:
        row = matrix.get(expected, {})
        cells = "".join(f"<td>{row.get(predicted, 0)}</td>" for predicted in buckets)
        rows.append(f"<tr><th>{expected}</th>{cells}</tr>")
    return (
        "<table class=\"confusion\"><thead><tr><th>attendu \\ predit</th>"
        f"{header}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def _render_dashboard(metrics: dict) -> str:
    perturbation_rows = "".join(
        f"<tr><td>{_esc(p['name'])}</td><td>{_esc(p['decision'])}</td>"
        f"<td>{_esc(p['route'])}</td><td>{_esc(', '.join(p['error_states']) or '-')}</td>"
        f"<td class=\"{'pass' if p['passed'] else 'fail'}\">"
        f"{'PASS' if p['passed'] else 'FAIL'}</td></tr>"
        for p in metrics["perturbations"]
    )
    return f"""
    <section class="dashboard">
      <h2>Tableau de bord d'evaluation</h2>
      <p class="muted">Dev set uniquement : les 4 cas ci-dessous sont les seules donnees
      labelisees de cette session, utilisees pendant tout le developpement -- pas un
      held-out set separe. Voir <code>results/report.md</code> et
      <code>docs/limits.md</code>.</p>
      <ul class="metrics">
        <li>Exactitude decision : <strong>{metrics['decision_accuracy']:.0%}</strong></li>
        <li>Exactitude routage : <strong>{metrics['route_accuracy']:.0%}</strong></li>
        <li>Exactitude risque fraude :
        <strong>{metrics['fraud_confusion_accuracy']:.0%}</strong></li>
        <li>Taux de citation invalide :
        <strong>{metrics['invalid_citation_rate']:.0%}</strong> (doit etre 0%)</li>
        <li>Latence moyenne / dossier : <strong>{metrics['latency_mean_ms']:.2f} ms</strong></li>
      </ul>
      <h3>Matrice de confusion (risque de fraude)</h3>
      {_render_confusion_matrix(metrics['fraud_confusion_matrix'])}
      <h3>Perturbations</h3>
      <table class="perturbations">
        <thead><tr><th>Perturbation</th><th>Decision</th><th>Route</th>
        <th>Etats d'erreur</th><th>Resultat</th></tr></thead>
        <tbody>{perturbation_rows}</tbody>
      </table>
    </section>
    """


_STYLE = """
body { font-family: system-ui, sans-serif; margin: 2rem; color: #1a1a2e;
  background: #f7f7fb; }
h1 { margin-bottom: 0.2rem; }
.subtitle { color: #555; margin-top: 0; }
section { background: #fff; border: 1px solid #ddd; border-radius: 8px;
  padding: 1rem 1.5rem; margin-bottom: 1.5rem; }
.case-card h3 { margin-top: 0; }
.badge { display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px;
  font-size: 0.8rem; font-weight: 600; margin-right: 0.4rem; }
.badge-auto { background: #d4edda; color: #1b5e20; }
.badge-review { background: #fff3cd; color: #7a5c00; }
.badge-fraud { background: #f8d7da; color: #7a1020; }
.badge-error { background: #ffe0b2; color: #8a4b00; }
table { border-collapse: collapse; width: 100%; margin: 0.5rem 0 1rem; }
th, td { border: 1px solid #ddd; padding: 0.3rem 0.6rem; text-align: left;
  font-size: 0.9rem; }
tr.trace-error { background: #fdecea; }
.muted { color: #777; font-size: 0.9rem; }
.letter { white-space: pre-wrap; background: #fafafa; border: 1px dashed #ccc;
  padding: 0.75rem; font-size: 0.85rem; }
td.pass { color: #1b5e20; font-weight: 600; }
td.fail { color: #7a1020; font-weight: 600; }
"""


def _render_page(metrics: dict, outcomes: list[ClaimOutcome]) -> str:
    cards = "".join(_render_case_card(outcome) for outcome in outcomes)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <title>VeriClaim -- portail de revue et tableau de bord</title>
  <style>{_STYLE}</style>
</head>
<body>
  <h1>VeriClaim</h1>
  <p class="subtitle">Portail de revue humaine + tableau de bord d'evaluation (statique,
  genere par <code>make portal</code>, aucun serveur requis).</p>
  {_render_dashboard(metrics)}
  <h2>Dossiers</h2>
  {cards}
</body>
</html>
"""


def main(output_path: Path | None = None) -> Path:
    output_path = output_path or (RESULTS_DIR / "portal.html")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    metrics = _load_metrics()
    outcomes = [run_claim(claim_id) for claim_id in CASE_IDS]

    output_path.write_text(_render_page(metrics, outcomes), encoding="utf-8")
    return output_path


if __name__ == "__main__":
    path = main()
    print(f"wrote {path}")

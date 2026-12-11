from eval.perturb import PERTURBATIONS
from eval.run_eval import main as run_eval_main


def test_perturbations_match_their_own_expected_shape():
    for perturbation in PERTURBATIONS:
        decision = perturbation.run().decision

        assert decision.decision == perturbation.expected_decision, perturbation.name
        assert decision.route == perturbation.expected_route, perturbation.name
        if perturbation.expected_citation:
            assert perturbation.expected_citation in decision.citations, perturbation.name
        if perturbation.expected_error_state:
            assert perturbation.expected_error_state in [
                e.value for e in decision.error_states
            ], perturbation.name


def test_run_eval_writes_metrics_and_report_and_everything_passes(tmp_path):
    metrics_path = tmp_path / "metrics.json"
    report_path = tmp_path / "report.md"

    metrics = run_eval_main(metrics_path=metrics_path, report_path=report_path)

    assert metrics_path.exists()
    assert report_path.exists()

    assert metrics["decision_accuracy"] == 1.0
    assert metrics["route_accuracy"] == 1.0
    assert metrics["fraud_confusion_accuracy"] == 1.0
    assert metrics["invalid_citation_rate"] == 0.0
    assert all(p["passed"] for p in metrics["perturbations"])

    report = report_path.read_text(encoding="utf-8")
    assert "Dev set only" in report
    assert "held-out" in report


def test_run_eval_fraud_confusion_matrix_is_a_perfect_diagonal_on_the_dev_set(tmp_path):
    # Documents today's result as a perfect diagonal (no off-diagonal entries), not just
    # "accuracy == 1.0" -- the matrix is the artifact a juror would actually look at.
    metrics = run_eval_main(
        metrics_path=tmp_path / "metrics.json", report_path=tmp_path / "report.md"
    )
    matrix = metrics["fraud_confusion_matrix"]
    for expected_bucket, predicted_counts in matrix.items():
        for predicted_bucket, count in predicted_counts.items():
            if count:
                assert predicted_bucket == expected_bucket

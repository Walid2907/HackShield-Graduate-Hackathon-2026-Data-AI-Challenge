"""The local API: a claim submitted from the portal is written to the inbox and runs
through the same pipeline; bad requests are refused with a readable French message."""

import base64
import json
import threading
import urllib.error
import urllib.request

import pytest

from vericlaim import api, ingest, orchestrator

SAMPLE = ingest.DATA_ROOT / "sample-claim"


@pytest.fixture
def server(tmp_path, monkeypatch):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    monkeypatch.setattr(ingest, "INBOX_DIR", inbox)
    monkeypatch.setattr(api, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(orchestrator, "RUNS_DIR", tmp_path / "runs")
    httpd = api.make_server(port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield base, inbox
    httpd.shutdown()
    httpd.server_close()


def _call(url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or {})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def _file(name):
    return {"name": name, "contentBase64": base64.b64encode((SAMPLE / name).read_bytes()).decode()}


def _submission(**overrides):
    body = {
        "incidentDate": "2026-11-17",
        "incidentType": "collision",
        "description": "Choc lateral en se garant.",
        "declaredAmountEur": 1850,
        "policyId": "POL-SYN-AUTO-001",
        "attachments": [_file("damage-left-side.svg"), _file("repair-estimate.txt")],
    }
    body.update(overrides)
    return body


def test_health_and_policies(server):
    base, _ = server
    assert _call(f"{base}/api/health")[0] == 200
    status, _, body = _call(f"{base}/api/policies")
    policies = json.loads(body)
    assert status == 200
    assert {p["policyId"] for p in policies} >= {"POL-SYN-AUTO-001", "POL-SYN-AUTO-004"}


def test_lists_the_dev_cases(server):
    base, _ = server
    status, _, body = _call(f"{base}/api/claims")
    assert status == 200
    ids = [c["claimId"] for c in json.loads(body)]
    assert ids[:4] == ["CLM-SYN-001", "CLM-SYN-002", "CLM-SYN-003", "CLM-SYN-004"]


def test_submitted_claim_runs_the_pipeline_and_is_listed(server):
    base, inbox = server
    status, _, body = _call(f"{base}/api/claims", _submission())
    case = json.loads(body)

    assert status == 201
    claim_id = case["claimId"]
    assert claim_id.startswith("CLM-NEW-")
    assert case["decision"] == "covered"
    assert case["route"] == "automatic"
    assert case["eligibleAmountEur"] == 1550
    assert (inbox / claim_id / "claim.json").is_file()
    assert sorted(p.name for p in (inbox / claim_id).iterdir()) == [
        "claim.json",
        "damage-left-side.svg",
        "repair-estimate.txt",
    ]

    assert json.loads(_call(f"{base}/api/claims/{claim_id}")[2])["claimId"] == claim_id
    assert claim_id in [c["claimId"] for c in json.loads(_call(f"{base}/api/claims")[2])]

    image = next(a for a in case["input"]["attachments"] if a["kind"] == "image")
    status, headers, content = _call(f"{base}{image['url']}")
    assert status == 200
    assert headers["Content-Type"] == "image/svg+xml"
    assert "sandbox" in headers["Content-Security-Policy"]
    assert content == (SAMPLE / "damage-left-side.svg").read_bytes()


def test_missing_quote_goes_to_a_human_not_to_fraud(server):
    base, _ = server
    body = _submission(attachments=[_file("damage-front-bumper.svg")])
    case = json.loads(_call(f"{base}/api/claims", body)[2])
    assert case["decision"] == "undetermined"
    assert case["route"] == "human_review"
    assert case["fraudRisk"] == "unknown"


def test_unknown_policy_still_comes_back_as_a_routed_decision(server):
    base, _ = server
    status, _, body = _call(f"{base}/api/claims", _submission(policyId="POL-NOPE"))
    case = json.loads(body)
    assert status == 201
    assert "invalid_input" in case["errorStates"]
    assert case["route"] == "human_review"


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"incidentDate": "17/11/2026"}, "AAAA-MM-JJ"),
        ({"incidentType": "earthquake"}, "Type de sinistre"),
        ({"declaredAmountEur": -5}, "montant"),
        ({"attachments": [{"name": "virus.exe", "contentBase64": "AAAA"}]}, "non accepté"),
        ({"attachments": [{"name": "a.txt", "contentBase64": "%%%"}]}, "illisible"),
    ],
)
def test_bad_requests_are_refused_with_a_readable_message(server, overrides, message):
    base, inbox = server
    status, _, body = _call(f"{base}/api/claims", _submission(**overrides))
    assert status == 400
    assert message.lower() in json.loads(body)["error"].lower()
    assert list(inbox.iterdir()) == []


def test_file_names_cannot_escape_the_claim_folder(server):
    base, inbox = server
    evil = {**_file("repair-estimate.txt"), "name": "../../etc/passwd.txt"}
    case = json.loads(_call(f"{base}/api/claims", _submission(attachments=[evil]))[2])
    folder = inbox / case["claimId"]
    assert sorted(p.name for p in folder.iterdir()) == ["claim.json", "passwd.txt"]


def test_unknown_or_unsafe_ids_are_not_found(server):
    base, _ = server
    assert _call(f"{base}/api/claims/CLM-NOPE")[0] == 404
    assert _call(f"{base}/api/claims/..%2Fsample-claim")[0] == 404
    assert _call(f"{base}/api/claims/CLM-SYN-001/files/claim.json")[0] == 404


def test_cors_only_for_loopback_origins(server):
    base, _ = server
    _, local, _ = _call(f"{base}/api/health", headers={"Origin": "http://localhost:3000"})
    _, remote, _ = _call(f"{base}/api/health", headers={"Origin": "https://evil.example"})
    assert local["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert "Access-Control-Allow-Origin" not in remote


def test_server_binds_to_loopback_only():
    httpd = api.make_server(port=0)
    try:
        assert httpd.server_address[0] == "127.0.0.1"
    finally:
        httpd.server_close()

"""Local HTTP API for the review portal: submit a new claim, read any claim's result.

`make api` -> `python -m vericlaim.api`, listening on 127.0.0.1:8000 only. Standard
library only (http.server), like llm_client.py: nothing to install, nothing leaves the
machine. The API never decides anything itself -- it writes the submitted claim to
data/inbox/<claim_id>/ and runs the exact same `run_claim` graph as `make run`.

Routes (JSON in, JSON out):
  GET  /api/health                         -> {"ok": true}
  GET  /api/policies                       -> the synthetic policies a claim can refer to
  GET  /api/claims                         -> every claim (dev cases + inbox), portal shape
  GET  /api/claims/<id>                    -> one claim
  GET  /api/claims/<id>/files/<name>       -> one of that claim's attachments
  POST /api/claims                         -> submit a new claim, returns its result (201)

The POST body only gets *shape* checks here (types, sizes, file extensions, safe names).
Whether the claim itself makes sense is the pipeline's job, so a bad claim still comes back
as a routed Decision with a visible error state (CLAUDE.md rule 3), not as a 400.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import secrets
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import ingest
from .ingest import (
    _EXTENSION_TO_SOURCE_TYPE,
    CLAIM_ID_PATTERN,
    list_inbox_claim_ids,
    list_synthetic_claim_ids,
)
from .orchestrator import RUNS_DIR, run_claim, write_letter, write_trace
from .presenter import case_view, load_submitted_claim

HOST = "127.0.0.1"
PORT_ENV = "VERICLAIM_API_PORT"
DEFAULT_PORT = 8000

MAX_BODY_BYTES = 20 * 1024 * 1024
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_FILES = 8
MAX_TEXT_CHARS = 2000
INCIDENT_TYPES = {"collision", "mechanical_failure", "theft", "glass"}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
_LOOPBACK_ORIGIN = re.compile(r"^http://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")

# Uploaded files are untrusted: an SVG opened directly must never run script.
_FILE_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"

_CONTENT_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain; charset=utf-8",
    ".pdf": "application/pdf",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
}


class BadRequest(Exception):
    """A request the API refuses before the pipeline sees it. Message is shown to the user."""


def _file_url(claim_id: str, path: Path) -> str:
    return f"/api/claims/{claim_id}/files/{path.name}"


class ClaimService:
    """Runs claims and caches their portal view. Results are deterministic for a given
    claim, so a claim is run once per API process (a new submission gets a new id)."""

    def __init__(self) -> None:
        self._cache: dict[str, dict] = {}
        self._lock = threading.Lock()

    def claim_ids(self) -> list[str]:
        return [*list_synthetic_claim_ids(), *list_inbox_claim_ids()]

    def view(self, claim_id: str) -> dict | None:
        if claim_id not in self.claim_ids():
            return None
        with self._lock:
            if claim_id not in self._cache:
                outcome = run_claim(claim_id)
                self._cache[claim_id] = case_view(
                    outcome, load_submitted_claim(claim_id), _file_url
                )
            return self._cache[claim_id]

    def attachment(self, claim_id: str, name: str) -> Path | None:
        if claim_id not in self.claim_ids():
            return None
        raw = load_submitted_claim(claim_id)
        if raw is None:
            return None
        return next((a.path for a in raw.attachments if a.path.name == name), None)

    def submit(self, payload: dict) -> dict:
        claim, files = _validate_submission(payload)
        claim_id = _new_claim_id()
        folder = ingest.INBOX_DIR / claim_id
        folder.mkdir(parents=True)
        for name, content in files:
            (folder / name).write_bytes(content)
        claim["claim_id"] = claim_id
        claim["attachments"] = [{"path": name} for name, _ in files]
        (folder / "claim.json").write_text(
            json.dumps(claim, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        outcome = run_claim(claim_id)
        write_trace(outcome)
        write_letter(outcome, letters_dir=RUNS_DIR / claim_id)
        view = case_view(outcome, load_submitted_claim(claim_id), _file_url)
        with self._lock:
            self._cache[claim_id] = view
        return view


def _new_claim_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"CLM-NEW-{stamp}-{secrets.token_hex(2).upper()}"


def _text(payload: dict, key: str, label: str, required: bool = True) -> str:
    value = payload.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise BadRequest(f"Le champ « {label} » doit être du texte.")
    value = value.strip()
    if required and not value:
        raise BadRequest(f"Le champ « {label} » est obligatoire.")
    if len(value) > MAX_TEXT_CHARS:
        raise BadRequest(f"Le champ « {label} » dépasse {MAX_TEXT_CHARS} caractères.")
    return value


def _safe_file_name(raw_name: object, taken: set[str]) -> str:
    if not isinstance(raw_name, str) or not raw_name.strip():
        raise BadRequest("Chaque pièce jointe doit avoir un nom de fichier.")
    base = Path(raw_name.replace("\\", "/")).name
    stem, suffix = os.path.splitext(base)
    suffix = suffix.lower()
    if suffix not in _EXTENSION_TO_SOURCE_TYPE:
        allowed = ", ".join(sorted(_EXTENSION_TO_SOURCE_TYPE))
        raise BadRequest(f"Type de fichier non accepté : {base}. Types acceptés : {allowed}.")
    stem = _SAFE_NAME.sub("-", stem).strip(".-") or "piece"
    name = f"{stem[:60]}{suffix}"
    n = 2
    while name in taken:
        name = f"{stem[:56]}-{n}{suffix}"
        n += 1
    taken.add(name)
    return name


def _validate_submission(payload: object) -> tuple[dict, list[tuple[str, bytes]]]:
    if not isinstance(payload, dict):
        raise BadRequest("Le corps de la requête doit être un objet JSON.")

    incident_date = _text(payload, "incidentDate", "date de l'accident")
    if not _DATE.match(incident_date):
        raise BadRequest("La date de l'accident doit être au format AAAA-MM-JJ.")
    incident_type = _text(payload, "incidentType", "type de sinistre")
    if incident_type not in INCIDENT_TYPES:
        raise BadRequest(f"Type de sinistre inconnu : {incident_type}.")
    description = _text(payload, "description", "récit de l'assuré", required=False)
    policy_id = _text(payload, "policyId", "contrat")

    amount = payload.get("declaredAmountEur")
    if amount is not None and (
        isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount < 0
    ):
        raise BadRequest("Le montant demandé doit être un nombre positif.")

    raw_files = payload.get("attachments") or []
    if not isinstance(raw_files, list):
        raise BadRequest("Les pièces jointes doivent être une liste.")
    if len(raw_files) > MAX_FILES:
        raise BadRequest(f"{MAX_FILES} pièces jointes au maximum.")
    files: list[tuple[str, bytes]] = []
    taken: set[str] = {"claim.json"}
    for item in raw_files:
        if not isinstance(item, dict):
            raise BadRequest("Pièce jointe mal formée.")
        name = _safe_file_name(item.get("name"), taken)
        try:
            content = base64.b64decode(item.get("contentBase64") or "", validate=True)
        except (binascii.Error, ValueError) as exc:
            raise BadRequest(f"Contenu illisible pour la pièce {name}.") from exc
        if not content:
            raise BadRequest(f"La pièce {name} est vide.")
        if len(content) > MAX_FILE_BYTES:
            raise BadRequest(f"La pièce {name} dépasse {MAX_FILE_BYTES // (1024 * 1024)} Mo.")
        files.append((name, content))

    claim = {
        "domain": "auto",
        "policy_id": policy_id,
        "incident": {
            "date": incident_date,
            "type": incident_type,
            "description": description,
        },
        "estimated_amount_eur": amount,
        "submitted_via": "portal",
    }
    return claim, files


def _policies() -> list[dict]:
    path = ingest.DATA_ROOT / "synthetic-dataset" / "policies.json"
    return [
        {
            "policyId": p["policy_id"],
            "product": p.get("product"),
            "coverage": p.get("coverage", []),
            "deductibleEur": p.get("deductible_eur", 0),
            "effectiveFrom": p.get("effective_from"),
            "effectiveTo": p.get("effective_to"),
        }
        for p in json.loads(path.read_text(encoding="utf-8"))
    ]


def make_handler(service: ClaimService) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "VeriClaimAPI/1.0"

        def log_message(self, fmt: str, *args) -> None:  # quieter than the default
            print(f"api: {self.command} {self.path} -> {fmt % args}")

        def _cors(self) -> None:
            origin = self.headers.get("Origin", "")
            if _LOOPBACK_ORIGIN.match(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def _json(self, status: int, body: object) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _error(self, status: int, message: str) -> None:
            self._json(status, {"error": message})

        def do_OPTIONS(self) -> None:  # noqa: N802 -- http.server naming
            self.send_response(HTTPStatus.NO_CONTENT)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parts = [unquote(p) for p in urlparse(self.path).path.strip("/").split("/")]
            if parts == ["api", "health"]:
                return self._json(HTTPStatus.OK, {"ok": True})
            if parts == ["api", "policies"]:
                return self._json(HTTPStatus.OK, _policies())
            if parts == ["api", "claims"]:
                views = [service.view(cid) for cid in service.claim_ids()]
                return self._json(HTTPStatus.OK, [v for v in views if v is not None])
            if len(parts) == 3 and parts[:2] == ["api", "claims"]:
                if not CLAIM_ID_PATTERN.match(parts[2]):
                    return self._error(HTTPStatus.NOT_FOUND, "Dossier introuvable.")
                view = service.view(parts[2])
                if view is None:
                    return self._error(HTTPStatus.NOT_FOUND, "Dossier introuvable.")
                return self._json(HTTPStatus.OK, view)
            if len(parts) == 5 and parts[:2] == ["api", "claims"] and parts[3] == "files":
                if not CLAIM_ID_PATTERN.match(parts[2]):
                    return self._error(HTTPStatus.NOT_FOUND, "Pièce introuvable.")
                path = service.attachment(parts[2], parts[4])
                if path is None or not path.is_file():
                    return self._error(HTTPStatus.NOT_FOUND, "Pièce introuvable.")
                return self._file(path)
            return self._error(HTTPStatus.NOT_FOUND, "Adresse inconnue.")

        def _file(self, path: Path) -> None:
            data = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self._cors()
            content_type = _CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Security-Policy", _FILE_CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:  # noqa: N802
            if urlparse(self.path).path.rstrip("/") != "/api/claims":
                return self._error(HTTPStatus.NOT_FOUND, "Adresse inconnue.")
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._error(HTTPStatus.BAD_REQUEST, "Taille de requête invalide.")
            if length <= 0:
                return self._error(HTTPStatus.BAD_REQUEST, "Requête vide.")
            if length > MAX_BODY_BYTES:
                return self._error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Dossier trop volumineux.")
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                view = service.submit(payload)
            except (UnicodeDecodeError, json.JSONDecodeError):
                return self._error(HTTPStatus.BAD_REQUEST, "Requête illisible (JSON attendu).")
            except BadRequest as exc:
                return self._error(HTTPStatus.BAD_REQUEST, str(exc))
            return self._json(HTTPStatus.CREATED, view)

    return Handler


def make_server(
    port: int | None = None, service: ClaimService | None = None
) -> ThreadingHTTPServer:
    port = DEFAULT_PORT if port is None else port
    return ThreadingHTTPServer((HOST, port), make_handler(service or ClaimService()))


def main() -> None:
    port = int(os.environ.get(PORT_ENV, DEFAULT_PORT))
    server = make_server(port)
    print(f"VeriClaim API on http://{HOST}:{server.server_address[1]} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

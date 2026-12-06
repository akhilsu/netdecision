import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .benchmark import read_incidents
from .checkpoint import EvidenceTooLong, load_checkpoint
from .triage import WORKFLOWS, analyze_evidence

HOST = "127.0.0.1"
MAX_EVIDENCE = 1200
MAX_BODY_BYTES = 8192
STATIC_DIR = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/about": ("about.html", "text/html; charset=utf-8"),
    "/about/": ("about.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


class WorkspaceServer(ThreadingHTTPServer):
    def __init__(self, address, agent, workflows):
        super().__init__(address, WorkspaceHandler)
        self.agent = agent
        self.workflows = workflows
        self.inference_lock = Lock()


class WorkspaceHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        # The local server keeps no request or incident history.
        pass

    def respond(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, status, data):
        self.respond(status, "application/json; charset=utf-8", json.dumps(data).encode("utf-8"))

    def authorized(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        origin = self.headers.get("Origin")
        allowed_hosts = (HOST, "localhost") if port == 80 else (f"{HOST}:{port}", f"localhost:{port}")
        if host in allowed_hosts and origin in (None, f"http://{host}"):
            return True
        self.json_response(HTTPStatus.FORBIDDEN, {"error": "Open NetDecision from its local address."})
        return False

    def do_GET(self):
        if not self.authorized():
            return
        if self.path == "/favicon.ico":
            self.respond(HTTPStatus.NO_CONTENT, "image/x-icon", b"")
        elif self.path == "/api/examples":
            self.json_response(HTTPStatus.OK, {
                "samples": {
                    sample["id"]: sample["evidence"] for sample in self.server.workflows["bgp"]["samples"]
                },
                "maxEvidence": MAX_EVIDENCE,
            })
        elif self.path == "/api/workflows":
            self.json_response(HTTPStatus.OK, {
                "workflows": self.server.workflows,
                "maxEvidence": MAX_EVIDENCE,
            })
        elif self.path in ASSETS:
            filename, content_type = ASSETS[self.path]
            self.respond(HTTPStatus.OK, content_type, (STATIC_DIR / filename).read_bytes())
        else:
            self.json_response(HTTPStatus.NOT_FOUND, {"error": "Page not found."})

    def do_POST(self):
        if not self.authorized():
            return
        if self.path != "/api/triage":
            self.json_response(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.json_response(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Send evidence as JSON."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES or "Transfer-Encoding" in self.headers:
                raise ValueError
            self.connection.settimeout(5)
            request = json.loads(self.rfile.read(length))
            evidence = request["evidence"]
            workflow_id = request.get("workflow", "bgp")
        except (ValueError, KeyError, TypeError, TimeoutError):
            self.json_response(HTTPStatus.BAD_REQUEST, {"error": "Send a short JSON evidence snapshot."})
            return
        if not isinstance(workflow_id, str) or workflow_id not in WORKFLOWS:
            self.json_response(HTTPStatus.BAD_REQUEST, {"error": "Choose a supported workflow."})
            return
        if not isinstance(evidence, str) or not 1 <= len(evidence.strip()) <= MAX_EVIDENCE:
            self.json_response(HTTPStatus.BAD_REQUEST, {
                "error": f"Enter between 1 and {MAX_EVIDENCE:,} characters of evidence.",
            })
            return
        try:
            evidence = evidence.strip()
            evidence.encode("utf-8")
        except UnicodeEncodeError:
            self.json_response(HTTPStatus.BAD_REQUEST, {"error": "Enter valid Unicode evidence."})
            return

        self.connection.settimeout(None)
        try:
            with self.server.inference_lock:
                result = analyze_evidence(self.server.agent, evidence, WORKFLOWS[workflow_id])
        except EvidenceTooLong as error:
            self.json_response(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        except (ValueError, RuntimeError):
            self.json_response(HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": "Local analysis failed. Try a shorter snapshot or restart NetDecision.",
            })
            return
        self.json_response(HTTPStatus.OK, result)


def workspace_workflows():
    workflows = {}
    for key, workflow in WORKFLOWS.items():
        evidence = {incident.id: incident.evidence for incident in read_incidents(workflow.fixture_path, workflow)}
        workflows[key] = {
            "name": workflow.name,
            "hint": workflow.hint,
            "placeholder": workflow.placeholder,
            "titles": workflow.titles,
            "samples": [
                {"id": sample_id, "label": label, "evidence": evidence[sample_id]}
                for sample_id, label in workflow.samples.items()
            ],
        }
    return workflows


def serve(port, device):
    if not 1 <= port <= 65535:
        raise ValueError("Choose a port between 1 and 65535.")
    workflows = workspace_workflows()
    print("Loading the local Laya checkpoint…", flush=True)
    agent = load_checkpoint(device)
    with WorkspaceServer((HOST, port), agent, workflows) as server:
        print(f"NetDecision is running at http://{HOST}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

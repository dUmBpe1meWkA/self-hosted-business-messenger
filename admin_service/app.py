from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import os
import sys
from urllib.parse import parse_qs, quote, urlsplit

from admin_service.service_ops import run_mctl


INSTALL_DIR = os.environ.get("INSTALL_DIR", "/opt/company-chat")
ADMIN_PANEL_TOKEN = "ADMIN_PANEL_TOKEN"
ACTIONS = {
    "status": "Status",
    "backup": "Backup",
    "update": "Update",
}


def render_dashboard(token_required: bool, token: str | None = None) -> str:
    token_query = f"?token={quote(token, safe='')}" if token else ""
    warning = "<p><strong>Admin token required</strong></p>" if token_required else ""
    forms = "\n".join(
        (
            f'<form method="post" action="/{action}{token_query}">'
            f'<button type="submit">{label}</button>'
            "</form>"
        )
        for action, label in ACTIONS.items()
    )
    return (
        "<!doctype html>"
        '<html lang="en">'
        "<head>"
        '<meta charset="utf-8">'
        "<title>Admin Service</title>"
        "</head>"
        "<body>"
        "<h1>Admin Service</h1>"
        f"{warning}"
        f"{forms}"
        "</body>"
        "</html>"
    )


class AdminHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path != "/":
            self._write_text(404, "Not Found")
            return

        token = self._query_token(parsed.query)
        body = render_dashboard(token_required=bool(os.environ.get(ADMIN_PANEL_TOKEN)), token=token)
        self._write_html(200, body)

    def do_POST(self) -> None:
        parsed = urlsplit(self.path)
        action = parsed.path.removeprefix("/")
        if action not in ACTIONS:
            self._write_text(404, "Not Found")
            return

        if not self._authorized(parsed.query):
            self._write_text(403, "Forbidden")
            return

        code, output = run_mctl(INSTALL_DIR, action)
        if code == 0:
            self._write_text(200, output)
            return

        print(f"admin action {action!r} failed with exit code {code}", file=sys.stderr)
        if output:
            print(output, end="" if output.endswith("\n") else "\n", file=sys.stderr)
        self._write_text(500, "operation failed; check server logs\n")

    def _authorized(self, query: str) -> bool:
        required_token = os.environ.get(ADMIN_PANEL_TOKEN)
        if not required_token:
            return True
        provided = self._query_token(query)
        return provided is not None and hmac.compare_digest(provided, required_token)

    def _query_token(self, query: str) -> str | None:
        values = parse_qs(query, keep_blank_values=True).get("token")
        if not values:
            return None
        return values[0]

    def _write_html(self, status: int, body: str) -> None:
        self._write(status, body, "text/html; charset=utf-8")

    def _write_text(self, status: int, body: str) -> None:
        self._write(status, body, "text/plain; charset=utf-8")

    def _write(self, status: int, body: str, content_type: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", 8080), AdminHandler)
    server.serve_forever()


if __name__ == "__main__":
    main()

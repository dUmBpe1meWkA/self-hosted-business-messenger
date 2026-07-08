import io
import unittest
from unittest import mock
from urllib.parse import quote

from admin_service import app
from admin_service import service_ops


class AdminServiceDashboardTests(unittest.TestCase):
    def test_dashboard_contains_actions(self):
        html = app.render_dashboard(token_required=False)

        self.assertIn("Status", html)
        self.assertIn("Backup", html)
        self.assertIn("Update", html)

    def test_dashboard_warns_when_token_required(self):
        html = app.render_dashboard(token_required=True)

        self.assertIn("Admin token required", html)

    def test_dashboard_includes_provided_token_in_form_actions(self):
        token = "abc 123/+"
        html = app.render_dashboard(token_required=True, token=token)

        self.assertIn(f"?token={quote(token, safe='')}", html)


class AdminServiceOpsTests(unittest.TestCase):
    def test_run_mctl_invokes_installer_from_project_root_and_captures_output(self):
        completed = mock.Mock(returncode=0, stdout="out\n", stderr="err\n")

        with mock.patch("admin_service.service_ops.subprocess.run", return_value=completed) as run:
            code, output = service_ops.run_mctl("/opt/app", "status")

        self.assertEqual(code, 0)
        self.assertEqual(output, "out\nerr\n")
        run.assert_called_once()
        args, kwargs = run.call_args
        self.assertEqual(args[0][1:], ["installer/mctl.py", "status", "--install-dir", "/opt/app"])
        self.assertEqual(kwargs["cwd"], service_ops.PROJECT_ROOT)
        self.assertTrue(kwargs["text"])


class AdminServiceHandlerTests(unittest.TestCase):
    def make_handler(self, path="/status", method="POST"):
        handler = app.AdminHandler.__new__(app.AdminHandler)
        handler.path = path
        handler.command = method
        handler.request_version = "HTTP/1.1"
        handler.requestline = f"{method} {path} HTTP/1.1"
        handler.headers = {}
        handler.rfile = io.BytesIO()
        handler.wfile = io.BytesIO()
        handler.client_address = ("127.0.0.1", 12345)
        handler.server = mock.Mock()
        return handler

    def response_text(self, handler):
        return handler.wfile.getvalue().decode("utf-8", errors="replace")

    def response_body(self, handler):
        raw = handler.wfile.getvalue()
        return raw.split(b"\r\n\r\n", 1)[1].decode("utf-8", errors="replace")

    def test_get_root_returns_dashboard_html(self):
        handler = self.make_handler("/", method="GET")

        with mock.patch.dict(app.os.environ, {}, clear=True):
            handler.do_GET()

        response = self.response_text(handler)
        self.assertIn("200 OK", response)
        self.assertIn("Content-Type: text/html; charset=utf-8", response)
        self.assertIn("Status", response)
        self.assertIn("Backup", response)
        self.assertIn("Update", response)

    def test_post_without_required_token_returns_403(self):
        handler = self.make_handler("/status")

        with mock.patch.dict(app.os.environ, {"ADMIN_PANEL_TOKEN": "secret"}, clear=False):
            handler.do_POST()

        response = self.response_text(handler)
        self.assertIn("403 Forbidden", response)

    def test_unknown_authorized_post_returns_404(self):
        handler = self.make_handler("/restart?token=secret")

        with mock.patch.dict(app.os.environ, {"ADMIN_PANEL_TOKEN": "secret"}, clear=False):
            handler.do_POST()

        response = self.response_text(handler)
        self.assertIn("404 Not Found", response)

    def test_authorized_status_post_calls_run_mctl(self):
        handler = self.make_handler("/status?token=secret")

        with mock.patch.dict(app.os.environ, {"ADMIN_PANEL_TOKEN": "secret"}, clear=False):
            with mock.patch("admin_service.app.run_mctl", return_value=(0, "ok\n")) as run_mctl:
                handler.do_POST()

        run_mctl.assert_called_once_with(app.INSTALL_DIR, "status")

    def test_authorized_post_returns_plain_text_output_on_success(self):
        handler = self.make_handler("/status?token=secret")

        with mock.patch.dict(app.os.environ, {"ADMIN_PANEL_TOKEN": "secret"}, clear=False):
            with mock.patch("admin_service.app.run_mctl", return_value=(0, "service ok\n")):
                handler.do_POST()

        response = self.response_text(handler)
        self.assertIn("200 OK", response)
        self.assertIn("Content-Type: text/plain; charset=utf-8", response)
        self.assertEqual(self.response_body(handler), "service ok\n")

    def test_authorized_post_returns_500_without_raw_traceback_when_run_mctl_fails(self):
        handler = self.make_handler("/status?token=secret")
        output = 'Traceback (most recent call last):\nValueError: password="secret"\n'

        with mock.patch.dict(app.os.environ, {"ADMIN_PANEL_TOKEN": "secret"}, clear=False):
            with mock.patch("admin_service.app.run_mctl", return_value=(1, output)):
                with mock.patch("admin_service.app.sys.stderr", new=io.StringIO()):
                    handler.do_POST()

        response = self.response_text(handler)
        self.assertIn("500 Internal Server Error", response)
        self.assertEqual(self.response_body(handler), "operation failed; check server logs\n")
        self.assertNotIn("Traceback", self.response_body(handler))
        self.assertNotIn("password", self.response_body(handler))


if __name__ == "__main__":
    unittest.main()

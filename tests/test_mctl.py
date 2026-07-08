import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from installer import mctl


class MctlTests(unittest.TestCase):
    def test_init_creates_install_files_and_runtime_sources(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            install_dir = Path(temp_dir) / "install"

            result = mctl.main(
                [
                    "init",
                    "--domain",
                    "chat.example.com",
                    "--admin-email",
                    "admin@example.com",
                    "--install-dir",
                    str(install_dir),
                ]
            )

            self.assertEqual(result, 0)
            self.assertTrue((install_dir / ".env").exists())
            self.assertTrue((install_dir / "Caddyfile").exists())
            self.assertTrue((install_dir / "instance.json").exists())
            self.assertTrue((install_dir / "docker-compose.yml").exists())
            self.assertTrue((install_dir / "installer" / "mctl.py").exists())

    def test_render_requires_existing_env_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            install_dir = Path(temp_dir) / "install"
            install_dir.mkdir()

            result = mctl.main(["render", "--install-dir", str(install_dir)])

            self.assertEqual(result, 1)

    def test_init_refuses_to_overwrite_existing_env_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            install_dir = Path(temp_dir) / "install"
            install_dir.mkdir()
            env_path = install_dir / ".env"
            env_path.write_text("existing", encoding="utf-8")

            result = mctl.main(
                [
                    "init",
                    "--domain",
                    "chat.example.com",
                    "--admin-email",
                    "admin@example.com",
                    "--install-dir",
                    str(install_dir),
                ]
            )

            self.assertEqual(result, 1)
            self.assertEqual(env_path.stat().st_size, len("existing"))

    def test_port_available_uses_connect_check(self):
        with mock.patch("installer.mctl.socket.socket") as socket_factory:
            socket_factory.return_value.__enter__.return_value.connect_ex.return_value = 0

            available = mctl._port_available(80)

            self.assertFalse(available)
            socket_factory.return_value.__enter__.return_value.bind.assert_not_called()
            socket_factory.return_value.__enter__.return_value.connect_ex.assert_called_once_with(("127.0.0.1", 80))

    def test_runtime_copy_filter_excludes_secret_like_paths(self):
        self.assertIn("config.json", mctl._ignore_runtime_copy("src/.docker", ["config.json"]))
        self.assertIn("hosts.yml", mctl._ignore_runtime_copy("src/.config/gh", ["hosts.yml"]))
        self.assertIn("foo.token", mctl._ignore_runtime_copy("src", ["foo.token"]))
        self.assertIn("id_rsa", mctl._ignore_runtime_copy("src", ["id_rsa"]))
        self.assertIn("__pycache__", mctl._ignore_runtime_copy("src", ["__pycache__"]))

    def test_docker_host_path_converts_windows_paths_for_docker_desktop(self):
        with mock.patch("installer.mctl.os.name", "nt"):
            path = Path("D:/project_m/local-install").resolve()

            converted = mctl.docker_host_path(path)

            self.assertTrue(converted.startswith("/run/desktop/mnt/host/d/"))
            self.assertNotIn(":", converted)

    def test_status_maps_to_compose_ps_and_prints_output(self):
        completed = subprocess.CompletedProcess(args=["docker"], returncode=0, stdout="ok\n", stderr="")
        with mock.patch("installer.mctl.ComposeProject") as compose_project:
            compose_project.return_value.run.return_value = completed

            result = mctl.main(["status", "--install-dir", "/tmp/install"])

            self.assertEqual(result, 0)
            compose_project.return_value.run.assert_called_once_with("ps")

    def test_update_pulls_then_runs_up(self):
        completed = subprocess.CompletedProcess(args=["docker"], returncode=0, stdout="", stderr="")
        with mock.patch("installer.mctl.ComposeProject") as compose_project:
            compose_project.return_value.run.return_value = completed

            result = mctl.main(["update", "--install-dir", "/tmp/install"])

            self.assertEqual(result, 0)
            self.assertEqual(
                compose_project.return_value.run.call_args_list,
                [mock.call("pull"), mock.call("up")],
            )

    def test_update_returns_pull_code_and_skips_up_when_pull_fails(self):
        failed = subprocess.CompletedProcess(args=["docker"], returncode=8, stdout="", stderr="pull failed\n")
        with mock.patch("installer.mctl.ComposeProject") as compose_project:
            compose_project.return_value.run.return_value = failed

            result = mctl.main(["update", "--install-dir", "/tmp/install"])

            self.assertEqual(result, 8)
            compose_project.return_value.run.assert_called_once_with("pull")

    def test_docs_include_restore_and_update_warnings(self):
        backup_restore = Path("docs/backup-restore.md").read_text(encoding="utf-8")
        update = Path("docs/update.md").read_text(encoding="utf-8")

        self.assertIn("Перед restore убедитесь, что выбран правильный backup ID", backup_restore)
        self.assertIn("Restore перезаписывает текущие данные Mattermost", backup_restore)
        self.assertIn("Если update завершился ошибкой, не удаляйте backup", update)
        self.assertIn("восстановитесь из последнего успешного backup", update)


if __name__ == "__main__":
    unittest.main()

import io
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from installer import mctl
from installer.backup_ops import BackupPlan, default_backup_id


class BackupOpsTests(unittest.TestCase):
    def test_backup_id_safe_path(self):
        plan = BackupPlan(Path("/opt/company-chat"), "2026-06-18T120000Z")

        self.assertEqual(plan.backup_dir, Path("/opt/company-chat/backups/2026-06-18T120000Z"))

    def test_unsafe_backup_id_rejected(self):
        with self.assertRaises(ValueError):
            BackupPlan(Path("/opt/company-chat"), "../bad")

    def test_postgres_dump_command_uses_postgres_service_and_pg_dump(self):
        command = BackupPlan(Path("/opt/company-chat"), "2026-06-18T120000Z").postgres_dump_command()

        self.assertIn("postgres", command)
        self.assertIn("sh", command)
        self.assertIn("-c", command)
        self.assertTrue(any("pg_dump" in part for part in command))

    def test_default_backup_id_matches_expected_format(self):
        self.assertRegex(default_backup_id(), re.compile(r"^\d{4}-\d{2}-\d{2}T\d{6}Z$"))

    def test_run_backup_writes_dump_stderr_and_files_archive(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            install_dir = Path(temp_dir)
            plan = BackupPlan(install_dir, "2026-06-18T120000Z")

            def fake_run(command, check, stdout, stderr):
                self.assertFalse(check)
                self.assertEqual(stderr, subprocess.PIPE)
                if "pg_dump" in command[-1]:
                    stdout.write(b"dump")
                    return subprocess.CompletedProcess(command, 0, stderr=b"dump warning\n")
                (plan.backup_dir / "files.tar.gz").write_bytes(b"archive")
                return subprocess.CompletedProcess(command, 0, stderr=b"tar warning\n")

            with mock.patch("installer.backup_ops.subprocess.run", side_effect=fake_run):
                result = plan.run_backup()

            self.assertEqual(result, 0)
            self.assertEqual((plan.backup_dir / "postgres.dump").read_bytes(), b"dump")
            self.assertEqual((plan.backup_dir / "files.tar.gz").read_bytes(), b"archive")
            self.assertEqual(
                (plan.backup_dir / "backup.stderr.log").read_bytes(),
                b"dump warning\ntar warning\n",
            )

    def test_run_backup_stops_when_pg_dump_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan = BackupPlan(Path(temp_dir), "2026-06-18T120000Z")
            completed = subprocess.CompletedProcess(["docker"], 2, stderr=b"pg failed\n")

            with mock.patch("installer.backup_ops.subprocess.run", return_value=completed) as run:
                result = plan.run_backup()

            self.assertEqual(result, 2)
            self.assertEqual(run.call_count, 1)
            self.assertEqual((plan.backup_dir / "backup.stderr.log").read_bytes(), b"pg failed\n")
            self.assertFalse((plan.backup_dir / "files.tar.gz").exists())

    def test_run_backup_rejects_existing_backup_dir_without_running_docker(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan = BackupPlan(Path(temp_dir), "2026-06-18T120000Z")
            plan.backup_dir.mkdir(parents=True)

            with mock.patch("installer.backup_ops.subprocess.run") as run:
                with self.assertRaises(FileExistsError):
                    plan.run_backup()

            run.assert_not_called()

    def test_run_restore_rejects_missing_backup_dir_without_running_docker(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan = BackupPlan(Path(temp_dir), "2026-06-18T120000Z")

            with mock.patch("installer.backup_ops.subprocess.run") as run:
                with self.assertRaises(FileNotFoundError):
                    plan.run_restore()

            run.assert_not_called()

    def test_run_restore_uses_postgres_psql_files_archive_and_final_up(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            install_dir = Path(temp_dir)
            plan = BackupPlan(install_dir, "2026-06-18T120000Z")
            plan.backup_dir.mkdir(parents=True)
            (plan.backup_dir / "postgres.dump").write_bytes(b"sql dump")
            (plan.backup_dir / "files.tar.gz").write_bytes(b"archive")
            commands = []
            inputs = []

            def fake_run(command, check, stdout, stderr, input=None):
                self.assertFalse(check)
                commands.append(command)
                inputs.append(input)
                return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

            with mock.patch("installer.backup_ops.subprocess.run", side_effect=fake_run):
                result = plan.run_restore()

            self.assertEqual(result, 0)
            self.assertEqual(inputs[2], b"sql dump")
            self.assertIsNone(inputs[3])
            self.assertIn(["stop", "mattermost", "caddy", "admin-panel"], [command[-4:] for command in commands])
            self.assertIn(["up", "-d", "postgres"], [command[-3:] for command in commands])
            self.assertTrue(any("psql" in part and "POSTGRES_USER" in part for command in commands for part in command))
            self.assertTrue(any("tar -xzf /backup/files.tar.gz" in part and "/data" in part for command in commands for part in command))
            self.assertEqual(commands[-1][-2:], ["up", "-d"])

    def test_run_restore_returns_failed_step_code_without_final_up(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan = BackupPlan(Path(temp_dir), "2026-06-18T120000Z")
            plan.backup_dir.mkdir(parents=True)
            (plan.backup_dir / "postgres.dump").write_bytes(b"sql dump")
            (plan.backup_dir / "files.tar.gz").write_bytes(b"archive")

            def fake_run(command, check, stdout, stderr, input=None):
                return subprocess.CompletedProcess(command, 7 if command[-1] == "postgres" else 0, stdout=b"", stderr=b"")

            with mock.patch("installer.backup_ops.subprocess.run", side_effect=fake_run) as run:
                result = plan.run_restore()

            self.assertEqual(result, 7)
            self.assertFalse(any(call.args[0][-2:] == ["up", "-d"] for call in run.call_args_list))

    def test_run_restore_writes_postgres_failure_logs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan = BackupPlan(Path(temp_dir), "2026-06-18T120000Z")
            plan.backup_dir.mkdir(parents=True)
            (plan.backup_dir / "postgres.dump").write_bytes(b"sql dump")
            (plan.backup_dir / "files.tar.gz").write_bytes(b"archive")

            def fake_run(command, check, stdout, stderr, input=None):
                if any("psql" in part for part in command):
                    return subprocess.CompletedProcess(command, 6, stdout=b"restore started\n", stderr=b"psql failed\n")
                return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

            with mock.patch("installer.backup_ops.subprocess.run", side_effect=fake_run):
                result = plan.run_restore()

            self.assertEqual(result, 6)
            self.assertEqual((plan.backup_dir / "restore-postgres.stdout.log").read_bytes(), b"restore started\n")
            self.assertEqual((plan.backup_dir / "restore-postgres.stderr.log").read_bytes(), b"psql failed\n")

    def test_run_restore_writes_files_failure_logs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plan = BackupPlan(Path(temp_dir), "2026-06-18T120000Z")
            plan.backup_dir.mkdir(parents=True)
            (plan.backup_dir / "postgres.dump").write_bytes(b"sql dump")
            (plan.backup_dir / "files.tar.gz").write_bytes(b"archive")

            def fake_run(command, check, stdout, stderr, input=None):
                if any("tar -xzf /backup/files.tar.gz" in part for part in command):
                    return subprocess.CompletedProcess(command, 9, stdout=b"", stderr=b"tar failed\n")
                return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

            with mock.patch("installer.backup_ops.subprocess.run", side_effect=fake_run):
                result = plan.run_restore()

            self.assertEqual(result, 9)
            self.assertEqual((plan.backup_dir / "restore-files.stderr.log").read_bytes(), b"tar failed\n")
            self.assertFalse((plan.backup_dir / "restore-stack-up.stderr.log").exists())

    def test_cli_parser_accepts_backup_command(self):
        with mock.patch("installer.mctl.BackupPlan") as backup_plan:
            backup_plan.return_value.backup_dir = Path("/tmp/install/backups/2026-06-18T120000Z")
            backup_plan.return_value.run_backup.return_value = 0

            result = mctl.main(
                [
                    "backup",
                    "--install-dir",
                    "/tmp/install",
                    "--backup-id",
                    "2026-06-18T120000Z",
                ]
            )

            self.assertEqual(result, 0)
            backup_plan.assert_called_once_with(Path("/tmp/install"), "2026-06-18T120000Z")
            backup_plan.return_value.run_backup.assert_called_once_with()

    def test_cli_parser_accepts_restore_command(self):
        with mock.patch("installer.mctl.BackupPlan") as backup_plan:
            backup_plan.return_value.backup_dir = Path("/tmp/install/backups/2026-06-18T120000Z")
            backup_plan.return_value.run_restore.return_value = 0

            result = mctl.main(
                [
                    "restore",
                    "--install-dir",
                    "/tmp/install",
                    "--backup-id",
                    "2026-06-18T120000Z",
                ]
            )

            self.assertEqual(result, 0)
            backup_plan.assert_called_once_with(Path("/tmp/install"), "2026-06-18T120000Z")
            backup_plan.return_value.run_restore.assert_called_once_with()

    def test_cli_restore_missing_backup_returns_nonzero_without_traceback(self):
        with mock.patch("installer.mctl.BackupPlan") as backup_plan:
            backup_plan.return_value.backup_dir = Path("/tmp/install/backups/2026-06-18T120000Z")
            backup_plan.return_value.run_restore.side_effect = FileNotFoundError("missing backup")

            with mock.patch("sys.stderr", new_callable=io.StringIO) as stderr:
                result = mctl.main(
                    [
                        "restore",
                        "--install-dir",
                        "/tmp/install",
                        "--backup-id",
                        "2026-06-18T120000Z",
                    ]
                )

            self.assertNotEqual(result, 0)
            self.assertIn("restore failed", stderr.getvalue())
            self.assertIn("missing backup", stderr.getvalue())
            self.assertNotIn("Traceback", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()

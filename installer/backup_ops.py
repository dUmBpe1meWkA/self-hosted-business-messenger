from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import re
import subprocess

from installer.compose_ops import COMPOSE_PROJECT_NAME


BACKUP_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{6}Z$")


def default_backup_id() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H%M%SZ")


def docker_host_path(path: Path) -> str:
    resolved = path.resolve()
    if resolved.drive:
        drive = resolved.drive.rstrip(":").lower()
        tail = resolved.relative_to(resolved.anchor).as_posix()
        return f"/run/desktop/mnt/host/{drive}/{tail}"
    return resolved.as_posix()


@dataclass(frozen=True)
class BackupPlan:
    install_dir: Path
    backup_id: str

    def __post_init__(self) -> None:
        if not BACKUP_ID_RE.fullmatch(self.backup_id):
            raise ValueError("backup_id must match YYYY-MM-DDTHHMMSSZ")
        object.__setattr__(self, "install_dir", Path(self.install_dir))

    @property
    def backup_dir(self) -> Path:
        return self.install_dir / "backups" / self.backup_id

    def _compose_command(self, *args: str) -> list[str]:
        return [
            "docker",
            "compose",
            "--project-name",
            COMPOSE_PROJECT_NAME,
            "--project-directory",
            self.install_dir.as_posix(),
            "--env-file",
            (self.install_dir / ".env").as_posix(),
            "-f",
            (self.install_dir / "docker-compose.yml").as_posix(),
            *args,
        ]

    def postgres_dump_command(self) -> list[str]:
        return self._compose_command(
            "exec",
            "-T",
            "postgres",
            "sh",
            "-c",
            'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"',
        )

    def mattermost_files_command(self) -> list[str]:
        return [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{COMPOSE_PROJECT_NAME}_mattermost-data:/data:ro",
            "-v",
            f"{docker_host_path(self.backup_dir)}:/backup",
            "alpine:3.20",
            "tar",
            "-czf",
            "/backup/files.tar.gz",
            "-C",
            "/data",
            ".",
        ]

    def stop_application_services_command(self) -> list[str]:
        return self._compose_command("stop", "mattermost", "caddy", "admin-panel")

    def postgres_up_command(self) -> list[str]:
        return self._compose_command("up", "-d", "postgres")

    def postgres_restore_command(self) -> list[str]:
        return self._compose_command(
            "exec",
            "-T",
            "postgres",
            "sh",
            "-c",
            'psql -U "$POSTGRES_USER" "$POSTGRES_DB" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" && psql -U "$POSTGRES_USER" "$POSTGRES_DB"',
        )

    def mattermost_files_restore_command(self) -> list[str]:
        return [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{COMPOSE_PROJECT_NAME}_mattermost-data:/data",
            "-v",
            f"{docker_host_path(self.backup_dir)}:/backup:ro",
            "alpine:3.20",
            "sh",
            "-c",
            "find /data -mindepth 1 -maxdepth 1 -exec rm -rf {} + && tar -xzf /backup/files.tar.gz -C /data",
        ]

    def stack_up_command(self) -> list[str]:
        return self._compose_command("up", "-d")

    def run_backup(self) -> int:
        self.backup_dir.mkdir(parents=True, exist_ok=False)
        dump_path = self.backup_dir / "postgres.dump"
        stderr_path = self.backup_dir / "backup.stderr.log"
        files_path = self.backup_dir / "files.tar.gz"

        with dump_path.open("wb") as dump_file:
            dump_result = subprocess.run(
                self.postgres_dump_command(),
                check=False,
                stdout=dump_file,
                stderr=subprocess.PIPE,
            )
        stderr_path.write_bytes(dump_result.stderr or b"")
        if dump_result.returncode != 0:
            return dump_result.returncode

        files_result = subprocess.run(
            self.mattermost_files_command(),
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if files_result.stderr:
            with stderr_path.open("ab") as stderr_file:
                stderr_file.write(files_result.stderr)
        if not files_path.exists():
            files_path.touch()
        return files_result.returncode

    def _run_restore_step(self, label: str, command: list[str], input_bytes: bytes | None = None) -> int:
        result = subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            input=input_bytes,
        )
        (self.backup_dir / f"restore-{label}.stdout.log").write_bytes(result.stdout or b"")
        (self.backup_dir / f"restore-{label}.stderr.log").write_bytes(result.stderr or b"")
        return result.returncode

    def run_restore(self) -> int:
        if not self.backup_dir.exists():
            raise FileNotFoundError(f"Missing backup directory: {self.backup_dir}")

        dump_path = self.backup_dir / "postgres.dump"
        files_path = self.backup_dir / "files.tar.gz"

        for label, command, input_bytes in (
            ("stop", self.stop_application_services_command(), None),
            ("postgres-up", self.postgres_up_command(), None),
            ("postgres", self.postgres_restore_command(), dump_path.read_bytes()),
            ("files", self.mattermost_files_restore_command(), None),
            ("stack-up", self.stack_up_command(), None),
        ):
            code = self._run_restore_step(label, command, input_bytes)
            if code != 0:
                return code

        return 0

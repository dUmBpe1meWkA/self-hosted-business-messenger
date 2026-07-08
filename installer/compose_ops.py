from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess


COMPOSE_PROJECT_NAME = "company-chat"


@dataclass(frozen=True)
class ComposeProject:
    install_dir: Path

    def command(self, action: str) -> list[str]:
        actions = {
            "up": ["up", "-d"],
            "down": ["down"],
            "ps": ["ps"],
            "pull": ["pull"],
            "restart": ["restart"],
        }
        if action not in actions:
            raise ValueError(f"Unsupported compose action: {action}")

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
            *actions[action],
        ]

    def run(self, action: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            self.command(action),
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

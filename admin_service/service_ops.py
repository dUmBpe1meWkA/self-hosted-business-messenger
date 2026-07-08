from __future__ import annotations

from pathlib import Path
import subprocess


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_mctl(install_dir: str, command: str) -> tuple[int, str]:
    completed = subprocess.run(
        ["python", "installer/mctl.py", command, "--install-dir", install_dir],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode, f"{completed.stdout}{completed.stderr}"

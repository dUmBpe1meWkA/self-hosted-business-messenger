from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import asdict
import fnmatch
from pathlib import Path
import json
import os
import shutil
import socket
import sys

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer.compose_ops import COMPOSE_PROJECT_NAME, ComposeProject
from installer.backup_ops import BackupPlan, default_backup_id
from installer.messenger_config import InstanceConfig, ValidationError
from installer.templates import render_caddyfile, render_env_file


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DIR = PROJECT_ROOT / "runtime"


def write_text_private(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _is_secret_like_path(path: Path) -> bool:
    lower_parts = tuple(part.lower() for part in path.parts)
    lower_name = path.name.lower()
    secret_patterns = (
        ".env",
        ".env.*",
        "*.pem",
        "*.key",
        "*.p12",
        "*.pfx",
        "*.crt",
        "*.cer",
        "secrets.*",
        "secret.*",
        "credentials.*",
        "credential.*",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "*token*",
        "*apikey*",
        "*api_key*",
        "*private_key*",
        "*password*",
        "*passwd*",
        "*credential*",
        "*secret*",
    )
    secret_dirs = {".docker", ".ssh", ".aws", ".azure", ".gnupg", ".kube"}
    secret_names = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "known_hosts", "authorized_keys"}

    if any(part in secret_dirs for part in lower_parts):
        return True
    if ".config" in lower_parts:
        config_index = lower_parts.index(".config")
        if len(lower_parts) > config_index + 1 and lower_parts[config_index + 1] == "gh":
            return True
    if lower_name in secret_names:
        return True
    return any(fnmatch.fnmatch(lower_name, pattern) for pattern in secret_patterns)


def _ignore_runtime_copy(dir_name: str, names: list[str]) -> set[str]:
    ignored = {"__pycache__", ".pytest_cache"}
    return {
        name
        for name in names
        if name in ignored
        or name.endswith(".pyc")
        or _is_secret_like_path(Path(dir_name) / name)
    }


def _copy_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=_ignore_runtime_copy)


def copy_runtime_files(install_dir: Path) -> None:
    shutil.copy2(RUNTIME_DIR / "docker-compose.yml", install_dir / "docker-compose.yml")
    _copy_tree(PROJECT_ROOT / "installer", install_dir / "installer")

    admin_service = PROJECT_ROOT / "admin_service"
    if admin_service.exists():
        _copy_tree(admin_service, install_dir / "admin_service")


def docker_host_path(path: Path) -> str:
    resolved = path.resolve()
    if os.name == "nt":
        drive = resolved.drive.rstrip(":").lower()
        tail = resolved.relative_to(resolved.anchor).as_posix()
        return f"/run/desktop/mnt/host/{drive}/{tail}"
    return resolved.as_posix()


def _write_instance_json(install_dir: Path, config: InstanceConfig) -> None:
    data = asdict(config)
    for key in ("postgres_password", "mattermost_secret", "admin_panel_token"):
        data.pop(key, None)
    (install_dir / "instance.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _load_instance_json(install_dir: Path) -> InstanceConfig:
    instance_path = install_dir / "instance.json"
    if not instance_path.exists():
        raise FileNotFoundError(f"Missing instance metadata: {instance_path}")

    data = json.loads(instance_path.read_text(encoding="utf-8"))
    allowed_keys = {
        "domain",
        "admin_email",
        "postgres_user",
        "postgres_db",
    }
    return InstanceConfig(**{key: data[key] for key in allowed_keys if key in data}).validate()


def cmd_init(args) -> int:
    config = InstanceConfig(domain=args.domain, admin_email=args.admin_email).validate().with_generated_secrets()
    install_dir = Path(args.install_dir).resolve()
    install_dir.mkdir(parents=True, exist_ok=True)
    env_path = install_dir / ".env"
    if env_path.exists():
        print(
            "existing .env found; use render to refresh runtime files or choose a new install dir",
            file=sys.stderr,
        )
        return 1

    env_content = (
        render_env_file(config)
        + f"HOST_INSTALL_DIR={docker_host_path(install_dir)}\n"
        + f"COMPOSE_PROJECT_NAME={COMPOSE_PROJECT_NAME}\n"
    )
    write_text_private(env_path, env_content)
    (install_dir / "Caddyfile").write_text(render_caddyfile(config), encoding="utf-8")
    _write_instance_json(install_dir, config)
    copy_runtime_files(install_dir)

    print(f"Initialized install directory: {install_dir}")
    return 0


def cmd_render(args) -> int:
    install_dir = Path(args.install_dir)
    env_path = install_dir / ".env"
    if not env_path.exists():
        print(f"Missing required environment file: {env_path}", file=sys.stderr)
        return 1

    try:
        config = _load_instance_json(install_dir)
    except (FileNotFoundError, json.JSONDecodeError, TypeError, ValidationError) as exc:
        print(f"Unable to load instance metadata: {exc}", file=sys.stderr)
        return 1

    (install_dir / "Caddyfile").write_text(render_caddyfile(config), encoding="utf-8")
    copy_runtime_files(install_dir)
    print(f"Rendered runtime files in: {install_dir}")
    return 0


def _port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def cmd_preflight(args) -> int:
    errors: list[str] = []
    if shutil.which("docker") is None:
        errors.append("Docker executable not found. Install Docker and ensure 'docker' is on PATH.")

    for port in (80, 443):
        if not _port_available(port):
            errors.append(f"Local port {port} is unavailable. Stop the process using it before starting this stack.")

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print("Preflight checks passed.")
    return 0


def run_compose_action(args, action: str) -> int:
    result = ComposeProject(Path(args.install_dir)).run(action)
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    return result.returncode


def print_completed_process(result) -> None:
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)


def cmd_backup(args) -> int:
    backup_id = args.backup_id or default_backup_id()
    plan = BackupPlan(Path(args.install_dir), backup_id)
    result = plan.run_backup()
    if result != 0:
        print(f"backup failed: see {plan.backup_dir / 'backup.stderr.log'}", file=sys.stderr)
        return result

    print(f"backup created: {plan.backup_dir}")
    return 0


def cmd_restore(args) -> int:
    plan = BackupPlan(Path(args.install_dir), args.backup_id)
    try:
        result = plan.run_restore()
    except FileNotFoundError as exc:
        print(f"restore failed: {exc}", file=sys.stderr)
        return 1
    if result != 0:
        print(f"restore failed: see restore logs in {plan.backup_dir}", file=sys.stderr)
        return result

    print(f"restored backup: {plan.backup_dir}")
    return 0


def cmd_update(args) -> int:
    project = ComposeProject(Path(args.install_dir))
    pull = project.run("pull")
    print_completed_process(pull)
    if pull.returncode != 0:
        return pull.returncode

    up = project.run("up")
    print_completed_process(up)
    return up.returncode


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(prog="mctl")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Initialize an install directory")
    init_parser.add_argument("--domain", required=True)
    init_parser.add_argument("--admin-email", required=True)
    init_parser.add_argument("--install-dir", required=True)
    init_parser.set_defaults(func=cmd_init)

    preflight_parser = subparsers.add_parser("preflight", help="Check local prerequisites")
    preflight_parser.add_argument("--install-dir", required=True)
    preflight_parser.set_defaults(func=cmd_preflight)

    render_parser = subparsers.add_parser("render", help="Refresh rendered runtime files")
    render_parser.add_argument("--install-dir", required=True)
    render_parser.set_defaults(func=cmd_render)

    backup_parser = subparsers.add_parser("backup", help="Create a backup")
    backup_parser.add_argument("--install-dir", required=True)
    backup_parser.add_argument("--backup-id")
    backup_parser.set_defaults(func=cmd_backup)

    restore_parser = subparsers.add_parser("restore", help="Restore a backup")
    restore_parser.add_argument("--install-dir", required=True)
    restore_parser.add_argument("--backup-id", required=True)
    restore_parser.set_defaults(func=cmd_restore)

    update_parser = subparsers.add_parser("update")
    update_parser.add_argument("--install-dir", required=True)
    update_parser.set_defaults(func=cmd_update)

    compose_actions = {
        "up": "up",
        "down": "down",
        "status": "ps",
    }
    for command, action in compose_actions.items():
        action_parser = subparsers.add_parser(command)
        action_parser.add_argument("--install-dir", required=True)
        action_parser.set_defaults(func=lambda args, compose_action=action: run_compose_action(args, compose_action))

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValidationError, ValueError) as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

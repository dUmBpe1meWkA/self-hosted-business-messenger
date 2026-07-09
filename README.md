# Self-Hosted Business Messenger

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Boxed deployment toolkit for a small-company self-hosted messenger based on Mattermost.

The project packages a practical runtime around Mattermost Team Edition: PostgreSQL, Caddy, a small local admin service, generated configuration, and backup/restore helpers.

Portfolio: [lu3x.duckdns.org](https://lu3x.duckdns.org/)

## Features

* Mattermost Team Edition runtime
* PostgreSQL database container
* Caddy reverse proxy with automatic HTTPS
* Python installer CLI for config generation and runtime rendering
* Local admin panel for operational actions
* Backup and restore helpers
* Security notes for Docker socket and admin-panel exposure
* Unit tests for configuration, CLI flow, compose operations, backup logic, and admin service behavior

## Stack

* Python standard library
* Docker and Docker Compose
* Mattermost Team Edition
* PostgreSQL
* Caddy
* unittest

## Repository Structure

```text
admin_service/   Local admin panel served inside the runtime
installer/       mctl CLI, config rendering, compose and backup helpers
runtime/         Docker Compose, Caddy template, and env example
docs/            Install, update, backup, troubleshooting, security, smoke-test notes
tests/           Unit tests
```

## Target Runtime

* Linux VPS or Linux server
* Docker Engine
* Docker Compose plugin
* Domain name pointing to the server
* Open inbound ports `80` and `443`

## Development

Run tests:

```bash
python -m unittest discover -s tests -v
```

Generate local configuration:

```bash
python installer/mctl.py init --domain chat.example.com --admin-email admin@example.com --install-dir ./local-install
```

Render runtime files:

```bash
python installer/mctl.py render --install-dir ./local-install
```

Inspect generated compose config:

```bash
python installer/mctl.py status --install-dir ./local-install
```

## Runtime Configuration

`runtime/env.example` is a non-secret template. A real deployment must generate or provide private values for:

* `POSTGRES_PASSWORD`
* `MATTERMOST_SECRET`
* `ADMIN_PANEL_TOKEN`

Do not commit generated `.env` files, dumps, backups, or local install directories.

## Security Boundary

The admin service mounts `/var/run/docker.sock` so it can operate Docker Compose. That is effectively host-level administrative access. In production, expose the admin panel only to trusted operators through a firewall, VPN, reverse-proxy allowlist, or equivalent network control.

See [docs/security.md](docs/security.md) for details.

## License

MIT. See [LICENSE](LICENSE).

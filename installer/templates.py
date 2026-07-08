from __future__ import annotations

from installer.messenger_config import InstanceConfig


def render_env_file(config: InstanceConfig) -> str:
    config.validate()
    postgres_dsn = (
        f"postgres://{config.postgres_user}:{config.postgres_password}"
        f"@postgres:5432/{config.postgres_db}?sslmode=disable&connect_timeout=10"
    )

    lines = [
        f"DOMAIN={config.domain}",
        f"ADMIN_EMAIL={config.admin_email}",
        f"POSTGRES_USER={config.postgres_user}",
        f"POSTGRES_DB={config.postgres_db}",
        f"POSTGRES_PASSWORD={config.postgres_password}",
        f"MM_SQLSETTINGS_DATASOURCE={postgres_dsn}",
        f"MM_SERVICESETTINGS_SITEURL=https://{config.domain}",
        "MM_FILESETTINGS_DIRECTORY=/mattermost/data",
        "MM_SERVICESETTINGS_ENABLELOCALMODE=true",
        f"MATTERMOST_SECRET={config.mattermost_secret}",
        f"ADMIN_PANEL_TOKEN={config.admin_panel_token}",
    ]
    return "\n".join(lines) + "\n"


def render_caddyfile(config: InstanceConfig) -> str:
    config.validate()
    return (
        f"{config.domain} {{\n"
        "    reverse_proxy mattermost:8065\n"
        "}\n\n"
        f"admin.{config.domain} {{\n"
        "    reverse_proxy admin-panel:8080\n"
        "}\n"
    )

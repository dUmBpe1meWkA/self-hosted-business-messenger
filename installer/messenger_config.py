from __future__ import annotations

from dataclasses import dataclass, replace
import re
import secrets


class ValidationError(ValueError):
    """Raised when instance configuration is invalid."""


_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$"
)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def generate_secret() -> str:
    return secrets.token_urlsafe(48)


@dataclass(frozen=True)
class InstanceConfig:
    domain: str = "chat.example.com"
    admin_email: str = "admin@example.com"
    postgres_user: str = "mmuser"
    postgres_db: str = "mattermost"
    postgres_password: str = ""
    mattermost_secret: str = ""
    admin_panel_token: str = ""

    def validate(self) -> "InstanceConfig":
        if not _DOMAIN_RE.fullmatch(self.domain):
            raise ValidationError(f"Invalid domain: {self.domain}")
        if not _EMAIL_RE.fullmatch(self.admin_email):
            raise ValidationError(f"Invalid admin email: {self.admin_email}")
        return self

    def with_generated_secrets(self) -> "InstanceConfig":
        return replace(
            self,
            postgres_password=self.postgres_password or generate_secret(),
            mattermost_secret=self.mattermost_secret or generate_secret(),
            admin_panel_token=self.admin_panel_token or generate_secret(),
        )

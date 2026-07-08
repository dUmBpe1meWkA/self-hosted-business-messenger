import unittest

from installer.messenger_config import InstanceConfig, ValidationError, generate_secret
from installer.templates import render_env_file, render_caddyfile


class ConfigTests(unittest.TestCase):
    def test_valid_config_accepts_domain_and_email(self):
        config = InstanceConfig(domain="chat.example.com", admin_email="admin@example.com")
        validated = config.validate()
        self.assertIs(validated, config)
        self.assertEqual(config.domain, "chat.example.com")
        self.assertEqual(config.admin_email, "admin@example.com")

    def test_invalid_domain_is_rejected(self):
        with self.assertRaises(ValidationError):
            InstanceConfig(domain="http://bad.example.com", admin_email="admin@example.com").validate()

    def test_domain_label_starting_with_hyphen_is_rejected(self):
        with self.assertRaises(ValidationError):
            InstanceConfig(domain="chat.-example.com", admin_email="admin@example.com").validate()

    def test_domain_label_ending_with_hyphen_is_rejected(self):
        with self.assertRaises(ValidationError):
            InstanceConfig(domain="chat-.example.com", admin_email="admin@example.com").validate()

    def test_invalid_email_is_rejected(self):
        with self.assertRaises(ValidationError):
            InstanceConfig(domain="chat.example.com", admin_email="not-an-email").validate()

    def test_generated_secret_is_long(self):
        secret = generate_secret()
        self.assertGreaterEqual(len(secret), 48)

    def test_env_file_contains_expected_values(self):
        config = InstanceConfig(
            domain="chat.example.com",
            admin_email="admin@example.com",
            postgres_password="pg-secret",
            mattermost_secret="mm-secret",
            admin_panel_token="panel-secret",
        )
        rendered = render_env_file(config)
        self.assertIn("DOMAIN=chat.example.com", rendered)
        self.assertIn("ADMIN_EMAIL=admin@example.com", rendered)
        self.assertIn("POSTGRES_USER=mmuser", rendered)
        self.assertIn("POSTGRES_DB=mattermost", rendered)
        self.assertIn("POSTGRES_PASSWORD=pg-secret", rendered)
        self.assertIn(
            "MM_SQLSETTINGS_DATASOURCE=postgres://mmuser:pg-secret"
            "@postgres:5432/mattermost?sslmode=disable&connect_timeout=10",
            rendered,
        )
        self.assertIn("MM_SERVICESETTINGS_SITEURL=https://chat.example.com", rendered)
        self.assertIn("MM_FILESETTINGS_DIRECTORY=/mattermost/data", rendered)
        self.assertIn("MM_SERVICESETTINGS_ENABLELOCALMODE=true", rendered)
        self.assertIn("MATTERMOST_SECRET=mm-secret", rendered)
        self.assertIn("ADMIN_PANEL_TOKEN=panel-secret", rendered)

    def test_caddyfile_routes_domain_to_mattermost(self):
        config = InstanceConfig(domain="chat.example.com", admin_email="admin@example.com")
        rendered = render_caddyfile(config)
        self.assertIn("chat.example.com", rendered)
        self.assertIn("reverse_proxy mattermost:8065", rendered)
        self.assertIn("admin.chat.example.com", rendered)
        self.assertIn("reverse_proxy admin-panel:8080", rendered)

    def test_with_generated_secrets_fills_empty_secret_values(self):
        config = InstanceConfig(domain="chat.example.com", admin_email="admin@example.com")
        generated = config.with_generated_secrets()
        self.assertNotEqual(generated.postgres_password, "")
        self.assertNotEqual(generated.mattermost_secret, "")
        self.assertNotEqual(generated.admin_panel_token, "")

        existing = InstanceConfig(
            domain="chat.example.com",
            admin_email="admin@example.com",
            postgres_password="existing-postgres",
            mattermost_secret="existing-mattermost",
            admin_panel_token="existing-admin",
        )
        preserved = existing.with_generated_secrets()
        self.assertEqual(preserved.postgres_password, "existing-postgres")
        self.assertEqual(preserved.mattermost_secret, "existing-mattermost")
        self.assertEqual(preserved.admin_panel_token, "existing-admin")


if __name__ == "__main__":
    unittest.main()

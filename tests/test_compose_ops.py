import pathlib
import unittest

from installer.compose_ops import ComposeProject


class ComposeProjectTests(unittest.TestCase):
    def test_base_command_uses_install_dir(self):
        project = ComposeProject(pathlib.Path("/opt/company-chat"))
        self.assertEqual(
            project.command("ps"),
            [
                "docker",
                "compose",
                "--project-name",
                "company-chat",
                "--project-directory",
                "/opt/company-chat",
                "--env-file",
                "/opt/company-chat/.env",
                "-f",
                "/opt/company-chat/docker-compose.yml",
                "ps",
            ],
        )

    def test_up_command_detaches(self):
        project = ComposeProject(pathlib.Path("/opt/company-chat"))
        self.assertEqual(project.command("up"), [
            "docker",
            "compose",
            "--project-name",
            "company-chat",
            "--project-directory",
            "/opt/company-chat",
            "--env-file",
            "/opt/company-chat/.env",
            "-f",
            "/opt/company-chat/docker-compose.yml",
            "up",
            "-d",
        ])

    def test_pull_command_is_supported(self):
        project = ComposeProject(pathlib.Path("/opt/company-chat"))
        self.assertIn("pull", project.command("pull"))


if __name__ == "__main__":
    unittest.main()

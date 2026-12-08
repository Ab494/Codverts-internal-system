import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock

import install_connector as installer


class InstallerTests(unittest.TestCase):

    def test_standard_django_supported(self):
        environment = {
            "python": [3, 13, 16],
            "django": [6, 1, 1, "final", 0],
        }

        self.assertEqual(
            installer.select_variant(environment),
            "standard",
        )

    def test_legacy_requires_explicit_approval(self):
        environment = {
            "python": [3, 10, 12],
            "django": [4, 1, 5, "final", 0],
        }

        with self.assertRaises(installer.InstallerError):
            installer.select_variant(environment)

        self.assertEqual(
            installer.select_variant(environment, allow_legacy=True),
            "legacy.django415",
        )

    def test_unsupported_django_rejected(self):
        environment = {
            "python": [3, 10, 12],
            "django": [4, 2, 0, "final", 0],
        }

        with self.assertRaises(installer.InstallerError):
            installer.select_variant(environment)

    def test_unsupported_python_rejected(self):
        environment = {
            "python": [3, 9, 0],
            "django": [5, 2, 0, "final", 0],
        }

        with self.assertRaises(installer.InstallerError):
            installer.select_variant(environment)

    def test_system_python_rejected(self):
        result = Mock(
            stdout='{"prefix":"/usr","base_prefix":"/usr"}'
        )

        with patch.object(
            installer.subprocess, "run", return_value=result
        ):
            with self.assertRaises(installer.InstallerError):
                installer.require_virtual_environment(
                    Path("/usr/bin/python3")
                )

    def test_virtual_environment_isolation(self):
        import json

        with TemporaryDirectory() as directory:
            config = Path(directory) / "pyvenv.cfg"

            result = Mock(stdout=json.dumps({
                "prefix": directory,
                "base_prefix": "/usr",
            }))

            with patch.object(
                installer.subprocess, "run", return_value=result
            ):
                config.write_text(
                    "include-system-site-packages = true\n"
                )

                with self.assertRaises(installer.InstallerError):
                    installer.require_virtual_environment(
                        Path(directory) / "bin/python"
                    )

                config.write_text(
                    "include-system-site-packages = false\n"
                )

                installer.require_virtual_environment(
                    Path(directory) / "bin/python"
                )

    def test_pip_configuration_isolation(self):
        with patch.dict(os.environ, {
            "PIP_TARGET": "/unsafe",
            "PIP_PREFIX": "/unsafe",
            "PYTHONPATH": "/unsafe",
        }):
            with patch.object(
                installer.subprocess, "run"
            ) as run:
                installer.run_pip(
                    Path("/venv/bin/python"), ["check"]
                )

                environment = run.call_args.kwargs["env"]
                command = run.call_args.args[0]

                self.assertNotIn("PIP_TARGET", environment)
                self.assertNotIn("PIP_PREFIX", environment)
                self.assertNotIn("PYTHONPATH", environment)

                self.assertEqual(
                    environment["PIP_CONFIG_FILE"],
                    os.devnull,
                )

                self.assertIn("--require-virtualenv", command)

    def test_existing_connector_cannot_be_replaced(self):
        with (
            patch.object(
                installer, "require_virtual_environment"
            ),
            patch.object(
                installer,
                "installed_connector_version",
                return_value="0.1.4",
            ),
            patch.object(installer, "run_pip") as pip,
        ):
            with self.assertRaises(installer.InstallerError):
                installer.install_wheel(
                    Path("/venv/bin/python"),
                    Path("connector.whl"),
                    "standard",
                    "a" * 64,
                    {},
                )

            pip.assert_not_called()

    def test_invalid_checksum_rejected(self):
        with self.assertRaises(installer.InstallerError):
            installer.verify_wheel(
                Path("connector.whl"),
                "standard",
                "invalid-checksum",
            )

    def test_wheel_selection(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)

            standard = root / (
                "codverts_django_connector-0.1.4-py3-none-any.whl"
            )
            legacy = root / (
                "codverts_django_connector-0.1.4"
                "+legacy.django415-py3-none-any.whl"
            )

            standard.touch()
            legacy.touch()

            self.assertEqual(
                installer.select_wheel(root, "standard"),
                standard.resolve(),
            )

            self.assertEqual(
                installer.select_wheel(root, "legacy.django415"),
                legacy.resolve(),
            )

    def test_existing_credentials_preserved(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manage = root / "manage.py"
            manage.touch()

            credentials = root / "connector.json"
            credentials.write_text("existing configuration")
            credentials.chmod(0o600)

            with patch.object(installer.subprocess, "run") as run:
                with self.assertRaises(installer.InstallerError):
                    installer.prepare_credentials(
                        Path("/venv/bin/python"),
                        manage,
                        42,
                        credentials,
                    )

                run.assert_not_called()

            self.assertEqual(
                credentials.read_text(),
                "existing configuration",
            )

    def test_registration_rejects_http(self):
        with TemporaryDirectory() as directory:
            manage = Path(directory) / "manage.py"
            manage.touch()

            with (
                patch.object(
                    installer,
                    "installed_connector_version",
                    return_value="0.1.4",
                ),
                patch.object(installer.subprocess, "run") as run,
            ):
                with self.assertRaises(installer.InstallerError):
                    installer.register_application(
                        Path("/venv/bin/python"),
                        manage,
                        42,
                        "http://ops.example.test",
                    )

                run.assert_not_called()

    def test_registration_command_isolated(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manage = root / "manage.py"
            manage.touch()

            token = root / "token.txt"
            token.write_text("dummy-token")
            token.chmod(0o600)

            with (
                patch.object(
                    installer,
                    "installed_connector_version",
                    return_value="0.1.4",
                ),
                patch.object(installer.subprocess, "run") as run,
            ):
                installer.register_application(
                    Path("/venv/bin/python"),
                    manage,
                    42,
                    "https://ops.example.test",
                    token_file=token,
                )

                command = run.call_args.args[0]

                self.assertIn("-E", command)
                self.assertIn("-s", command)
                self.assertIn("--shared-admin", command)
                self.assertIn("--token-file", command)
                self.assertNotIn("dummy-token", command)

                run.assert_called_once()

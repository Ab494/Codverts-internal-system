import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings


class RegistrationCommandTests(SimpleTestCase):
    def test_private_preparation_preserves_existing_files(self):
        stdout = StringIO()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "connector.json"
            call_command("register_codverts_connector", 42, prepare=path, enable_password_changes=True, stdout=stdout)
            config = json.loads(path.read_text())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertTrue(config["installation_id"].startswith("ops-42-"))
            self.assertNotEqual(config["keys"]["discovery"], config["reset_keys"]["reset"])
            self.assertNotIn(config["keys"]["discovery"], stdout.getvalue())
            with self.assertRaises(CommandError):
                call_command("register_codverts_connector", 42, prepare=path)
            self.assertEqual(json.loads(path.read_text()), config)

    @override_settings(CODVERTS_CONNECTOR={"installation_id": "demo", "keys": {"read": "ad" * 32}})
    def test_registration_posts_once_over_https_and_does_not_follow_redirects(self):
        token = "cops_install_" + ("A" * 43)
        client = Mock()
        stdout = StringIO()
        client.getresponse.return_value.status = 201
        client.getresponse.return_value.read.return_value = (
            b'{"verified_accounts":1,"shared_admin_found":true,"reset_verified":false}'
        )
        with (
            patch("codverts_connector.management.commands.register_codverts_connector.call_command"),
            patch("codverts_connector.management.commands.register_codverts_connector.sys.stdin.isatty", return_value=True),
            patch("codverts_connector.management.commands.register_codverts_connector.getpass", return_value=token),
            patch("codverts_connector.management.commands.register_codverts_connector.http.client.HTTPSConnection", return_value=client) as https,
        ):
            call_command("register_codverts_connector", 42, ops_origin="https://ops.example.test/", stdout=stdout)
            args = client.request.call_args.args
            self.assertEqual(args[:2], ("POST", "/api/v1/account-management/42/register-connector/"))
            self.assertEqual(json.loads(args[2])["token"], token)
            self.assertEqual(https.call_args.args, ("ops.example.test", 443))
            self.assertTrue(https.call_args.kwargs["context"].check_hostname)
            client.getresponse.return_value.status = 302
            with self.assertRaises(CommandError):
                call_command("register_codverts_connector", 42, ops_origin="https://ops.example.test/")
            with self.assertRaises(CommandError):
                call_command("register_codverts_connector", 42, ops_origin="http://ops.example.test/")
            self.assertEqual(client.request.call_count, 2)
        self.assertIn("Shared administrator found.", stdout.getvalue())
        self.assertNotIn(token, stdout.getvalue())

    @override_settings(CODVERTS_CONNECTOR={
        "installation_id": "demo",
        "keys": {"read": "ad" * 32},
    })
    def test_failed_preflight_blocks_registration(self):
        command = (
            "codverts_connector.management.commands."
            "register_codverts_connector"
        )

        with (
            patch(
                f"{command}.call_command",
                side_effect=CommandError("Preflight failed"),
            ) as preflight,
            patch(f"{command}.getpass") as prompt,
            patch(f"{command}.http.client.HTTPSConnection") as https,
        ):
            with self.assertRaises(CommandError):
                call_command(
                    "register_codverts_connector",
                    42,
                    ops_origin="https://ops.example.test/",
                    shared_admin=True,
                    stdout=StringIO(),
                )

            preflight.assert_called_once()
            self.assertTrue(preflight.call_args.kwargs["shared_admin"])
            prompt.assert_not_called()
            https.assert_not_called()


    @override_settings(CODVERTS_CONNECTOR={
        "installation_id": "demo",
        "keys": {"read": "ad" * 32},
    })
    def test_registration_forwards_legacy_approval(self):
        command = (
            "codverts_connector.management.commands."
            "register_codverts_connector"
        )

        for allowed in (False, True):
            with self.subTest(allow_legacy=allowed):
                with (
                    patch(
                        f"{command}.call_command",
                        side_effect=CommandError("Preflight stopped"),
                    ) as preflight,
                    patch(f"{command}.getpass") as prompt,
                    patch(f"{command}.http.client.HTTPSConnection") as https,
                ):
                    with self.assertRaises(CommandError):
                        call_command(
                            "register_codverts_connector",
                            42,
                            ops_origin="https://ops.example.test/",
                            allow_legacy=allowed,
                            stdout=StringIO(),
                        )

                    preflight.assert_called_once()
                    self.assertEqual(
                        preflight.call_args.kwargs["allow_legacy"],
                        allowed,
                    )
                    prompt.assert_not_called()
                    https.assert_not_called()

import http.client
import json
import os
import re
import secrets
import ssl
import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.views.decorators.debug import sensitive_variables

MAX_RESPONSE = 8192


class Command(BaseCommand):
    help = "Provision private connector credentials, or register an installed connector with Codverts Ops."

    def add_arguments(self, parser):
        parser.add_argument("deployment", type=int)
        parser.add_argument("--prepare", type=Path, help="Create private connector settings at this new path.")
        parser.add_argument("--ops-origin", help="Trusted HTTPS origin for the Codverts Ops instance.")
        parser.add_argument("--mount", default="/connect", help="Mounted connector path.")
        parser.add_argument("--shared-admin", action="store_true",
                            help="Require shared administrator verification.")
        parser.add_argument(
            "--allow-legacy",
            action="store_true",
            help="Permit an explicitly approved Django 4.1.5 legacy installation.",
        )
        parser.add_argument("--token-file", type=Path, help="Read the installer token from a private file.")
        parser.add_argument("--enable-password-changes", action="store_true", help="Provision separate reset credentials.")

    @sensitive_variables()
    def handle(self, *args, **options):
        deployment = options["deployment"]
        if not 1 <= deployment <= 2**63 - 1:
            raise CommandError("Enter a valid deployment ID.")
        if options["prepare"]:
            if options["ops_origin"] or options["token_file"]:
                raise CommandError("Prepare the connector first, then register it after deployment.")
            self.prepare(options["prepare"], deployment, options["enable_password_changes"])
            return
        if options["enable_password_changes"] or not options["ops_origin"]:
            raise CommandError("Provide the trusted Ops HTTPS origin. Configure reset access during preparation.")
        if not re.fullmatch(r"(?:/[A-Za-z0-9_-]+)+", options["mount"]) or len(options["mount"]) > 120:
            raise CommandError("Enter a valid connector path.")
        config = getattr(settings, "CODVERTS_CONNECTOR", {})
        try:
            (key_id, discovery), = config["keys"].items()
            payload = {
                "installation": config["installation_id"], "mount": options["mount"],
                "key_id": key_id, "secret": discovery,
            }
            if config.get("enable_direct_password_reset") is True:
                (reset_key_id, reset), = config["reset_keys"].items()
                payload.update(reset_key_id=reset_key_id, reset_secret=reset)
        except (ValueError, TypeError, AttributeError, KeyError):
            raise CommandError("Install the connector with one discovery key and, if enabled, one separate reset key.") from None
        call_command(
            "check_codverts_connector",
            mount=options["mount"],
            shared_admin=options["shared_admin"],
            allow_legacy=options["allow_legacy"],
            stdout=self.stdout,
            stderr=self.stderr,
        )

        path = options["token_file"]
        if path:
            try:
                if path.stat().st_mode & 0o077:
                    raise CommandError("The installer token file must be private, for example mode 0600.")
                payload["token"] = path.read_text(encoding="utf-8").strip()
            except OSError:
                raise CommandError("Could not read the installer token file.") from None
        else:
            if not sys.stdin.isatty():
                raise CommandError("Use an interactive terminal or provide a private --token-file.")
            payload["token"] = getpass("Codverts Ops installer token: ").strip()
        if not re.fullmatch(r"cops_install_[A-Za-z0-9_-]{43}", payload["token"]):
            raise CommandError("Enter a valid Codverts Ops installer token.")
        result = self.register(options["ops_origin"], deployment, payload)
        shared = "Shared administrator found." if result["shared_admin_found"] else "Shared administrator not found."
        reset = "Password reset access verified." if result["reset_verified"] else "Account discovery only."
        self.stdout.write(f"Connected to Codverts Ops. {result['verified_accounts']} accounts verified. {shared} {reset}")

    @sensitive_variables()
    def prepare(self, path, deployment, reset):
        config = {"installation_id": f"ops-{deployment}-{secrets.token_hex(8)}", "keys": {"discovery": secrets.token_hex(32)}}
        if reset:
            config.update(reset_keys={"reset": secrets.token_hex(32)}, enable_direct_password_reset=True)
        try:
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as output:
                    json.dump(config, output)
            except BaseException:
                path.unlink()
                raise
        except OSError:
            raise CommandError("Could not create the private connector settings. Existing files are preserved.") from None
        self.stdout.write(f"Private connector settings created at {path}.")

    @sensitive_variables()
    def register(self, origin, deployment, payload):
        try:
            parsed = urlsplit(origin)
            if (
                parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            ):
                raise ValueError
            port = parsed.port or 443
        except ValueError:
            raise CommandError("Use the trusted Ops HTTPS origin without a path or credentials.") from None
        route = f"/api/v1/account-management/{deployment}/register-connector/"
        connection = http.client.HTTPSConnection(parsed.hostname, port, timeout=60, context=ssl.create_default_context())
        try:
            connection.request("POST", route, json.dumps(payload), {"Content-Type": "application/json", "Accept": "application/json"})
            response = connection.getresponse()
            body = response.read(MAX_RESPONSE + 1)
            if len(body) > MAX_RESPONSE:
                raise ValueError
            result = json.loads(body)
            if response.status != 201 or not isinstance(result, dict):
                raise CommandError(
                    f"Ops registration failed (HTTP {response.status}). Check the deployment, token, and connector health."
                )
            if (
                type(result.get("verified_accounts")) is not int or result["verified_accounts"] < 0
                or type(result.get("shared_admin_found")) is not bool or type(result.get("reset_verified")) is not bool
            ):
                raise ValueError
        except (OSError, http.client.HTTPException, ValueError):
            raise CommandError("Could not verify the Ops registration response over HTTPS. Check the connection in Ops before retrying.") from None
        finally:
            connection.close()
        return result

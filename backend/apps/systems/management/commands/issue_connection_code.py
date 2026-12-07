import json
import os
import secrets
import sys
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.views.decorators.debug import sensitive_variables

from ...account_connection_codes import issue_connection_code
from ...account_discovery import DiscoveryError
from ...models import Deployment


class Command(BaseCommand):
    help = "Issue a 15-minute enrollment code for a deployment from a trusted release terminal."

    def add_arguments(self, parser):
        parser.add_argument("deployment", type=int)
        parser.add_argument("--provision-config", type=Path, help="Create private Django connector settings at this path.")
        parser.add_argument("--enable-password-changes", action="store_true", help="Provision a separate reset key.")

    @sensitive_variables()
    def handle(self, *args, **options):
        path = options["provision_config"]
        reset = options["enable_password_changes"]
        try:
            if path:
                installation = f"ops-{options['deployment']}-{secrets.token_hex(8)}"
                config = {"installation_id": installation, "keys": {"discovery": secrets.token_hex(32)}}
                if reset:
                    config.update(reset_keys={"reset": secrets.token_hex(32)}, enable_direct_password_reset=True)
                handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    with os.fdopen(handle, "w") as output:
                        json.dump(config, output)
                    code, _ = issue_connection_code(options["deployment"], self.credentials(config))
                except BaseException:
                    path.unlink()
                    raise
            else:
                if reset:
                    raise CommandError("Use --enable-password-changes only with --provision-config.")
                code, _ = issue_connection_code(options["deployment"], self.credentials(json.load(sys.stdin)))
        except (DiscoveryError, Deployment.DoesNotExist, OSError, ValueError, TypeError, AttributeError, KeyError):
            raise CommandError("Could not issue a code. Check the active deployment and connector configuration.") from None
        self.stdout.write(code)

    @sensitive_variables()
    def credentials(self, config):
        (key_id, secret), = config["keys"].items()
        reset_keys = config.get("reset_keys", {})
        if config.get("enable_direct_password_reset") is True:
            (reset_key_id, reset_secret), = reset_keys.items()
        else:
            reset_key_id = reset_secret = None
        return {
            "installation": config.get("installation_id"),
            "mount": config.get("mount", "/connect"),
            "key_id": key_id,
            "secret": secret,
            "reset_key_id": reset_key_id,
            "reset_secret": reset_secret,
        }

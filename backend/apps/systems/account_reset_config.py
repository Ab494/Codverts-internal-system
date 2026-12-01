import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from django.views.decorators.debug import sensitive_variables

from .account_discovery import IDENTIFIER, MOUNT, DiscoveryError, parse_origin
from .account_reset_queue import StagingResetScope


@dataclass(frozen=True)
class ResetDeployment:
    scope: StagingResetScope
    key_id: str
    mount: str
    secret: str = field(repr=False)


@dataclass(frozen=True)
class ResetDeploymentConfig:
    scope: StagingResetScope
    key_id: str
    mount: str
    secret_env: str
    discovery_key_id: str | None
    discovery_secret_env: str | None


@sensitive_variables()
def load_reset_deployment_config():
    """Read deployment metadata without loading credentials."""
    filename = os.environ.get("CODVERTS_RESET_DEPLOYMENTS_FILE")
    if filename is None:
        return None
    try:
        entries = json.loads(Path(filename).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise DiscoveryError("The reset deployments file could not be read as JSON.") from None
    if not isinstance(entries, list):
        raise DiscoveryError("The reset deployments file must contain a list.")

    targets = {}
    endpoints = set()
    installations = set()
    secret_refs = set()
    required = {"deployment_id", "origin", "installation_id", "mount", "key_id", "secret_env"}
    discovery_fields = {"discovery_key_id", "discovery_secret_env"}
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) not in (required, required | discovery_fields):
            raise DiscoveryError("A reset deployment entry has invalid fields.")
        deployment_id = entry["deployment_id"]
        origin, installation, mount, key_id, secret_env = (
            entry["origin"], entry["installation_id"], entry["mount"], entry["key_id"], entry["secret_env"],
        )
        if (
            type(deployment_id) is not int or not 1 <= deployment_id <= 2**63 - 1
            or not all(isinstance(value, str) for value in (origin, installation, mount, key_id, secret_env))
            or not IDENTIFIER.fullmatch(installation) or not IDENTIFIER.fullmatch(key_id) or not MOUNT.fullmatch(mount)
            or not re.fullmatch(r"CODVERTS_RESET_SECRET_[A-Z0-9_]+", secret_env)
        ):
            raise DiscoveryError("A reset deployment entry has invalid settings.")
        host = parse_origin(origin)
        if urlsplit(origin).path not in ("", "/"):
            raise DiscoveryError("A reset deployment origin must point to the site root.")
        discovery_key_id = entry.get("discovery_key_id")
        discovery_secret_env = entry.get("discovery_secret_env")
        references = {secret_env}
        if discovery_fields <= entry.keys():
            if (
                not isinstance(discovery_key_id, str) or not IDENTIFIER.fullmatch(discovery_key_id)
                or discovery_key_id == key_id or not isinstance(discovery_secret_env, str)
                or not re.fullmatch(r"CODVERTS_DISCOVERY_SECRET_[A-Z0-9_]+", discovery_secret_env)
            ):
                raise DiscoveryError("A reset deployment entry has invalid discovery settings.")
            references.add(discovery_secret_env)
        endpoint = (host, mount)
        if deployment_id in targets or endpoint in endpoints or installation in installations or secret_refs & references:
            raise DiscoveryError("Reset deployments must use distinct IDs, connector endpoints, installations, and secret references.")
        targets[deployment_id] = ResetDeploymentConfig(
            StagingResetScope(str(deployment_id), origin, installation), key_id, mount, secret_env,
            discovery_key_id, discovery_secret_env,
        )
        endpoints.add(endpoint)
        installations.add(installation)
        secret_refs.update(references)
    return targets


@sensitive_variables()
def configured_reset_deployments():
    """Resolve write credentials for the API and worker or use legacy settings."""
    configurations = load_reset_deployment_config()
    if configurations is None:
        return None
    targets = {}
    secrets = set()
    for deployment_id, config in configurations.items():
        secret = os.environ.get(config.secret_env, "")
        if not re.fullmatch(r"[0-9a-f]{64}", secret):
            raise DiscoveryError(f"Configure the write secret for reset deployment #{deployment_id}.")
        if secret in secrets:
            raise DiscoveryError("Reset deployments must use distinct write secrets.")
        targets[deployment_id] = ResetDeployment(config.scope, config.key_id, config.mount, secret)
        secrets.add(secret)
    return targets

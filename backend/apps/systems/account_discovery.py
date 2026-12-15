import hashlib
import hmac
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.audit.models import AuditLog

from .account_management_models import DeploymentAccountDiscoveryState, DeploymentConnectorCredentials, ManagedDeploymentAccount
from .models import Deployment


class DiscoveryError(Exception):
    pass


class ConnectorAuthorizationError(DiscoveryError):
    pass


IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,80}", re.ASCII)
MOUNT = re.compile(r"(?:/[A-Za-z0-9_-]+)+", re.ASCII)
MAX_RESPONSE = 256 * 1024
MAX_PAGES = 100


def parse_origin(url):
    try:
        origin = urlsplit(url)
        host = origin.hostname.encode("idna").decode("ascii") if origin.hostname else ""
        valid = (
            origin.scheme == "https" and origin.port in (443, None)
            and host and "." in host and not host.endswith(".")
            and origin.username is None and origin.password is None
            and not origin.query and not origin.fragment
        )
        if valid and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part) for part in host.split(".")):
            return host
    except (ValueError, UnicodeError):
        pass
    raise DiscoveryError("The deployment requires a valid HTTPS origin on port 443.")


def public_addresses(host):
    try:
        addresses = {row[4][0] for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        ips = [ipaddress.ip_address(value) for value in addresses]
        if not ips or any(
            not address.is_global or address.is_multicast
            or isinstance(address, ipaddress.IPv6Address) and (address.sixtofour or address.teredo)
            for address in ips
        ):
            raise DiscoveryError("The deployment must resolve only to public unicast addresses.")
    except (OSError, ValueError):
        raise DiscoveryError("The deployment hostname could not be resolved.") from None
    return sorted(addresses)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, addresses, timeout):
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self.addresses = addresses

    def connect(self):
        deadline = time.monotonic() + self.timeout
        for address in self.addresses:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                raw = socket.create_connection((address, 443), timeout=remaining)
            except OSError:
                continue
            try:
                raw.settimeout(max(0.001, deadline - time.monotonic()))
                self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
                return
            except BaseException:
                raw.close()
                raise
        raise OSError("Could not connect to the validated deployment addresses.")


class DiscoveryClient:
    @sensitive_variables("secret")
    def __init__(self, origin, mount, installation, key_id, secret):
        self.host = parse_origin(origin)
        if not MOUNT.fullmatch(mount) or not IDENTIFIER.fullmatch(installation) or not IDENTIFIER.fullmatch(key_id):
            raise DiscoveryError("Invalid connector mount, installation ID, or key ID.")
        if not re.fullmatch(r"[0-9a-f]{64}", secret):
            raise DiscoveryError("Configure a 32-byte connector secret encoded as lowercase hex.")
        self.mount = mount
        self.installation = installation
        self.key_id = key_id
        self.secret = bytes.fromhex(secret)

    def get(self, path, **query):
        _, result = self.request("GET", path, **query)
        return result

    @sensitive_variables("body")
    def request(self, method, path, *, body=None, accepted_statuses=(200,), **query):
        target = self.mount + path + ("?" + urlencode(query) if query else "")
        timestamp = str(int(time.time()))
        nonce = uuid4().hex
        message = "\n".join(("codverts-connector-v1", self.installation, self.key_id, method, target, timestamp, nonce))
        if body is not None:
            message += "\n" + hashlib.sha256(body).hexdigest()
        headers = {
            "Accept": "application/json", "X-Codverts-Key": self.key_id, "X-Codverts-Timestamp": timestamp,
            "X-Codverts-Nonce": nonce, "X-Codverts-Signature": hmac.digest(self.secret, message.encode(), "sha256").hex(),
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection = PinnedHTTPSConnection(self.host, public_addresses(self.host), timeout=10)
        try:
            connection.request(method, target, body=body, headers=headers)
            response = connection.getresponse()
            if response.status in (401, 403):
                raise ConnectorAuthorizationError("The connector rejected the credential. Check the key ID and secret.")
            if response.status == 404 and 404 not in accepted_statuses:
                raise DiscoveryError("The connector route was not found. Check its installation and mount path.")
            if response.status not in accepted_statuses or response.headers.get_content_type() != "application/json":
                raise DiscoveryError(f"The connector returned an unexpected response ({response.status}).")
            status = response.status
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise DiscoveryError("The connector response exceeded its size limit.")
            result = json.loads(raw)
        except ssl.SSLCertVerificationError:
            raise DiscoveryError("The connector TLS certificate could not be verified for the deployment hostname.") from None
        except (OSError, ValueError, http.client.HTTPException):
            raise DiscoveryError("The connector could not be reached securely or returned invalid JSON.") from None
        finally:
            connection.close()
        if not isinstance(result, dict):
            raise DiscoveryError("Invalid connector response.")
        return status, result

    def capabilities(self):
        health = self.get("/v1/health")
        capabilities = health.get("capabilities")
        if (
            health.get("installation_id") != self.installation or type(health.get("version")) is not int or health["version"] != 1
            or not isinstance(capabilities, list)
            or not all(capability in capabilities for capability in ("discover_accounts", "admin_reset_eligibility"))
        ):
            raise DiscoveryError("The connector identity, version, or capabilities did not match.")
        return capabilities

    @sensitive_variables("email", "body", "result")
    def lookup_account(self, email):
        if not isinstance(email, str):
            raise DiscoveryError("Invalid email address.")

        email = email.strip().lower()

        try:
            if not email or len(email) > 254:
                raise ValidationError("Invalid email address.")

            validate_email(email)

        except ValidationError:
            raise DiscoveryError("Invalid email address.") from None

        capabilities = self.capabilities()

        if "lookup_account_by_email_post" not in capabilities:
            return {"status": "unsupported"}

        body = json.dumps(
            {"email": email},
            separators=(",", ":"),
        ).encode("utf-8")

        _, result = self.request(
            "POST",
            "/v1/accounts/lookup",
            body=body,
        )

        lookup_status = result.get("status")

        if lookup_status in (
            "not_found",
            "ambiguous",
            "protected",
            "inactive",
            "not_eligible",
            "unsupported",
        ):
            if set(result) != {"status"}:
                raise DiscoveryError("Invalid connector lookup response.")

            return {"status": lookup_status}

        if lookup_status != "found" or set(result) != {"status", "account"}:
            raise DiscoveryError("Invalid connector lookup response.")

        account = result["account"]

        if not isinstance(account, dict) or set(account) != {"id", "email"}:
            raise DiscoveryError("Invalid connector account identity.")

        remote_id = account["id"]

        if (
            not isinstance(remote_id, str)
            or not 1 <= len(remote_id) <= 255
            or any(ord(char) < 32 for char in remote_id)
            or account["email"] != email
        ):
            raise DiscoveryError("Invalid connector account identity.")

        return {
            "status": "found",
            "account": {
                "id": remote_id,
                "email": email,
            },
        }

    @sensitive_variables("email", "body", "result")
    def lookup_alternative_account(self, email):
        if not isinstance(email, str):
            raise DiscoveryError("Invalid administrator email.")

        email = email.strip().lower()

        try:
            if not email or len(email) > 254:
                raise ValidationError("Invalid administrator email.")

            validate_email(email)

        except ValidationError:
            raise DiscoveryError("Invalid administrator email.") from None

        if email == "codverts@gmail.com":
            return {"status": "not_eligible"}

        capabilities = self.capabilities()

        if not all(
            capability in capabilities
            for capability in (
                "lookup_alternative_admin_post",
                "set_alternative_admin_password",
            )
        ):
            return {"status": "unsupported"}

        body = json.dumps(
            {"email": email},
            separators=(",", ":"),
        ).encode("utf-8")

        _, result = self.request(
            "POST",
            "/v1/accounts/alternative-lookup",
            body=body,
        )

        if not isinstance(result, dict):
            raise DiscoveryError("Invalid alternative lookup response.")

        lookup_status = result.get("status")

        if lookup_status in ("not_eligible", "unsupported"):
            if set(result) != {"status"}:
                raise DiscoveryError("Invalid alternative lookup response.")

            return {"status": lookup_status}

        if lookup_status != "found" or set(result) != {"status", "account"}:
            raise DiscoveryError("Invalid alternative lookup response.")

        account = result["account"]

        if not isinstance(account, dict) or set(account) != {"id", "email"}:
            raise DiscoveryError("Invalid administrator identity.")

        remote_id = account["id"]

        if (
            not isinstance(remote_id, str)
            or not remote_id.strip()
            or len(remote_id) > 255
            or any(ord(char) < 32 for char in remote_id)
            or account["email"] != email
        ):
            raise DiscoveryError("Invalid administrator identity.")

        return {
            "status": "found",
            "account": {
                "id": remote_id,
                "email": email,
            },
        }

    def snapshots(self):
        self.capabilities()
        accounts = {}
        cursors = set()
        rotation_seen = False
        query = {"limit": 100}
        for _ in range(MAX_PAGES):
            page = self.get("/v1/accounts", **query)
            results = page.get("results")
            if not isinstance(results, list) or len(results) > 100 or "next_cursor" not in page:
                raise DiscoveryError("Invalid connector account page.")
            for record in results:
                if not isinstance(record, dict):
                    raise DiscoveryError("Invalid connector account.")
                remote_id = record.get("id")
                display_name = record.get("display_name")
                rotation_account = record.get("is_rotation_account", False)
                staff_access = record.get("can_manage_staff_access", False)
                flags = ("eligible_admin", "protected")
                if (
                    not isinstance(remote_id, str) or not 1 <= len(remote_id) <= 255
                    or remote_id in accounts or not isinstance(display_name, str) or len(display_name) > 255
                    or record.get("status") not in ("active", "suspended")
                    or any(type(record.get(flag)) is not bool for flag in flags)
                    or type(rotation_account) is not bool
                    or type(staff_access) is not bool
                    or any(ord(character) < 32 for character in remote_id + display_name)
                ):
                    raise DiscoveryError("Invalid or duplicate connector account.")
                if rotation_account:
                    if rotation_seen or not isinstance(record.get("login"), str) or record["login"].lower() != "codverts@gmail.com":
                        raise DiscoveryError("The connector returned an invalid shared super-admin designation.")
                    rotation_seen = True
                accounts[remote_id] = {
                    "display_name": display_name or remote_id,
                    "enabled": record["status"] == "active",
                    "eligible_admin": record["eligible_admin"], "protected": record["protected"],
                    "is_rotation_account": rotation_account,
                    "can_manage_staff_access": staff_access and not rotation_account and not record["protected"],
                }
            cursor = page["next_cursor"]
            if cursor is None:
                return accounts
            if not isinstance(cursor, str) or not 1 <= len(cursor) <= 500 or cursor in cursors or not results:
                raise DiscoveryError("Invalid or repeated connector cursor.")
            cursors.add(cursor)
            query["cursor"] = cursor
        raise DiscoveryError("The connector exceeded the page limit.")


@sensitive_variables("expected_token")
def sync_accounts(
    deployment, connector, *, check_only=False, actor=None,
    expected_token=None, require_shared_admin=False,
):
    started_at = timezone.now()
    binding = DeploymentAccountDiscoveryState.objects.filter(deployment=deployment).first()
    if binding and (binding.environment_url != deployment.environment_url or binding.installation_id != connector.installation):
        raise DiscoveryError("The deployment is already bound to a different connector identity.")
    observed = connector.snapshots()

    if require_shared_admin:
        shared = [
            account for account in observed.values()
            if account["is_rotation_account"]
        ]

        if len(shared) != 1:
            raise DiscoveryError(
                "Exactly one designated shared administrator is required."
            )

        account = shared[0]

        if (
            not account["enabled"]
            or account["protected"]
            or not account["eligible_admin"]
        ):
            raise DiscoveryError(
                "The shared administrator is not eligible for password rotation."
            )

    if check_only:
        return len(observed)
    with transaction.atomic():
        current = Deployment.objects.select_for_update().get(pk=deployment.pk)
        if expected_token is not None and not DeploymentConnectorCredentials.objects.filter(
            deployment=current, encrypted_credentials=expected_token,
        ).exists():
            raise DiscoveryError("The saved connection changed during verification.")
        if current.environment_url != deployment.environment_url or current.status != Deployment.Status.ACTIVE:
            raise DiscoveryError("The deployment changed while discovery was running.")
        state, created = DeploymentAccountDiscoveryState.objects.get_or_create(
            deployment=current, defaults={"environment_url": current.environment_url,
                                          "installation_id": connector.installation, "last_started_at": started_at},
        )
        if not created:
            if state.environment_url != current.environment_url or state.installation_id != connector.installation:
                raise DiscoveryError("The deployment is already bound to a different connector identity.")
            if state.last_started_at >= started_at:
                raise DiscoveryError("A newer discovery run has already completed.")
            state.last_started_at = started_at
            state.save(update_fields=["last_started_at"])
        existing = ManagedDeploymentAccount.objects.filter(deployment=current)
        for remote_id, fields in observed.items():
            ManagedDeploymentAccount.objects.update_or_create(
                deployment=current, remote_id=remote_id,
                defaults={"is_rotation_account": False, "can_manage_staff_access": False, **fields, "verified_at": started_at},
            )
        existing.exclude(remote_id__in=observed).update(
            enabled=False, eligible_admin=False, protected=True, is_rotation_account=False,
            can_manage_staff_access=False, verified_at=started_at,
        )
        if actor is not None:
            AuditLog.objects.create(
                actor=actor, action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
                model_label="systems.DeploymentAccountDiscoveryState", object_id=str(state.pk),
                object_repr=f"Account connector for deployment #{current.pk}",
                changes={"deployment_id": current.pk, "installation_id": connector.installation,
                         "verified_accounts": len(observed)},
            )
    return len(observed)

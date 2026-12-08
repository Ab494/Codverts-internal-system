# Codverts Django connector

The connector provides authenticated connection checks, account discovery, and an opt-in staging reset queue. It requires a supported Django release in the 5.2 or 6.x series. The application using the connector supplies the rules for account visibility and protection.

## Install in a staging application

1. Build and install this Python package in the target application's environment.
2. Add `codverts_connector` to `INSTALLED_APPS`. Include `codverts_connector.urls` under a dedicated integration URL prefix.
3. Add `CODVERTS_CONNECTOR` settings with an `installation_id`, a `keys` mapping of key IDs to 32-byte secrets encoded as 64 lowercase hex characters, and an optional `adapter` dotted import path. Load secrets from the application's secret configuration. Use a unique installation ID and keys for each deployment.
4. Apply the connector migration through the staging release process. Schedule the `prune_connector_nonces` management command to remove expired replay records. All application processes serving the connector must use the same database.
5. Serve the connector over TLS. When using a reverse proxy, configure Django's secure-request handling only for a trusted proxy that strips incoming forwarding headers.

The adapter supplies `accounts()` as a queryset scoped to the permitted company or tenant, and `search(queryset, term)` narrows that queryset. It also supplies `display_name(user)`, `login(user)`, `status(user)`, `is_privileged(user)`, and `is_protected(user)`. Keep scope and protected-account decisions in the target application.

## Opt-in Django 4.1.5 pilot

The standard wheel requires Django 5.2 or newer. For a disposable Django 4.1.5
pilot, build a separate local-version wheel from the same connector source.
Build it from this directory with a Python environment that has pip:

```sh
python build_legacy_wheel.py --output-dir /tmp/codverts-legacy-wheel
```

In the isolated application's existing Django 4.1.5 virtual environment, install
the exact local wheel and check its dependencies. For connector version 0.1.4:

```sh
python -m pip install --no-index /tmp/codverts-legacy-wheel/codverts_django_connector-0.1.4+legacy.django415-py3-none-any.whl
python -m pip check
```

The wheel pins Django 4.1.5 and uses the standard distribution name, so only one
connector variant is installed at a time. Keep it out of the standard package
index. Apply connector migrations and test discovery and a reset on a disposable
administrator before any deployment decision. Django 4.1 is end of life. The
legacy wheel is for isolated compatibility pilots while upgrading the application.

### Legacy installation preflight and registration

Django compatibility policy:

| Django version | Connector support |
| --- | --- |
| 5.2 to below 7.0 | Standard installation |
| 4.1.5 final | Explicit legacy opt-in |
| Other versions | Rejected |

After configuring the adapter, mounting the connector and applying migrations,
run the local installation preflight:

```sh
python manage.py check_codverts_connector --mount /connect --allow-legacy
```

For shared administrator password rotation:

```sh
python manage.py check_codverts_connector --mount /connect --allow-legacy --shared-admin
```

Register the legacy installation:

```sh
python manage.py register_codverts_connector DEPLOYMENT_ID --ops-origin https://ops.example.org --allow-legacy --shared-admin
```

Omit --shared-admin for discovery-only deployments that do not require
shared administrator verification.

The legacy flag is required during preflight and registration.
It does not bypass configuration, migration, account policy when requested,
credential or remote verification checks.

Django 4.1.5 is no longer security-supported. The flag represents explicit
operator opt-in, not centralized approval. Use only for approved, isolated
compatibility pilots while planning an application upgrade.

### Compatibility verification

The connector regression suite has been verified against:

- Django 6.1.1 using the standard connector source.
- Django 4.1.5 using the installed legacy wheel.

Both environments passed all 42 connector tests using isolated SQLite databases.
Hosted deployment validation remains required before production rollout.

## Read protocol

The connector exposes `GET v1/health` and `GET v1/accounts` under its mount. Accounts accepts `limit`, `cursor`, and `search`. Cursors expire after ten minutes and are tied to the installation and search term.

Supply `X-Codverts-Key`, `X-Codverts-Timestamp` (Unix seconds), `X-Codverts-Nonce` (fresh 32-character lowercase hex value), and `X-Codverts-Signature`. The reference implementation is `authentication.signature`. It uses HMAC-SHA256 over newline-separated protocol identifier, installation ID, key ID, method, request target, timestamp, and nonce. The target includes the mounted path and encoded query in the order sent. Requests expire after a 60-second clock window. Retrying a read requires a new nonce and signature. To rotate a credential, configure a second key ID, switch the caller, then remove the old key.

A deployment advertises reset capability only when the staging reset queue is explicitly enabled and a separate operation credential is configured.

## Tests

From this directory, run `PYTHONPATH=src python -m django test --settings=tests.settings`. The tests use an isolated SQLite database.

## Administrator reset confirmation in staging

The optional `codverts_connector.reset_urls` module mounts native Django confirmation and completion pages. Set `CODVERTS_CONNECTOR["reset_origin"]` to the deployment's trusted HTTPS origin, configure the application's email backend and sender, and review Django's password validators and `PASSWORD_RESET_TIMEOUT`. Use a controlled mailbox on staging. The adapter implements `reset_admins()` as a scoped queryset of eligible system administrators. Active, password-enabled accounts with an email address can proceed if the adapter does not mark them as protected. Scope and protection are checked again during confirmation.

The internal `send_admin_reset_link(user_id)` service issues the link. The connector worker calls it only for a queued operation. The requesting Codverts Ops service enforces password confirmation and independent approval before submission. Before hosting the confirmation routes, redact token-bearing reset URLs from proxy and application access logs. Keep the public confirmation endpoint separate from authenticated connector endpoints.


## Staging reset operations

Apply connector migration `0002_adminresetoperation`. In the isolated test deployment set `enable_reset_operations` to true and provide `reset_keys` using different key IDs and secret values from the discovery keys. Schedule `process_admin_resets` on the POS staging host. It processes at most 25 operations per invocation. Keep the SMTP timeout comfortably below the two-minute receipt uncertainty threshold.

`POST v1/operations` accepts an approved operation UUID, action `send_admin_reset`, and opaque `account_id`. Append the lowercase SHA-256 hex digest of the exact JSON body to the signed message as an eighth newline-separated element. Reusing a UUID with the same target returns the old receipt. Reusing it for another target fails. `GET v1/operations/{id}` uses the write credential and the ordinary GET signature. Every attempt uses a fresh nonce.

The worker rechecks account eligibility before mail delivery, expires queued operations after five minutes, and never reclaims an abandoned send. An uncertain SMTP outcome is reported for review. The `link_sent` receipt means the mail backend accepted the message. It does not attest inbox delivery or a password change. Disabling reset operations stops new submissions and processing.


## Automatic registration for a new installation

Register the system and deployment in Ops first. Keep the exact public HTTPS
origin in Systems Registry. A technical administrator opens the unconnected
deployment's **Connection settings → Installer token**, confirms their Ops
password, and generates a token. Tokens expire after 15 minutes, are single-use,
and are tied to that deployment and origin. Account discovery is the default.
Authorize password reset access only for a deployment with an approved
rotation account and protected recovery account.

During installation, generate a new private connector configuration on the
connector host. Run preparation as the dedicated site user and keep the file
outside the web root. The command preserves existing configuration files.

```sh
python manage.py register_codverts_connector DEPLOYMENT_ID   --prepare /private/path/codverts-connector.json
```

Load the JSON as part of the connector settings under the site's existing
secret-loading mechanism. For example, a Django settings module can load the
private path supplied by the release:

```python
import json
import os
from pathlib import Path

CODVERTS_CONNECTOR = {
    **json.loads(Path(os.environ["CODVERTS_CONNECTOR_CONFIG"]).read_text()),
    "adapter": "accounts.connector_adapter.MurifeAccountAdapter",
}
```

Use the site's approved adapter and scope settings. Mount the connector at
`/connect`, install its migrations, and deploy the application before registering. When both the installation and token authorize password
reset access, add `--enable-password-changes` to the preparation command to
generate a second, distinct key. Validate that the unsigned health request
over HTTPS returns 401.

Run this from the installed connector so it reads the effective Django
settings. It sends the installer token and generated credentials directly to
the trusted Ops instance over verified HTTPS. The token is entered in a hidden
prompt. For a release pipeline, inject it through a private `--token-file`
and remove that file after registration. Keep tokens and request bodies out
of proxy and pipeline logs. Configure both applications to recognize HTTPS
only through a trusted reverse proxy that strips incoming forwarding headers.

```sh
python manage.py register_codverts_connector DEPLOYMENT_ID   --ops-origin https://ops.example.org
```

Ops uses the registered deployment URL for its signed HTTPS verification and
discovery. It stores credentials only after those checks succeed and reports
whether it found the shared administrator. A failed check leaves the token
valid until expiry. If the response is lost, check the deployment status in
Ops before retrying. Existing connections keep their current credentials and
use **Check connection** or the manual reconnect flow. This command provisions
and registers Django connectors. Other connectors keep the manual fallback
until they implement the same registration API.

## Simplified connector installer

The installer provides separate operations for environment detection,
package installation, credential preparation, application preflight
and registration.

### 1. Detect the target environment

    python3 install_connector.py --python /path/to/venv/bin/python

### 2. Verify the connector wheel

    python3 install_connector.py \
      --python /path/to/venv/bin/python \
      --wheel-dir /path/to/wheels \
      --sha256 TRUSTED_RELEASE_SHA256

### 3. Install the verified connector

Repeat the previous command with --apply.

Installation requires a dedicated virtual environment without inherited
system packages. Existing connector installations are not overwritten.
The installer does not upgrade or downgrade Django or install dependencies.

Obtain the expected checksum from a trusted release source.

### 4. Prepare private credentials

    python3 install_connector.py \
      --python /path/to/venv/bin/python \
      --manage-py /path/to/manage.py \
      --deployment DEPLOYMENT_ID \
      --prepare /private/path/connector.json \
      --enable-password-changes

Omit --enable-password-changes for discovery-only preparation.
The credential directory must already exist and be private.
Existing credential files are preserved.

### 5. Configure and deploy the application

Load the generated configuration through the application's secret
management mechanism. Configure the approved account adapter,
protected accounts, URL mount and connector migrations.

Application-specific configuration requires technical review.
The installer does not modify application settings or apply migrations.

### 6. Run application preflight

    python3 install_connector.py \
      --python /path/to/venv/bin/python \
      --manage-py /path/to/manage.py \
      --check \
      --mount /connect \
      --shared-admin

### 7. Register with Codverts Ops

Generate a deployment-specific installer token in Ops immediately
before registration.

    python3 install_connector.py \
      --python /path/to/venv/bin/python \
      --manage-py /path/to/manage.py \
      --deployment DEPLOYMENT_ID \
      --register \
      --ops-origin https://ops.example.org

Enter the token through the hidden prompt or provide a private
--token-file. Remove temporary token files after use.

The simplified registration workflow requires shared administrator
verification and HTTPS on port 443.

Use --allow-legacy for explicitly approved Django 4.1.5 compatibility
pilots. This version is no longer security-supported.

Initial connector deployment requires technical authorization.
Routine password rotation is performed through Codverts Ops.

Hosted registration and production rollout require separate validation.

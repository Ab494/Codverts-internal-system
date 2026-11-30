# Codverts Django connector

Version 0.1 provides authenticated connection checks and account discovery. It requires a supported Django release in the 5.2 or 6.x series. The application using the connector supplies the rules for account visibility and protection.

## Install in a staging application

1. Build and install this Python package in the target application's environment.
2. Add `codverts_connector` to `INSTALLED_APPS`. Include `codverts_connector.urls` under a dedicated integration URL prefix.
3. Add `CODVERTS_CONNECTOR` settings with an `installation_id`, a `keys` mapping of key IDs to 32-byte secrets encoded as 64 lowercase hex characters, and an optional `adapter` dotted import path. Load secrets from the application's secret configuration. Use a unique installation ID and keys for each deployment.
4. Apply the connector migration through the staging release process. Schedule the `prune_connector_nonces` management command to remove expired replay records. All application processes serving the connector must use the same database.
5. Serve the connector over TLS. When using a reverse proxy, configure Django's secure-request handling only for a trusted proxy that strips incoming forwarding headers.

The adapter supplies `accounts()` as a queryset scoped to the permitted company or tenant, and `search(queryset, term)` narrows that queryset. It also supplies `display_name(user)`, `login(user)`, `status(user)`, `is_privileged(user)`, and `is_protected(user)`. Keep scope and protected-account decisions in the target application.

## Read protocol

The connector exposes `GET v1/health` and `GET v1/accounts` under its mount. Accounts accepts `limit`, `cursor`, and `search`. Cursors expire after ten minutes and are tied to the installation and search term.

Supply `X-Codverts-Key`, `X-Codverts-Timestamp` (Unix seconds), `X-Codverts-Nonce` (fresh 32-character lowercase hex value), and `X-Codverts-Signature`. The reference implementation is `authentication.signature`. It uses HMAC-SHA256 over newline-separated protocol identifier, installation ID, key ID, method, request target, timestamp, and nonce. The target includes the mounted path and encoded query in the order sent. Requests expire after a 60-second clock window. Retrying a read requires a new nonce and signature. To rotate a credential, configure a second key ID, switch the caller, then remove the old key.

This version advertises only account discovery. A write-capable revision must authenticate the request body and implement persistent operation identity, replay handling, and result reconciliation before adding reset capability.

## Tests

From this directory, run `PYTHONPATH=src python -m django test --settings=tests.settings`. The tests use an isolated SQLite database.

## Administrator reset confirmation in staging

The optional `codverts_connector.reset_urls` module mounts native Django confirmation and completion pages. Set `CODVERTS_CONNECTOR["reset_origin"]` to the deployment's trusted HTTPS origin, configure the application's email backend and sender, and review Django's password validators and `PASSWORD_RESET_TIMEOUT`. Use a controlled mailbox on staging. The adapter implements `reset_admins()` as a scoped queryset of eligible system administrators. Active, password-enabled accounts with an email address can proceed if the adapter does not mark them as protected. Scope and protection are checked again during confirmation.

The internal `send_admin_reset_link(user_id)` service issues the link. There is no network operation to issue it in this revision. Integration code must enforce step-up, independent approval, and durable idempotency before calling it. Before hosting the confirmation routes, redact token-bearing reset URLs from proxy and application access logs. Keep the public confirmation endpoint separate from authenticated connector endpoints.

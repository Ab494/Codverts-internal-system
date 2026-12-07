# Murife Account Management pilot

Murife is the first Django POS target. The local source checkout is the separate `murife` repository. Its authentication stack uses `accounts.CustomUser` and `accounts.backends.EmailBackend`, which accepts email addresses or phone numbers. The connector exposes only the email address as the login identifier. POS authorization includes custom role flags and company membership in addition to Django flags. Review these rules in the POS before classifying accounts. The source has SMTP configuration and no password-reset route was found. The requirements and local virtual environment both use Django 4.1.5. The deployed virtual environment at `~/public_html` was also confirmed to use Django 4.1.5. The reusable connector requires Django 5.2 or later.

## Staging setup

- The local Systems Registry now contains Murife POS and staging deployment 2, linked to the Murife client.
- Confirm that the approved host serves isolated test accounts and can route reset messages to a controlled mailbox. Record the deployment ID, remote installation ID, company scope, and an explicit list of protected remote accounts.
- Prepare and test the connector in the Murife repository. Deploy it through the POS release process. Provision a narrowly scoped integration credential through the deployment secret configuration.
- Configure the deployment-specific integration in Codverts Ops. Keep discovery and reset disabled until connection identity, scope and capabilities have been verified.

## Murife adapter

After verifying the staging runtime meets the connector's Django requirement, install the connector and place `integrations/murife/connector_adapter.py` in the Murife `accounts` package. Configure `CODVERTS_CONNECTOR["adapter"]` as `accounts.connector_adapter.MurifeAccountAdapter`. Set `CODVERTS_MURIFE_ACCOUNTS` with the approved staging `company_id` and a nonempty `protected_user_ids` list. Use actual remote primary keys from the staging configuration. The adapter fails closed when either setting is missing. Superusers are always protected.

Discovery scopes to the configured company and emits the connector's minimal account fields. Review the conservative privilege flags with the POS owner before using them in a write-capable integration. The adapter and connector tests can run together from `integrations/django_connector` using `PYTHONPATH=src:../murife python -m django test tests test_connector_adapter --settings=tests.settings`.

## Local staging results

A tracked snapshot of Murife `f8c98f5` ran on Python 3.10 with Django 5.2.19 and a disposable MariaDB 10.11 database. The checks used synthetic accounts and in-memory email.

- The staging dependency list used Django 5.2 and compatible asgiref and sqlparse versions. It added `dropbox==12.1.0`, `numpy==2.2.6`, and `pandas==2.3.3` from the local POS environment. The current requirements omit the Dropbox and pandas imports. The staging copy used `mysqlclient==2.3.2` in place of the PyMySQL compatibility shim.
- All migrations applied. Django reported `auth.W004` for the non-unique username field. Email and phone authentication, bad-password rejection, and the POS login route passed.
- Connector installation identity, company isolation, protected-account classification, and replay rejection passed. MariaDB exposed a nonce expiry issue with Murife's `USE_TZ=False`. The connector now stores expiry consistently in UTC.
- Sales, stock, reporting, mail delivery, and reset operations remain to be exercised before relying on an upgraded hosted copy.

## Administrator reset scope

Murife's Admins register uses its `is_staff` flag. For staff offboarding, set
`rotation_superuser_id` in `CODVERTS_MURIFE_ACCOUNTS` to the verified local ID of
the deployment's `codverts@gmail.com` account. With this setting, only that
active Django superuser is eligible. The connector also requires the configured
company, the `is_staff` flag, and an existing usable password. Keep a separate
recovery account in `protected_user_ids`. Any other superuser remains
protected. Install the same adapter on HMS only after confirming its account
identity and company rules match.

If `rotation_superuser_id` is absent, only non-superuser staff can be eligible
for the legacy pilot. Native Django browser sessions for the rotation account
lose access on their next authenticated request after a password change. API
tokens or sessions from other authentication providers require their own
revocation mechanism.

In **Account Management → Shared super-admin**, each visible deployment shows
whether rotation is ready, its last confirmed password change through Codverts
Ops, and a shortcut to change that account's password. Apply Ops migration
`systems.0010`, deploy connector version 0.1.2 or later with the updated adapter,
and refresh discovery. The view relies on the connector's explicit designation.
Existing snapshots stay unverified for shared-account rotation until refreshed.

Use **History → Password resets** to review operations across deployments you can access.
Search by system, host or account and filter by outcome. Open an operation to
see its confirmed status and audit trail.

### Suspend or restore staff access

On a disposable deployment, install connector 0.1.3 or later, apply its
migrations and set `enable_staff_access` in `CODVERTS_CONNECTOR`. The app must use
Django database sessions. For the Murife adapter, set `managed_staff_ids` to
the exact staff account IDs that the connector may suspend or restore.
The shared rotation account, superusers and protected recovery accounts
are excluded. Refresh discovery after changing this configuration.

After applying Ops migration `systems.0011`, a platform administrator can use
**Open accounts → Suspend access** or **Restore access**. Each action requires
a reason and current password confirmation. The connector invalidates the
targeted user's database sessions. If the reply is interrupted, **Check access
change** reads the same receipt without repeating the operation.
Platform administrators can review the operator, reason, outcome and completion
time in **History → Staff access**.

The POS reset operation is opt-in for staging. Codverts Ops rechecks the initiating operator's deployment grant and target eligibility before first submission, then reconciles by the same operation ID. The hosted staging rollout also needs controlled mail delivery and reset URL token redaction in proxy and application logs.

## Codverts Ops reset authorization

The `admin-reset-requests` API authorizes a reset after the operator confirms their current Codverts Ops password. An operator needs the deployment's reset grant (`can_request`). Active platform administrators inherit reset access across deployments through the existing full-access roles or superuser flag. The password confirmation has a database-backed attempt limit. Each authorization records the actor, reason and timestamp. Legacy requests retain their original status, independent decisions and audit history.

The workflow uses trusted account snapshots. An account must be an eligible, enabled administrator on an active deployment, refreshed within the last hour. Protected and stale accounts are ineligible. Authorization queues the reset automatically for the configured staging deployment. Account discovery ingestion is implemented. A staging-only dispatch command and the POS worker now cover issuance and reconciliation after their migrations are applied. Migration `systems.0005_admin_reset_approvals` was applied locally after verifying the backup at `/tmp/codverts-pre-systems0005-yRuVcXHn.dump`. Django checks passed, no migrations remained pending, and Murife deployment 2 was preserved. The API required authentication and returned no requests to an operator without a deployment grant. Account snapshots and operator grants are still empty.

## Importing trusted account snapshots

Once the eligible-admin discovery capability is hosted on a TLS-enabled staging origin registered in Codverts Ops, run the following from `backend`. Provide `CODVERTS_DISCOVERY_SECRET` through the operator's protected environment. Use the deployment's approved HTTPS origin, remote installation ID and connector key ID.

```bash
./venv/bin/python manage.py sync_managed_accounts DEPLOYMENT_ID \
  --origin HTTPS_ORIGIN --installation INSTALLATION_ID --key-id KEY_ID
```

The importer accepts public HTTPS destinations on port 443, verifies the remote identity, and records the identity and deployment URL on the first complete run. A failed or incomplete scan preserves the last verified snapshot. A complete scan makes missing accounts ineligible while retaining request history. The manual importer does not connect to loopback staging, and this step has not imported data from Murife. Migration `systems.0006_account_discovery_state` was applied locally after verifying `/tmp/codverts-pre-systems0006-VBy9jWNc.dump`. Django checks passed, no migrations remained pending, and deployment 2 retained its original URL with no connector binding or imported accounts.

### Enrollment from a release pipeline

Use the existing deployment ID from Systems Registry. Install the connector in
the target release and provision two unique credentials per installation in the
release environment's secret store. Register their key IDs and environment
variable references in the deployment configuration below. Reuse those
credentials on subsequent releases until they are rotated.

After the target connector and its migrations are live, run this step from
the Ops backend environment. Inject `CODVERTS_RESET_DEPLOYMENTS_FILE` and
only the two secret variables referenced by the selected deployment.

```sh
./venv/bin/python manage.py sync_managed_accounts "$DEPLOYMENT_ID" --configured
```

Add `--check-only` to verify without saving the account snapshot. The command
fails if the origin in the deployment file differs from Systems Registry.
It verifies HTTPS, the connector identity, the direct-reset
capability, both credentials and the complete account inventory. The write
credential is tested by reading a receipt for an unused operation ID. The
command changes no passwords. A successful run enrolls or refreshes the same
deployment. A failed run preserves the last verified snapshot. The manual
command still accepts the explicit connector options for discovery-only
deployments and other one-off checks.

For a runner that installs the connector, applies its migrations and starts
the application, use the Ops release wrapper:

```sh
python3 scripts/release_with_account_enrollment.py --apply "$DEPLOYMENT_ID" -- ./release-app
```

Replace `./release-app` with the existing release command and its arguments.
The wrapper checks the enrollment configuration before starting the release,
withholds the Ops connector secrets from the release command's environment,
and enrolls only after the release command succeeds. A copy-only command,
such as the current Murife rsync script, needs its restart step included in
the supplied release command. If enrollment fails after release, rerun
`sync_managed_accounts "$DEPLOYMENT_ID" --configured` after fixing the issue.

Platform administrators can open **Delivery → Account Management → Integration
settings** and select **Connect system** on an existing deployment. Enter the installation ID,
mount path and discovery credentials. Add the reset credentials to verify
password-reset access as well. **Check connection** is an optional preview
that saves no binding or accounts. **Save connection** verifies the deployment,
then saves the encrypted connector credentials, stores the account snapshot,
and records an audit entry. The Ops server needs its existing
`SECRETS_ENCRYPTION_KEY` configured. Store a recovery copy of this key
separately from the database backup.

After enrollment, use **Open accounts** for day-to-day resets. Open
**Connection settings** to refresh accounts with the saved credentials or
replace the deployment's keys. Saving with **Enable password resets** unchecked switches the
connection to discovery-only access. Run
`manage.py run_admin_reset_worker --saved-connections` to reconcile
uncertain reset outcomes for browser-enrolled deployments.

## Local cross-application verification

An isolated Django 5.2 Murife checkout with a disposable SQLite database and in-memory email was tested together with the local Codverts Ops approval API. Codverts Ops generated real signed discovery requests, and a test bridge delivered them to Murife's Django request handler. Company scope and recovery-account protection passed. A requester could not approve their own request, and an independent operator approved it with current-password confirmation. The test then passed the approved account ID directly to Murife's local reset service. The synthetic administrator could log in with the new password, the old password was rejected, and the reset link could not be reused. Codverts Ops fixture records were rolled back.

That initial local bridge replaced the HTTPS transport and handed off to the reset service directly. This test establishes the discovery, approval and reset behavior on synthetic data, with hosted TLS and real mail delivery still pending at that stage. The browser workflow was added after this test.

## Account Management workspace

The Delivery menu shows Account Management to platform administrators and operators with a deployment grant. The workspace lists the deployments the operator can access and shows the last verified discovery time. Operators can search deployment accounts, start an administrator reset, and review a deployment's reset history. The workspace shows authorization and remote execution status separately. A staging grant and a verified account snapshot are needed to exercise the workspace with real accounts.

## Staging dispatch and reconciliation

Codverts Ops migration `systems.0007_admin_reset_dispatch` was applied locally after verifying `/tmp/codverts-pre-systems0007-dn7yFftC.dump`. No migrations remained pending. The API preserved deployment 2 and its existing request grant. Receipt serialization and system history passed with rolled-back fixtures, and Chrome confirmed both using a synthetic response. Apply connector migration `0002_adminresetoperation` on the isolated POS before staging dispatch. Configure one staging installation with `CODVERTS_RESET_STAGING_INSTALLATION` and provide its separate operation key through `CODVERTS_RESET_STAGING_SECRET`. Run:

```bash
./venv/bin/python manage.py dispatch_admin_reset OPERATION_UUID --origin STAGING_HTTPS_ORIGIN --key-id WRITE_KEY_ID
```

Repeat the command to poll the same operation's receipt. An observed receipt is never replaced with a fresh submission. A lost response is reconciled before a retry. Run `process_admin_resets` on the isolated POS. Approval alone does not submit any reset. The first deployment remains a manual staging dispatch, and the workspace shows remote receipts when available. Isolated verification dropped the submission response after Murife accepted it, reconciled the queued receipt, ran the POS worker twice, and confirmed exactly one in-memory message. The disposable administrator completed the reset, the old password failed, and the link could not be reused. The test bridge used signed HTTP requests with Django's test client in place of real HTTPS transport.

## HTTPS transport verification

The local demo request was independently approved. Its requester and approver can read the approval history, and the demo has no dispatch receipt. The connector regression suite negotiates real TLS with a local fixture while injecting only the test trust root and socket route. It exercises hostname validation, rejection of an untrusted certificate, redirect refusal, the exact signed POST payload, and lookup of the same operation receipt. Codverts Ops treats the operation as missing only when the connector returns both HTTP 404 and the agreed missing-operation code.

A separate local pilot was run on December 1, 2026 against an isolated Murife Django 5.2.19 instance, using a genuine HTTPS listener with a test CA, a disposable POS database, and a temporary PostgreSQL test database for Codverts Ops. The application sent signed discovery and dispatch requests over TLS. An independent approval produced a queued operation, and two POS worker runs produced one message in the file-backed test mailbox. Codverts Ops reconciled the receipt, and the test completed the reset over HTTPS with CSRF protection. Murife rejected the old password and the reused reset link, and accepted the new password. No live credentials or deployments were used.

Hosted DNS, a publicly trusted certificate chain, and real SMTP delivery remain to be verified on an isolated staging deployment.

## Pilot API contract

Paths below are relative to the connector mount. The POS implements the policy using its own user model, login backend and Django password reset flow.

| Request | Required behavior |
| --- | --- |
| GET /v1/health | Return a stable installation ID, version and supported capabilities. The caller checks the expected installation ID before enabling other actions. |
| GET /v1/accounts | Return a cursor-paginated list scoped to the configured company, with an opaque user ID, display name, login email, status, and privileged or protected flags. |
| POST /v1/operations | Accept an operation ID, action and opaque user ID. The pilot supports sending a reset link. Recheck company scope, target eligibility, and protected or privileged status at execution. |
| GET /v1/operations/{id} | Return the scoped operation state and a stable result code. Distinguish acceptance from confirmed password change when the POS can verify the latter. |

The POS persists operation identity and result. Repeated requests with the same operation ID and body return the original operation. An ID reused for a different body fails. A timeout after submission is reconciled by operation ID before any retry. An uncertain mail-dispatch outcome stays visible for review. Passwords and reset tokens stay in the native POS reset flow. Requests require verified TLS and deployment-specific authentication with replay protection.

## Pilot acceptance

1. Confirm discovery returns only accounts belonging to the configured test company. Verify protected and privileged account handling against the actual POS role policy.
2. Send and complete a real reset for a disposable test account through the controlled mailbox. Confirm the old password is rejected and the new password works through the POS login flow.
3. Repeat the operation ID and simulate a lost response after acceptance. Check that the connector can reconcile the request without issuing a second reset.
4. Verify denial for an unauthorized Codverts Ops actor, an actor scoped to another deployment, and direct connector requests that target a protected account. Verify password confirmation, the reset grant and audit history.
5. Confirm that telemetry and audit history contain safe operation IDs and outcome codes. Exercise credential rotation, pausing the connector, and recovery using the POS's local emergency procedure.

## Automatic staging dispatch

After applying `systems.0008` through the usual backup and migration process,
set these values in the environment of both the Ops API and worker:

- `CODVERTS_RESET_QUEUE_DEPLOYMENT` is the Ops deployment ID of the staging POS.
- `CODVERTS_RESET_QUEUE_ORIGIN` is the exact environment URL on the deployment
  and its verified discovery record, including any trailing slash.
- `CODVERTS_RESET_STAGING_INSTALLATION` is the verified connector installation ID.

On the worker only, inject `CODVERTS_RESET_STAGING_SECRET` as the connector write
secret. From the backend, run `./venv/bin/python manage.py run_admin_reset_worker
--key-id <write-key-id>` under a process supervisor. Add `--mount` if the connector
uses a custom mount, or `--once` to process at most one due reset and exit. Continue
to schedule Murife's `process_admin_resets` on the POS side. The Ops worker tracks
receipts while Murife handles mail delivery.

New authorizations created with the staging configuration queue automatically.
Existing unqueued records require a fresh reset for the automatic pilot. The
queue uses a two-minute database lease and polls active operations every 30
seconds. A fresh submission requires authorization less than one hour old and current
deployment grants and eligibility. Receipt reconciliation can continue for up to
two hours from authorization. Unresolved outcomes then show **Needs review**. Check the
original operation and the connector mail records before requesting another reset.
Supervisor restarts recover expired claims and use the original operation ID.

To pause dispatch, stop the worker. Remove the queue deployment and origin from
the API environment and restart the API to pause new enqueueing as well. Keep the
original queue binding intact when resuming. If the binding changed, review the
outstanding operations against the original connector before opening replacements.

## In-app administrator password reset

The Account Management dialog submits the replacement password directly to the
verified connector over signed HTTPS. Murife validates the password using its
Django password validators and saves the hash. The response contains an operation
ID and status. Codverts Ops stores the operator, target, reason and receipt
status. It never queues the replacement password. If the response is lost, the
worker reads the same operation's receipt without resubmitting the password.

For the disposable pilot, apply connector migration `0003` and set
`enable_direct_password_reset` to `True` in `CODVERTS_CONNECTOR`. Direct changes
use the existing connector write key. The email operation has a separate switch.
Set `CODVERTS_RESET_DIRECT_KEY_ID` on the Ops API and inject its matching
`CODVERTS_RESET_STAGING_SECRET` through the protected process environment.
Use the same deployment, origin, installation and mount in the API and receipt
worker. Keep password request bodies out of proxy, error-reporting and request
capture logs on both sides. Browser access to deployed Ops must use HTTPS.

Verify the new password works, the old password fails, and the operation history
shows **Password changed**. For uncertain operations, check the original receipt
before initiating another change.

### Configure multiple deployments

Set `CODVERTS_RESET_DEPLOYMENTS_FILE` on the Ops API and receipt worker to
the path of a JSON file. Use the deployment ID from Systems Registry, the
exact registered origin and the verified connector installation ID. The file
references deployment-specific write secrets injected by the process secret
store. It contains no secret values.

```json
[
  {
    "deployment_id": 5,
    "origin": "https://murife-demo.example.test/",
    "installation_id": "murife-local-stage",
    "mount": "/connect",
    "key_id": "write",
    "secret_env": "CODVERTS_RESET_SECRET_MURIFE_DEMO",
    "discovery_key_id": "read",
    "discovery_secret_env": "CODVERTS_DISCOVERY_SECRET_MURIFE_DEMO"
  }
]
```

Add one entry per enabled deployment. Deployment IDs, connector endpoints,
installation IDs and write secret values must be distinct. The API matches
the entry to the selected account and its verified binding before changing a
password. Deployments absent from the file cannot use direct resets. A
malformed file or misconfigured credential does not fall back to the legacy
configuration.

The discovery fields are required for the pipeline enrollment command. The API
and receipt worker use the write credential only, so they do not need the
discovery secrets injected.

Start the worker with `./venv/bin/python manage.py run_admin_reset_worker`.
It reads pending direct reset receipts for every configured deployment. The
worker never submits passwords or processes legacy email jobs in this mode.
Restart the worker after changing the file or rotating credentials. To
continue using the single-deployment configuration, leave
`CODVERTS_RESET_DEPLOYMENTS_FILE` unset and use the legacy command options.

## Connect a deployment with a single-use code

A technical administrator runs the following from a trusted Ops release
terminal after the deployment exists in Systems Registry. Keep the output out
of shared release logs. Codes expire after 15 minutes. Issuing a new code
replaces the previous one for the deployment. Redeeming a code verifies the
registered HTTPS origin, installation, and configured access before saving the
encrypted connection.

For a fresh Django connector, generate installation settings and a code:

```bash
./venv/bin/python manage.py issue_connection_code DEPLOYMENT_ID \
  --provision-config /private/path/murife-connector.json
```

The generated file is readable only by its owner. The command creates an
installation ID and discovery key and uses the default `/connect` mount.
Configure the Django connector to read those values from the deployment's
private settings and install the existing adapter with the intended scope.
Mount the connector at `/connect`. Generate the file during the release window
so the code remains valid when the route is available. Use
`--enable-password-changes` only for an approved deployment with a configured
rotation account and protected recovery. It provisions a separate reset key.
The command provisions settings values for the release. The release process
applies them to the deployed application.

For an existing connector, issue a code with its current installation settings
and keys by piping a private JSON object from the release secret store:

```bash
deployment_secret_export | ./venv/bin/python manage.py issue_connection_code DEPLOYMENT_ID
```

Here `deployment_secret_export` represents the existing private export
mechanism. The object uses the connector settings keys `installation_id`,
`keys`, optional `mount`, and, when enabled, `enable_direct_password_reset`
and `reset_keys`. Supply one selected discovery key and one selected reset key
when reset access is enabled. Keep the same installation ID for a deployment
that Ops already verified.

In **Integration settings**, open the intended deployment, paste the code,
confirm your Ops password, and choose **Connect system**. For a saved
connection, the dialog shows its status, password-reset availability, and last
verification. Use **Check connection** to verify the saved connection,
**Reconnect** to replace it using a new code, or **Disconnect** to remove its
saved credentials. Reconnect and disconnect require confirmation with your Ops
password. **Advanced settings** at the bottom retains the manual form for
technical administrators. A failed verification keeps the existing connection
and allows another attempt until the code expires.

Technical administrators can also issue codes from **Connection settings →
Advanced settings**. Enter the connector values from the release secret store,
confirm your Ops password, and choose **Generate connection code**. Copy the
code from the confirmation and share it through an approved private channel.
Issuing a code leaves the saved connection unchanged. Installations that
already work continue using their saved credentials.

The verification timer checks every five minutes for saved connections due for
a check. It updates account discovery and the last verification time, reports
failures to technical administrators, and removes expired enrollment codes.
The timer must run on the Ops host for background checks to occur.

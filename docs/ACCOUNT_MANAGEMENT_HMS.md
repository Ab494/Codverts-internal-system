# HMS Account Management pilot

On 2 December 2026, Codverts Ops rotated the HMS super-admin password for
`codverts@gmail.com` (HMS account ID 3). The signed HMS receipt and the Ops
audit history both recorded `password_changed`. A fresh HMS login with the
new password opened the dashboard. HMS rejected the previous password.

The disposable pilot account (ID 241) was deactivated and its password made
unusable. HMS was suspended again after the production test. Verified HTTPS
then failed hostname validation, so connector access is currently unavailable.

## Reactivation and connector verification

1. Coordinate an HMS test window with the site owner. After reactivation,
   verify that HTTPS presents a certificate valid for `hms.hatua.shop`.
2. Verify that the HMS WSGI worker on the HMS socket runs as the HMS site
   account. Keep the connector configuration readable only by that account.
   If worker recycling is necessary, identify the current PIDs from the HMS
   socket and recycle only those WSGI workers.
3. Keep Django debug mode disabled and explicitly allow `hms.hatua.shop`.
   Serve `/static/` through LiteSpeed from Django's configured static root.
4. Limit connector access to the approved Ops egress IP over verified HTTPS.
   The tested OpenLiteSpeed configuration also needed its internal WSGI
   rewrite target in the allowlist. Confirm the public routes match the
   site's intended maintenance state.
5. Verify that unsigned and malformed operation requests return JSON
   `401`. Check signed health, verify the reset credential with a signed
   lookup for an unused operation ID, and confirm discovery returns exactly
   the intended active super-admin. Keep the discovery and reset keys separate.

## Run and verify a rotation

In Codverts Ops, go to **Account Management → All deployments → HMS Pilot →
Open**. The legacy HMS connector does not populate **Shared super-admin**.
Confirm the hostname and account ID before selecting **Reset password**.
Enter credentials only in the password dialog.

Verify the Ops audit outcome against the signed HMS receipt. Test the new
password and rejection of the previous one in fresh browser sessions.

The hosted HMS Django session check passed on 5 December 2026. A signed
reset of disposable account 241 invalidated its existing authenticated
session, preserved an unrelated test user's session, and replaced the
disposable password. The test used Django's in-process client on the HMS
host and rolled back its database changes. Hosted HMS reports Django REST
Framework session and basic authentication. No separate administrator
token issuer was found in the installed apps or application source, so token
revocation is not applicable to this deployment. The public browser
session path was outside the in-process verification.

## Recovery

If the new credential fails, a server administrator with authorized HMS
shell access can use Django's interactive management command from the HMS
application directory:

```sh
../bin/python manage.py changepassword <verified-django-username>
```

Verify the Django username for the intended account before running the
command. Django prompts for the replacement password and handles hashing.
Record the recovery in the operational incident or change record. After any
temporary login window, remove the exception and verify the public site is
back in its intended state.

## Bulk rotation worker

Bulk execution uses the same verified deployment binding and reset
permissions as an individual change. Start with disposable deployments.
After applying systems migration 0015, run the worker as an Ops service:

```sh
python manage.py run_bulk_rotation_worker
```

The worker processes one target at a time. It requests the signed receipt
after a lost response and never resubmits the password. For an uncertain
result, open **History → Bulk rotations**, select **Check result**, and confirm
your Ops password. If there is still no confirmed receipt, the result stays
in **Needs review**. Operators can reopen **History → Bulk rotations** in Account Management and retrieve a confirmed password
after confirming their identity. The existing Ops encryption key protects
the generated passwords at rest. Keep the key separate from database backups.

## Scheduled connection checks

After applying systems migration 0016, schedule the following command every
five minutes through the Ops scheduler, or run it as one supervised process
with `--watch`. Use `--deployment <id>` to restrict a local check to one
deployment. Run one scheduler instance at a time.

```sh
python manage.py check_account_connections --limit 25 --interval-minutes 20
```

The command checks the oldest due saved connections first, verifies their
signed read and reset access, and refreshes eligible accounts. Adjust the
batch limit and frequency to cover the fleet before discovery becomes stale.
Technical administrators can filter **Needs attention only** in Integration
settings. Operators with the deployment's password-change grant can use
**Check now** with their Ops password. The check uses the existing saved
connection. **Refresh connections** reloads the latest saved status in the table.

### Production service configuration

The units in [ops/systemd](../ops/systemd/) assume the backend lives in
`/opt/codverts-ops/backend` and runs as `codverts-ops`. Adjust the service
account and paths to match the Ops API deployment. Use the API's database
and encryption settings through the restricted environment file at
`/etc/codverts-ops/backend.env`. Verify that the account can access the
release and the deployment-specific TLS trust configuration. The units
contain no secrets.

1. Apply the normal database release procedure and verify the migration plan.
2. Install the four units into `/etc/systemd/system` and run
   `systemctl daemon-reload`. Enable
   `codverts-account-verification.timer` and `codverts-account-receipts.service`
   with `systemctl enable --now` on one Ops host. Verify the timer and journal,
   then confirm connection timestamps, failure alerts and recovery in Ops.
3. Review pending rotation requests and obtain authorization for any
   pending production targets before enabling
   `codverts-account-rotation.service`. Starting that worker processes due
   requests immediately. Check the journal and History after a disposable run.
4. Monitor how long verification batches take. The timer waits five minutes
   after a batch completes. Keep the oldest successful checks within the
   one-hour readiness window and tune the batch limit to measured throughput.
5. To pause bulk dispatch, stop the rotation service. Keep receipt workers
   available to reconcile in-flight operations. To pause verification, stop
   the verification timer and its service.

Technical administrators can use **Revoke connection** in **Connection
settings** to remove the stored keys from Ops. To invalidate the keys at
the remote system, rotate or remove them on the connector. Reconnect in
Ops with the replacement keys when access should resume.


## Credential storage and report evidence

Ops stores generated rotation passwords as Fernet ciphertext in PostgreSQL
using `SECRETS_ENCRYPTION_KEY`. Retrieval requires the requester to still
have reset permission and confirm their Ops password. Access is audited,
and retrieval is blocked if the deployment binding changes, the connection
is revoked, or a newer change supersedes the result. Keep the encryption
key separate from database backups. Codverts Ops is the approved store for
generated rotation passwords. Item 3, credential storage and reporting,
is finished.

A signed password-change receipt confirms the change. Bulk results and CSV
reports label session sign-out as not measured for each successful rotation.
The hosted HMS session test is separate evidence documented above.

## Fleet browser verification

The Account Management browser check passed in headless Chrome with 105
simulated deployments served across six API pages. Select all included
103 ready deployments and excluded two that needed verification. Selection
persisted on the last page, review showed all 103, and changing the
environment filter cleared the selection. At 390 pixels wide, the review
dialog stayed within the viewport and the page had no horizontal overflow.
The check made no write requests. Hosted fleet testing remains pending.

## Repeatable rollout

1. Inventory each deployment in Systems Registry by hostname, environment,
   framework, connector version and owner. Confirm the shared administrator
   and a separate protected recovery account with the deployment owner.
2. Install the reusable connector for the framework and configure unique
   discovery and reset credentials per deployment. Record the installation ID
   with its deployment. Keep credentials in approved secret storage.
3. Enroll through Integration settings with discovery access first. Verify
   TLS, the installation binding, the shared account and recovery-account
   protection. Enable password changes only after those checks pass.
4. Validate hosted bulk rotation on two approved deployments with disposable
   administrators and an unrelated signed-in user on each deployment. Confirm
   the new credentials work, the old credentials fail, the targeted sessions
   end and unrelated sessions remain active. Record results without passwords.
5. Exercise one unavailable connector and a lost response after acceptance.
   Confirm successful targets remain successful, transient failures can be
   retried where eligible, and uncertain results reconcile against the
   original operation ID. Verify retrieval, report redaction and audit entries.
6. Expand in small batches. Monitor due checks, worker backlog, unknown
   results and connection alerts. Pause dispatch if the batch shows unexpected
   failures and reconcile outstanding operations before expanding.

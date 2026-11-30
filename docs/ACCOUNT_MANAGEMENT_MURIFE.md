# Murife Account Management pilot

Murife is the first Django POS target. The local source checkout is the separate `murife` repository. Its authentication stack uses `accounts.CustomUser` with unique email addresses and `accounts.backends.EmailBackend`. POS authorization includes custom role flags and company membership in addition to Django flags. Review these rules in the POS before classifying accounts. The source has SMTP configuration and no password-reset route was found. The requirements pin Django 4.1.5. Verify the deployed version and use a supported Django release for a production rollout.

## Staging setup

- Register or identify the client and system or project that owns the staging deployment in the existing Systems Registry. The local Registry has no Murife match by name or deployment URL.
- Confirm that the approved host serves isolated test accounts and can route reset messages to a controlled mailbox. Record the deployment ID, remote installation ID, company scope, and an explicit list of protected remote accounts.
- Prepare and test the connector in the Murife repository. Deploy it through the POS release process. Provision a narrowly scoped integration credential through the deployment secret configuration.
- Configure the deployment-specific integration in Codverts Ops. Keep discovery and reset disabled until connection identity, scope and capabilities have been verified.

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
4. Verify denial for an unauthorized Codverts Ops actor, an actor scoped to another deployment, and direct connector requests that target a protected account. Verify step-up, privileged approval and audit history.
5. Confirm that telemetry and audit history contain safe operation IDs and outcome codes. Exercise credential rotation, pausing the connector, and recovery using the POS's local emergency procedure.

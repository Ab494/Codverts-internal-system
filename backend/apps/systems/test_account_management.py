import json
from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connections, transaction
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.clients.models import Client

from .account_discovery import DiscoveryClient, DiscoveryError
from .account_management_models import (
    AdminResetDispatch, AdminResetEvent, AdminResetRequest, BulkRotationRequest, BulkRotationTarget, ConnectionNotification, DeploymentAccountDiscoveryState, DeploymentAccountGrant, DeploymentConnectionCode, DeploymentConnectorCredentials, ManagedDeploymentAccount,
    StaffAccessOperation,
)
from .account_reset_dispatch import ResetConnectorClient, direct_reset_client, dispatch_reset
from .account_reset_queue import StagingResetScope
from .account_reset_worker import claim_reset, finish_attempt, run_one_reset
from .models import Deployment
from .test_account_transport import HOST, route_test_socket, tls_peer


class AdminResetWorkflowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.requester = users.create_user(email="requester@example.test", password="fixture-request-password")
        cls.approver = users.create_user(email="approver@example.test", password="fixture-approval-password")
        cls.outsider = users.create_user(email="outsider@example.test", password="fixture-outside-password")

        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            cls.requester,
            "verify_accounts", "rotate_password",
            "bulk_rotate", "view_history", "reveal_passwords",
        )
        grant_account_permissions(
            cls.approver,
            "approve_rotation", "view_history",
        )

        grant_account_permissions(
            cls.outsider,
            "verify_accounts",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
        )


        client = Client.objects.create(name="Example")
        cls.deployment = Deployment.objects.create(client=client, environment_url="https://one.example.test")
        other = Deployment.objects.create(client=client, environment_url="https://two.example.test")
        DeploymentAccountDiscoveryState.objects.create(
            deployment=cls.deployment, environment_url=cls.deployment.environment_url,
            installation_id="first-pos", last_started_at=timezone.now(),
        )
        cls.account = ManagedDeploymentAccount.objects.create(
            deployment=cls.deployment, display_name="System administrator", remote_id="admin",
            enabled=True, eligible_admin=True, protected=False, verified_at=timezone.now(),
        )
        cls.other_account = ManagedDeploymentAccount.objects.create(
            deployment=other, display_name="Other admin", remote_id="admin",
            enabled=True, eligible_admin=True, protected=False, verified_at=timezone.now(),
        )
        DeploymentAccountGrant.objects.create(deployment=cls.deployment, user=cls.requester, can_request=True)
        DeploymentAccountGrant.objects.create(deployment=cls.deployment, user=cls.approver, can_approve=True)

    @override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
    def test_connection_tokens_reject_invalid_purpose_and_payload(self):
        from apps.projects.vault import encrypt
        from .account_connection_codes import (
            code_digest, redeem_connection_code, register_connector,
        )

        demo = Deployment.objects.create(
            client=self.deployment.client,
            environment_url=f"https://{HOST}/",
            environment="demo",
        )

        code = "cops_" + "a" * 43
        token = "cops_install_" + "b" * 43

        credentials = {
            "installation": "demo-installation",
            "mount": "/connect",
            "key_id": "read",
            "secret": "cd" * 32,
            "reset_key_id": None,
            "reset_secret": None,
        }

        binding = {
            "deployment_id": demo.pk,
            "environment_url": demo.environment_url,
        }

        connection_payload = {**binding, **credentials}
        installer_payload = {
            **binding,
            "issuer": self.outsider.pk,
            "allow_password_changes": False,
        }

        cases = [
            ("installer_as_code", token, installer_payload, False),
            ("code_as_installer", code, connection_payload, True),
            ("wrong_installer_payload", token, connection_payload, True),
            ("wrong_connection_payload", code, installer_payload, False),
            ("empty_payload", token, {}, True),
            ("list_payload", token, [], True),
            ("missing_issuer", token, binding, True),
            ("invalid_issuer", token, {
                **installer_payload, "issuer": True,
            }, True),
            ("negative_issuer", token, {
                **installer_payload, "issuer": -1,
            }, True),
            ("invalid_permission", token, {
                **installer_payload, "allow_password_changes": "false",
            }, True),
            ("unexpected_field", token, {
                **installer_payload, "extra": True,
            }, True),
            ("wrong_deployment", token, {
                **installer_payload, "deployment_id": self.deployment.pk,
            }, True),
            ("incomplete_reset_credentials", code, {
                **connection_payload, "reset_key_id": "write",
            }, False),
            ("malformed_token", "invalid-token", installer_payload, True),
        ]

        with patch(
            "apps.systems.account_connection_codes.save_deployment_enrollment"
        ) as enroll:
            for name, credential, payload, installer in cases:
                with self.subTest(case=name):
                    entry, _ = DeploymentConnectionCode.objects.update_or_create(
                        deployment=demo,
                        defaults={
                            "digest": code_digest(credential),
                            "encrypted_credentials": encrypt(json.dumps(payload)),
                            "expires_at": timezone.now() + timedelta(minutes=15),
                        },
                    )

                    with self.assertRaises(DiscoveryError):
                        if installer:
                            register_connector(demo.pk, credential, credentials)
                        else:
                            redeem_connection_code(
                                demo.pk, credential, actor=self.outsider,
                            )

                    self.assertTrue(
                        DeploymentConnectionCode.objects.filter(
                            pk=entry.pk, digest=code_digest(credential),
                        ).exists()
                    )

            for corrupted in ("invalid-ciphertext", encrypt("invalid-json")):
                entry, _ = DeploymentConnectionCode.objects.update_or_create(
                    deployment=demo,
                    defaults={
                        "digest": code_digest(token),
                        "encrypted_credentials": corrupted,
                        "expires_at": timezone.now() + timedelta(minutes=15),
                    },
                )

                with self.assertRaises(DiscoveryError):
                    register_connector(demo.pk, token, credentials)

                self.assertTrue(
                    DeploymentConnectionCode.objects.filter(pk=entry.pk).exists()
                )

            enroll.assert_not_called()

        self.assertFalse(
            DeploymentConnectorCredentials.objects.filter(deployment=demo).exists()
        )
        self.assertFalse(
            DeploymentAccountDiscoveryState.objects.filter(deployment=demo).exists()
        )
        self.assertFalse(
            ManagedDeploymentAccount.objects.filter(deployment=demo).exists()
        )

    def request_body(self, **overrides):
        return {"account": self.account.pk, "reason": "Administrator requested recovery",
                "idempotency_key": str(uuid4()), "current_password": "fixture-request-password", **overrides}

    def test_direct_authorization_and_idempotency_stay_deployment_scoped(self):
        url = reverse("admin-reset-request-list")
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.post(url, self.request_body(account=self.other_account.pk), format="json").status_code, 404)
        body = self.request_body()
        created = self.client.post(url, body, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["status"], "authorized")
        self.assertEqual(created.data["decided_by"], self.requester.pk)
        self.assertNotIn("current_password", created.data)
        self.assertEqual(self.client.post(url, body, format="json").status_code, 200)
        self.assertEqual(self.client.post(url, {**body, "reason": "Changed"}, format="json").status_code, 409)
        decision = reverse("admin-reset-request-decision", args=[created.data["id"]])
        self.assertEqual(self.client.post(decision, {"status": "approved", "current_password": body["current_password"]}, format="json").status_code, 403)
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(url).data["count"], 0)
        self.assertEqual(self.client.post(decision, {"status": "approved", "current_password": "fixture-outside-password"}, format="json").status_code, 404)
        self.client.force_authenticate(self.approver)
        self.assertEqual(self.client.post(url, self.request_body(), format="json").status_code, 403)

        from .account_test_helpers import grant_account_permissions
        grant_account_permissions(self.approver, "rotate_password")

        self.assertEqual(self.client.post(url, self.request_body(), format="json").status_code, 404)
        self.assertEqual(self.client.post(
            decision, {"status": "approved", "current_password": "fixture-approval-password"}, format="json",
        ).status_code, 409)
        self.assertEqual(AdminResetRequest.objects.count(), 1)
        self.assertEqual(list(AdminResetEvent.objects.values_list("action", flat=True)), ["authorized"])

    def test_password_confirmation_throttles_repeated_failures(self):
        self.client.force_authenticate(self.requester)
        url = reverse("admin-reset-request-list")
        for _ in range(5):
            attempt = self.client.post(url, self.request_body(current_password="wrong"), format="json")
            self.assertEqual(attempt.status_code, 403)
        self.assertEqual(self.client.post(url, self.request_body(), format="json").status_code, 429)
        self.assertFalse(AdminResetRequest.objects.exists())

    def test_protected_account_cannot_be_requested_or_approved(self):
        url = reverse("admin-reset-request-list")
        self.client.force_authenticate(self.requester)
        self.account.protected = True
        self.account.save(update_fields=["protected"])
        self.assertEqual(self.client.post(url, self.request_body(), format="json").status_code, 400)
        self.account.protected = False
        self.account.save(update_fields=["protected"])
        legacy = AdminResetRequest.objects.create(
            account=self.account, requester=self.requester, idempotency_key=uuid4(), reason="Legacy fixture",
        )
        self.account.protected = True
        self.account.save(update_fields=["protected"])
        self.client.force_authenticate(self.approver)
        decision = reverse("admin-reset-request-decision", args=[legacy.pk])
        self.assertEqual(self.client.post(decision, {"status": "approved", "current_password": "fixture-approval-password"},
                                          format="json").status_code, 400)
        self.assertEqual(AdminResetRequest.objects.get().status, "awaiting_approval")

    def test_operator_register_and_account_discovery_remain_deployment_scoped(self):
        self.client.force_authenticate(self.outsider)
        context = reverse("account-management-context")
        overview = reverse("account-management-overview")
        listing = reverse("account-management-list")
        accounts = reverse("account-management-accounts", args=[self.deployment.pk])
        self.assertEqual(self.client.get(context).data, {"has_access": False, "can_manage_connectors": False, "can_view_password_vault": False})
        self.assertEqual(self.client.get(listing).data["count"], 0)
        self.assertEqual(self.client.get(accounts).status_code, 404)
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.get(context).data, {"has_access": True, "can_manage_connectors": False, "can_view_password_vault": False})
        counts = self.client.get(overview)
        self.assertEqual(counts.data, {"total": 1, "verified": 1, "needs_verification": 0})
        self.assertEqual(self.client.get(listing, {"search": "two.example.test"}).data["count"], 0)
        result = self.client.get(listing, {"search": "one.example.test"})
        self.assertEqual(result.data["results"][0]["id"], self.deployment.pk)
        self.assertTrue(result.data["results"][0]["can_request"])
        self.assertEqual(self.client.get(accounts, {"search": "administrator"}).data["results"][0]["readiness"], "ready")
        self.assertEqual(self.client.get(accounts, {"search": "missing"}).data["count"], 0)
        self.assertEqual(self.client.get(reverse("account-management-accounts", args=[self.other_account.deployment_id])).status_code, 404)
        self.deployment.environment_url = "https://changed.example.test"
        self.deployment.save(update_fields=["environment_url"])
        self.assertEqual(self.client.get(accounts).data["count"], 0)
        self.assertEqual(self.client.get(overview).data["verified"], 0)

    def test_system_admins_can_authorize_resets_without_deployment_grants(self):
        role, _ = Role.objects.get_or_create(slug="administrator", defaults={"name": "Administrator"})
        self.outsider.roles.add(role)
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.outsider,
            "verify_accounts",
            "manage_connections",
            "manage_emails",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
            "view_vault",
            "reveal_passwords",
            "manage_access",
        )
        superuser = get_user_model().objects.create_superuser(
            email="super@example.test", password="fixture-outside-password",
        )
        for operator in (self.outsider, superuser):
            with self.subTest(operator=operator.pk):
                self.client.force_authenticate(operator)
                self.assertEqual(self.client.get(reverse("account-management-context")).data, {
                    "has_access": True, "can_manage_connectors": True, "can_view_password_vault": True,
                })
                deployments = self.client.get(reverse("account-management-list")).data["results"]
                self.assertEqual({entry["id"] for entry in deployments}, {
                    self.deployment.pk, self.other_account.deployment_id,
                })
                self.assertTrue(all(entry["can_request"] for entry in deployments))
                created = self.client.post(
                    reverse("admin-reset-request-list"),
                    self.request_body(current_password="fixture-outside-password"), format="json",
                )
                self.assertEqual(created.status_code, 201, created.data)
                client = Mock(installation="first-pos")
                client.get_receipt.return_value = None
                client.submit.return_value = "queued"
                self.assertEqual(dispatch_reset(created.data["id"], client), "queued")
                client.submit.assert_called_once()

    def test_shared_admin_view_uses_designation_scope_config_and_confirmed_receipt(self):
        self.client.force_authenticate(self.requester)
        listing = reverse("account-management-list")
        self.account.display_name = "codverts@gmail.com"
        self.account.save(update_fields=["display_name"])
        initial = self.client.get(listing, {"shared_admin": True}).data["results"][0]["shared_admin"]
        self.assertEqual(initial["status"], "unverified")
        self.assertIsNone(initial["account"])
        with patch("apps.systems.account_reset_dispatch.direct_reset_client") as dispatch:
            rejected = self.client.post(reverse("admin-reset-request-list"), self.request_body(
                rotation_only=True, new_password="disposable-replacement",
            ), format="json")
            self.assertEqual(rejected.status_code, 400)
            dispatch.assert_not_called()
        self.account.is_rotation_account = True
        self.account.save(update_fields=["is_rotation_account"])
        operation = self.approved_operation()
        AdminResetDispatch.objects.create(
            request=operation, installation_id="first-pos", environment_url=self.deployment.environment_url,
            remote_id=self.account.remote_id, remote_status="password_changed",
        )
        event = AdminResetEvent.objects.create(request=operation, action="password_changed")
        with (
            patch("apps.systems.account_management.configured_reset_deployments", return_value=None),
            patch("apps.systems.account_reset_dispatch.direct_reset_client", return_value=Mock(installation="first-pos")),
        ):
            rows = self.client.get(listing, {"shared_admin": True}).data["results"]
            self.assertEqual(len(rows), 1)
            rotation = rows[0]["shared_admin"]
            self.assertEqual(rotation["status"], "ready")
            self.assertEqual(rotation["account"]["id"], self.account.pk)
            self.assertEqual(rotation["last_password_change"], event.created_at)
        with patch("apps.systems.account_management.configured_reset_deployments", return_value={}):
            rotation = self.client.get(listing, {"shared_admin": True}).data["results"][0]["shared_admin"]
            self.assertEqual(rotation["status"], "not_configured")

    @override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
    def test_bulk_request_validates_scope_and_reconciles_without_resending(self):
        self.client.force_authenticate(self.requester)
        url = reverse("account-management-bulk-rotation-requests")
        payload = {
            "deployments": [self.deployment.pk], "reason": "Staff departure",
            "idempotency_key": str(uuid4()), "current_password": "fixture-request-password",
        }
        self.assertEqual(self.client.post(url, {
            **payload, "deployments": [self.deployment.pk, self.other_account.deployment_id],
        }, format="json").status_code, 403)
        self.assertEqual(self.client.post(url, payload, format="json").status_code, 409)
        self.account.is_rotation_account = True
        self.account.save(update_fields=["is_rotation_account"])
        Deployment.objects.filter(pk=self.deployment.pk).update(environment=Deployment.Environment.PRODUCTION)
        with (
            patch("apps.systems.account_management.configured_reset_deployments", return_value=None),
            patch("apps.systems.account_reset_dispatch.direct_reset_client", return_value=Mock(installation="first-pos")),
        ):
            created = self.client.post(url, payload, format="json")
            self.assertEqual(created.status_code, 201, created.data)
            self.assertFalse(created.data["requires_approval"])
            retried = self.client.post(url, payload, format="json")
            self.assertEqual(retried.status_code, 200, retried.data)
            self.assertEqual(retried.data, created.data)
            duplicate = self.client.post(url, {**payload, "reason": "Different"}, format="json")
            self.assertEqual(duplicate.status_code, 409)
        saved = BulkRotationRequest.objects.get()
        self.assertEqual(saved.targets[0]["account"], self.account.pk)
        self.assertEqual(saved.targets[0]["installation"], "first-pos")
        self.assertEqual(saved.targets[0]["environment"], "production")
        self.assertFalse(saved.requires_approval)
        self.assertFalse(AdminResetDispatch.objects.exists())
        self.assertEqual(AuditLog.objects.filter(model_label="systems.BulkRotationRequest").count(), 1)

        from .bulk_rotation import process_next_target

        job = saved.jobs.get()
        connector = Mock(installation="first-pos")
        connector.set_password.side_effect = DiscoveryError("Lost response")
        connector.get_receipt.return_value = "password_changed"
        with patch("apps.systems.account_reset_dispatch.direct_reset_client", return_value=connector):
            self.assertTrue(process_next_target())
            job.refresh_from_db()
            self.assertEqual(job.state, BulkRotationTarget.State.CHECKING)
            BulkRotationTarget.objects.filter(pk=job.pk).update(next_attempt_at=timezone.now())
            self.assertTrue(process_next_target())
        connector.set_password.assert_called_once()
        connector.get_receipt.assert_called_once_with(job.pk)
        job.refresh_from_db()
        self.assertEqual(job.state, BulkRotationTarget.State.CHANGED)
        self.assertNotIn(connector.set_password.call_args.args[2], job.encrypted_password)

        endpoint = reverse("account-management-bulk-rotation-password", args=[job.pk])
        payload = {"current_password": "fixture-request-password"}
        self.client.force_authenticate(self.outsider)

        denied = self.client.post(endpoint, payload, format="json")
        self.assertEqual(denied.status_code, 403)
        self.assertNotIn("password", denied.data)

        from .account_test_helpers import grant_account_permissions
        grant_account_permissions(self.outsider, "reveal_passwords")

        retired = self.client.post(endpoint, payload, format="json")
        self.assertEqual(retired.status_code, 410)
        self.assertNotIn("password", retired.data)

        self.client.force_authenticate(self.requester)

        retired = self.client.post(endpoint, payload, format="json")
        self.assertEqual(retired.status_code, 410)
        self.assertNotIn("password", retired.data)
        self.assertIn("no-store", retired["Cache-Control"])
        self.assertFalse(
            AuditLog.objects.filter(
                object_repr="Bulk rotation password retrieved"
            ).exists()
        )

        detail_url = reverse("account-management-bulk-rotation-detail", args=[saved.pk])
        report = self.client.get(detail_url)
        self.assertEqual(report.status_code, 200, report.data)
        self.assertEqual(report.data["reason"], saved.reason)
        result = report.data["results"][0]
        self.assertEqual(result["environment"], "production")
        self.assertEqual(result["state"], BulkRotationTarget.State.CHANGED)
        self.assertIsNotNone(result["completed_at"])
        self.assertEqual(result["session_verification"], "not_measured")
        self.assertNotIn("encrypted_password", result)
        self.assertNotIn(connector.set_password.call_args.args[2], str(report.data))
        listing = self.client.get(reverse("account-management-list"), {"shared_admin": True})
        self.assertEqual(listing.data["results"][0]["shared_admin"]["last_password_change"], result["completed_at"])
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(detail_url).status_code, 404)

    @override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
    def test_bulk_worker_keeps_104_deployments_isolated_across_mixed_outcomes(self):
        from .bulk_rotation import process_next_target

        now = timezone.now()
        deployments = Deployment.objects.bulk_create([
            Deployment(client=self.deployment.client, environment=Deployment.Environment.DEMO,
                       environment_url=f"https://rotation-{index}.example.test")
            for index in range(104)
        ])
        DeploymentAccountGrant.objects.bulk_create([
            DeploymentAccountGrant(user=self.requester, deployment=deployment, can_request=True)
            for deployment in deployments
        ])
        DeploymentAccountDiscoveryState.objects.bulk_create([
            DeploymentAccountDiscoveryState(deployment=deployment, environment_url=deployment.environment_url,
                                            installation_id=f"fixture-{index}", last_started_at=now)
            for index, deployment in enumerate(deployments)
        ])
        ManagedDeploymentAccount.objects.bulk_create([
            ManagedDeploymentAccount(
                deployment=deployment, remote_id=f"admin-{index}", enabled=True, eligible_admin=True,
                protected=False, is_rotation_account=True, verified_at=now,
            )
            for index, deployment in enumerate(deployments)
        ])
        connectors = {
            deployment.pk: Mock(
                installation=f"fixture-{index}", **{"set_password.return_value": "password_changed"},
            )
            for index, deployment in enumerate(deployments)
        }
        rejected, recovered, uncertain, unavailable = [item.pk for item in deployments[-4:]]
        connectors[rejected].set_password.return_value = "password_rejected"
        for deployment_id in (recovered, uncertain):
            connectors[deployment_id].set_password.side_effect = DiscoveryError("Response lost")
        connectors[recovered].get_receipt.return_value = "password_changed"
        connectors[uncertain].get_receipt.return_value = None

        self.client.force_authenticate(self.requester)
        payload = {
            "deployments": [item.pk for item in deployments], "reason": "Disposable fleet test",
            "idempotency_key": str(uuid4()), "current_password": "fixture-request-password",
        }
        with (
            patch("apps.systems.account_management.configured_reset_deployments", return_value=None),
            patch("apps.systems.account_reset_dispatch.direct_reset_client",
                  side_effect=lambda deployment: connectors[deployment.pk]),
        ):
            response = self.client.post(reverse("account-management-bulk-rotation-requests"), payload, format="json")
            self.assertEqual(response.status_code, 201, response.data)
            operation = BulkRotationRequest.objects.get(pk=response.data["id"])
            DeploymentAccountGrant.objects.filter(user=self.requester, deployment_id=unavailable).delete()
            for _ in deployments:
                self.assertTrue(process_next_target())
            self.assertFalse(process_next_target())
            self.assertEqual(operation.jobs.filter(state=BulkRotationTarget.State.CHECKING).count(), 2)
            BulkRotationRequest.objects.filter(pk=operation.pk).update(created_at=now - timedelta(hours=2))
            operation.jobs.filter(state=BulkRotationTarget.State.CHECKING).update(next_attempt_at=timezone.now())
            self.assertTrue(process_next_target())
            self.assertTrue(process_next_target())
            self.assertFalse(process_next_target())

        jobs = {job.account.deployment_id: job for job in operation.jobs.select_related("account")}
        self.assertEqual(len(jobs), 104)
        self.assertEqual(jobs[rejected].state, BulkRotationTarget.State.FAILED)
        self.assertEqual(jobs[recovered].state, BulkRotationTarget.State.CHANGED)
        self.assertEqual(jobs[uncertain].state, BulkRotationTarget.State.UNCERTAIN)
        self.assertEqual(jobs[unavailable].state, BulkRotationTarget.State.UNAVAILABLE)
        self.assertEqual(operation.jobs.filter(state=BulkRotationTarget.State.CHANGED).count(), 101)
        self.assertEqual(AuditLog.objects.filter(
            model_label="systems.BulkRotationTarget", changes__operation_id=str(operation.pk),
        ).count(), 104)
        self.assertEqual(jobs[rejected].encrypted_password, "")
        self.assertEqual(jobs[unavailable].encrypted_password, "")
        connectors[unavailable].set_password.assert_not_called()
        passwords = set()
        for deployment_id, connector in connectors.items():
            if deployment_id == unavailable:
                continue
            connector.set_password.assert_called_once()
            operation_id, account_id, password = connector.set_password.call_args.args
            self.assertEqual(operation_id, jobs[deployment_id].pk)
            self.assertEqual(account_id, jobs[deployment_id].account.remote_id)
            self.assertNotIn(password, jobs[deployment_id].encrypted_password)
            passwords.add(password)
        self.assertEqual(len(passwords), 103)
        connectors[recovered].get_receipt.assert_called_once_with(jobs[recovered].pk)
        connectors[uncertain].get_receipt.assert_called_once_with(jobs[uncertain].pk)

        retry = reverse("account-management-retry-bulk-rotation-result", args=[jobs[rejected].pk])
        confirmation = {"current_password": "fixture-request-password"}
        with patch("apps.systems.account_reset_dispatch.direct_reset_client", return_value=connectors[rejected]):
            self.assertEqual(self.client.post(reverse(
                "account-management-retry-bulk-rotation-result", args=[jobs[uncertain].pk],
            ), confirmation, format="json").status_code, 400)
            created = self.client.post(retry, confirmation, format="json")
            self.assertEqual(created.status_code, 201, created.data)
            self.assertEqual(self.client.post(retry, confirmation, format="json").data, created.data)
        retry_job = BulkRotationRequest.objects.get(pk=created.data["id"]).jobs.get()
        self.assertEqual(retry_job.state, BulkRotationTarget.State.QUEUED)
        self.assertNotEqual(retry_job.pk, jobs[rejected].pk)
        self.assertEqual(retry_job.account_id, jobs[rejected].account_id)
        connectors[rejected].set_password.assert_called_once()

        target = jobs[uncertain]
        check_url = reverse("account-management-check-bulk-rotation-result", args=[target.pk])
        confirmation = {"current_password": "fixture-request-password"}
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.post(check_url, {"current_password": "fixture-outside-password"}, format="json").status_code, 404)
        self.client.force_authenticate(self.requester)
        with patch("apps.systems.account_reset_dispatch.direct_reset_client", return_value=connectors[uncertain]):
            missing = self.client.post(check_url, confirmation, format="json")
            self.assertEqual(missing.status_code, 200, missing.data)
            self.assertEqual(missing.data["state"], BulkRotationTarget.State.UNCERTAIN)
            connectors[uncertain].get_receipt.return_value = "password_changed"
            recovered = self.client.post(check_url, confirmation, format="json")
            self.assertEqual(recovered.status_code, 200, recovered.data)
            self.assertEqual(recovered.data["state"], BulkRotationTarget.State.CHANGED)
            self.assertEqual(self.client.post(check_url, confirmation, format="json").data, recovered.data)
        target.refresh_from_db()
        self.assertEqual(target.state, BulkRotationTarget.State.CHANGED)
        self.assertEqual(connectors[uncertain].get_receipt.call_count, 3)
        connectors[uncertain].set_password.assert_called_once()
        self.assertEqual(AuditLog.objects.filter(
            object_id=str(target.pk), object_repr="Bulk rotation receipt checked",
        ).count(), 2)

    def test_shared_deployment_pages_include_environment_for_granted_deployments(self):
        environments = list(Deployment.Environment.values)
        deployments = Deployment.objects.bulk_create([
            Deployment(
                client=self.deployment.client, environment=environments[index % len(environments)],
                environment_url=f"https://fleet-{index}.example.test",
            )
            for index in range(104)
        ])
        hidden = deployments[-1]
        allowed = deployments[:-1]
        DeploymentAccountGrant.objects.bulk_create([
            DeploymentAccountGrant(user=self.requester, deployment=deployment, can_request=True)
            for deployment in allowed
        ])
        self.client.force_authenticate(self.requester)
        url = reverse("account-management-list")
        observed = {}
        page = 1
        while True:
            response = self.client.get(url, {"shared_admin": True, "search": "fleet-", "page": page})
            self.assertEqual(response.status_code, 200)
            for row in response.data["results"]:
                self.assertNotIn(row["id"], observed)
                observed[row["id"]] = row["environment"]
            if not response.data["next"]:
                break
            page += 1
        self.assertGreater(page, 1)
        self.assertEqual(observed, {deployment.pk: deployment.environment for deployment in allowed})
        self.assertNotIn(hidden.pk, observed)

    def test_cross_deployment_history_filters_outcomes_without_widening_access(self):
        for account, receipt in ((self.account, "password_changed"), (self.other_account, "needs_review")):
            reset = AdminResetRequest.objects.create(
                account=account, requester=self.requester, idempotency_key=uuid4(), reason="Fixture",
                status=AdminResetRequest.Status.AUTHORIZED,
            )
            AdminResetDispatch.objects.create(
                request=reset, installation_id="fixture", environment_url=account.deployment.environment_url,
                remote_id=account.remote_id, remote_status=receipt,
            )
        url = reverse("admin-reset-request-list")
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.get(url, {"outcome": "needs_review"}).data["count"], 0)
        self.assertEqual(self.client.get(url, {"search": "two.example.test"}).data["count"], 0)
        completed = self.client.get(url, {"search": "one.example.test", "outcome": "password_changed"})
        self.assertEqual(completed.data["count"], 1)
        row = completed.data["results"][0]
        self.assertEqual(row["environment_url"], self.deployment.environment_url)
        self.assertEqual(row["deployment_name"], self.deployment.client.name)
        self.assertEqual(row["remote_status"], "password_changed")

    def test_staff_access_rechecks_a_lost_receipt_without_repeating_the_change(self):
        url = reverse("account-management-staff-access", args=[self.deployment.pk])
        history_url = reverse("account-management-staff-access-history")
        body = {"account": self.account.pk, "operation_id": str(uuid4()), "enabled": False,
                "reason": "Offboarding fixture", "current_password": "fixture-outside-password"}
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.post(url, body, format="json").status_code, 403)
        self.assertEqual(self.client.get(history_url).status_code, 403)
        role, _ = Role.objects.get_or_create(slug="administrator", defaults={"name": "Administrator"})
        self.outsider.roles.add(role)
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.outsider,
            "verify_accounts",
            "manage_connections",
            "manage_emails",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
            "view_vault",
            "reveal_passwords",
            "manage_access",
        )
        self.client.force_authenticate(self.outsider)
        self.account.can_manage_staff_access = True
        self.account.is_rotation_account = True
        self.account.save(update_fields=["can_manage_staff_access", "is_rotation_account"])
        connector = Mock(installation="first-pos")
        connector.set_staff_access.side_effect = DiscoveryError("Connection lost")
        connector.get_receipt.return_value = "access_suspended"
        with patch("apps.systems.staff_access.direct_reset_client", return_value=connector):
            self.assertEqual(self.client.post(url, body, format="json").status_code, 400)
            connector.set_staff_access.assert_not_called()
            self.account.is_rotation_account = False
            self.account.save(update_fields=["is_rotation_account"])
            result = self.client.post(url, body, format="json")
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(result.data["outcome"], "pending")
            pending = self.client.get(history_url, {"outcome": "pending"}).data["results"][0]
            self.assertIsNone(pending["completed_at"])
            result = self.client.post(url, {**body, "operation_id": str(uuid4())}, format="json")
            self.assertEqual(result.data["outcome"], "access_suspended")
            connector.set_staff_access.assert_called_once()
            connector.get_receipt.assert_called_once()
        self.account.refresh_from_db()
        self.assertFalse(self.account.enabled)
        self.assertEqual(StaffAccessOperation.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(model_label="systems.StaffAccessOperation").count(), 2)
        history = self.client.get(history_url, {"search": "one.example.test", "outcome": "access_suspended"})
        self.assertEqual(history.status_code, 200, history.data)
        row = history.data["results"][0]
        self.assertEqual(row["requester"], self.outsider.pk)
        self.assertEqual(row["reason"], body["reason"])
        self.assertFalse(row["enabled"])
        self.assertIsNotNone(row["completed_at"])
        self.assertEqual(self.client.get(history_url, {"outcome": "pending"}).data["count"], 0)

    @override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
    def test_installer_token_registers_only_its_unconnected_demo_deployment(self):
        demo = Deployment.objects.create(client=self.deployment.client, environment_url=f"https://{HOST}/", environment="demo")
        issue = reverse("account-management-issue-installer-token", args=[demo.pk])
        register = reverse("account-management-register-connector", args=[demo.pk])
        password = {"current_password": "fixture-outside-password"}
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.post(issue, password, format="json").status_code, 403)
        role, _ = Role.objects.get_or_create(slug="administrator", defaults={"name": "Administrator"})
        self.outsider.roles.add(role)
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.outsider,
            "verify_accounts",
            "manage_connections",
            "manage_emails",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
            "view_vault",
            "reveal_passwords",
            "manage_access",
        )
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.post(issue, {"current_password": "wrong"}, format="json").status_code, 403)
        issued = self.client.post(issue, password, format="json")
        self.assertEqual(issued.status_code, 201, issued.data)
        self.assertIn("no-store", issued["Cache-Control"])
        payload = {
            "token": issued.data["token"], "installation": "demo-installation", "mount": "/connect",
            "key_id": "read", "secret": "cd" * 32,
        }
        entry = DeploymentConnectionCode.objects.get(deployment=demo)
        self.assertNotIn(payload["token"], entry.digest + entry.encrypted_credentials)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(register, payload, format="json").status_code, 403)
        wrong = reverse("account-management-register-connector", args=[self.deployment.pk])
        self.assertEqual(self.client.post(wrong, payload, format="json", secure=True).status_code, 400)
        excessive = {**payload, "reset_key_id": "write", "reset_secret": "ef" * 32}
        self.assertEqual(self.client.post(register, excessive, format="json", secure=True).status_code, 400)
        expires_at = entry.expires_at
        entry.expires_at = timezone.now() - timedelta(seconds=1)
        entry.save(update_fields=["expires_at"])
        self.assertEqual(self.client.post(register, payload, format="json", secure=True).status_code, 400)
        entry.expires_at = expires_at
        entry.save(update_fields=["expires_at"])
        self.outsider.roles.clear()
        self.assertEqual(self.client.post(register, payload, format="json", secure=True).status_code, 400)
        self.outsider.roles.add(role)
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.outsider,
            "verify_accounts",
            "manage_connections",
            "manage_emails",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
            "view_vault",
            "reveal_passwords",
            "manage_access",
        )
        with tls_peer("wrong.example.test", []) as (port, cert, requests), route_test_socket(port, cert):
            self.assertEqual(self.client.post(register, payload, format="json", secure=True).status_code, 400)
            self.assertEqual(requests, [])
        self.assertFalse(DeploymentConnectorCredentials.objects.filter(deployment=demo).exists())
        self.assertTrue(DeploymentConnectionCode.objects.filter(deployment=demo).exists())
        health = {"installation_id": "demo-installation", "version": 1,
                  "capabilities": ["discover_accounts", "admin_reset_eligibility"]}
        snapshot = {"results": [{"id": "admin", "display_name": "Demo administrator", "status": "active",
                                 "login": "codverts@gmail.com", "is_rotation_account": True,
                                 "protected": False, "eligible_admin": False}], "next_cursor": None}
        with tls_peer(HOST, [(200, health, {}), (200, snapshot, {})]) as (port, cert, requests), route_test_socket(port, cert):
            response = self.client.post(register, payload, format="json", secure=True)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data, {"verified_accounts": 1, "shared_admin_found": True, "reset_verified": False})
        self.assertTrue(all(request[0] == "GET" for request in requests))
        self.assertFalse(DeploymentConnectionCode.objects.filter(deployment=demo).exists())
        self.assertEqual(self.client.post(register, payload, format="json", secure=True).status_code, 400)
        saved = DeploymentConnectorCredentials.objects.get(deployment=demo)
        self.assertNotIn(payload["secret"], saved.encrypted_credentials)
        self.assertTrue(AuditLog.objects.filter(actor=self.outsider, object_repr="Connector registered with installer token").exists())
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.post(issue, password, format="json").status_code, 400)
        self.assertEqual(DeploymentConnectorCredentials.objects.get(deployment=demo).encrypted_credentials, saved.encrypted_credentials)

    @override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
    def test_rotation_registration_enforces_shared_admin_policy(self):
        demo = Deployment.objects.create(
            client=self.deployment.client,
            environment_url=f"https://{HOST}/",
            environment="demo",
        )
        role, _ = Role.objects.get_or_create(
            slug="administrator",
            defaults={"name": "Administrator"},
        )
        self.outsider.roles.add(role)
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.outsider,
            "verify_accounts",
            "manage_connections",
            "manage_emails",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
            "view_vault",
            "reveal_passwords",
            "manage_access",
        )
        self.client.force_authenticate(self.outsider)

        issue = reverse(
            "account-management-issue-installer-token",
            args=[demo.pk],
        )
        register = reverse(
            "account-management-register-connector",
            args=[demo.pk],
        )

        issued = self.client.post(issue, {
            "current_password": "fixture-outside-password",
            "allow_password_changes": True,
        }, format="json")
        self.assertEqual(issued.status_code, 201, issued.data)

        payload = {
            "token": issued.data["token"],
            "installation": "demo-installation",
            "mount": "/connect",
            "key_id": "read",
            "secret": "cd" * 32,
            "reset_key_id": "write",
            "reset_secret": "ef" * 32,
        }

        health = {
            "installation_id": "demo-installation",
            "version": 1,
            "capabilities": [
                "discover_accounts",
                "admin_reset_eligibility",
                "set_admin_password",
            ],
        }

        valid = {
            "id": "admin",
            "display_name": "Shared administrator",
            "login": "codverts@gmail.com",
            "status": "active",
            "is_rotation_account": True,
            "protected": False,
            "eligible_admin": True,
        }

        invalid_cases = {
            "missing": [],
            "undesignated": [
                {**valid, "is_rotation_account": False},
            ],
            "suspended": [
                {**valid, "status": "suspended"},
            ],
            "protected": [
                {**valid, "protected": True},
            ],
            "ineligible": [
                {**valid, "eligible_admin": False},
            ],
            "duplicate": [
                valid, {**valid, "id": "second-admin"},
            ],
            "wrong_login": [
                {**valid, "login": "other@example.test"},
            ],
        }

        def exchanges(accounts):
            return [
                (200, health, {}),
                (404, {"code": "operation_not_found"}, {}),
                (200, health, {}),
                (200, {
                    "results": accounts,
                    "next_cursor": None,
                }, {}),
            ]

        self.client.force_authenticate(None)

        original_digest = DeploymentConnectionCode.objects.get(
            deployment=demo,
        ).digest

        for name, accounts in invalid_cases.items():
            with self.subTest(case=name):
                with (
                    tls_peer(HOST, exchanges(accounts)) as (port, cert, requests),
                    route_test_socket(port, cert),
                ):
                    response = self.client.post(
                        register, payload, format="json", secure=True,
                    )

                self.assertEqual(response.status_code, 400, response.data)
                self.assertFalse(
                    DeploymentConnectorCredentials.objects.filter(
                        deployment=demo,
                    ).exists()
                )
                self.assertFalse(
                    DeploymentAccountDiscoveryState.objects.filter(
                        deployment=demo,
                    ).exists()
                )
                self.assertFalse(
                    ManagedDeploymentAccount.objects.filter(
                        deployment=demo,
                    ).exists()
                )
                self.assertEqual(
                    DeploymentConnectionCode.objects.get(
                        deployment=demo,
                    ).digest,
                    original_digest,
                )
                self.assertTrue(
                    all(request[0] == "GET" for request in requests)
                )

        with (
            tls_peer(HOST, exchanges([valid])) as (port, cert, requests),
            route_test_socket(port, cert),
        ):
            response = self.client.post(
                register, payload, format="json", secure=True,
            )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data, {
            "verified_accounts": 1,
            "shared_admin_found": True,
            "reset_verified": True,
        })
        self.assertFalse(
            DeploymentConnectionCode.objects.filter(
                deployment=demo,
            ).exists()
        )
        self.assertTrue(
            DeploymentConnectorCredentials.objects.filter(
                deployment=demo,
            ).exists()
        )
        self.assertTrue(
            ManagedDeploymentAccount.objects.get(
                deployment=demo, remote_id="admin",
            ).is_rotation_account
        )
        self.assertTrue(
            all(request[0] == "GET" for request in requests)
        )

    @override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
    def test_connection_code_is_bound_single_use_and_saves_verified_demo_connection(self):
        demo = Deployment.objects.create(client=self.deployment.client, environment_url=f"https://{HOST}/", environment="demo")
        with TemporaryDirectory() as directory:
            config_path = Path(directory) / "connector.json"
            stdout = StringIO()
            call_command("issue_connection_code", demo.pk, provision_config=config_path,
                         enable_password_changes=True, stdout=stdout)
            config = json.loads(config_path.read_text())
            self.assertEqual(config_path.stat().st_mode & 0o777, 0o600)
        code = stdout.getvalue().strip()
        entry = DeploymentConnectionCode.objects.get(deployment=demo)
        self.assertNotIn(code, entry.digest + entry.encrypted_credentials)
        self.assertNotIn(config["keys"]["discovery"], entry.encrypted_credentials)
        enrollment = reverse("account-management-connect-with-code", args=[demo.pk])
        summary = reverse("account-management-connection-summary", args=[demo.pk])
        issue = reverse("account-management-issue-connection-code", args=[demo.pk])
        issue_fields = {
            "installation": config["installation_id"], "mount": "/connect", "key_id": "discovery",
            "secret": config["keys"]["discovery"], "reset_key_id": "reset",
            "reset_secret": config["reset_keys"]["reset"], "current_password": "fixture-outside-password",
            "check_only": False,
        }
        body = {"code": code, "current_password": "fixture-outside-password"}
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.post(enrollment, body, format="json").status_code, 403)
        self.assertEqual(self.client.get(summary).status_code, 403)
        self.assertEqual(self.client.post(issue, issue_fields, format="json").status_code, 403)
        role, _ = Role.objects.get_or_create(slug="administrator", defaults={"name": "Administrator"})
        self.outsider.roles.add(role)
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.outsider,
            "verify_accounts",
            "manage_connections",
            "manage_emails",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
            "view_vault",
            "reveal_passwords",
            "manage_access",
        )
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(summary).data, {
            "status": "disconnected", "reset_enabled": None, "last_verified_at": None,
        })
        self.assertEqual(self.client.post(enrollment, {**body, "current_password": "wrong"}, format="json").status_code, 403)
        self.assertEqual(self.client.post(issue, {**issue_fields, "current_password": "wrong"}, format="json").status_code, 403)
        before_issue = timezone.now()
        issued = self.client.post(issue, issue_fields, format="json")
        self.assertEqual(issued.status_code, 201, issued.data)
        self.assertEqual(set(issued.data), {"code", "expires_at"})
        self.assertIn("no-store", issued["Cache-Control"])
        self.assertEqual(self.client.post(enrollment, body, format="json").status_code, 400)
        body["code"] = issued.data["code"]
        entry.refresh_from_db()
        self.assertGreaterEqual(entry.expires_at, before_issue + timedelta(minutes=15))
        self.assertLessEqual(entry.expires_at, timezone.now() + timedelta(minutes=15))
        self.assertTrue(AuditLog.objects.filter(actor=self.outsider, model_label="systems.DeploymentConnectionCode").exists())
        other = reverse("account-management-connect-with-code", args=[self.deployment.pk])
        self.assertEqual(self.client.post(other, body, format="json").status_code, 400)

        expires_at = entry.expires_at
        entry.expires_at = timezone.now() - timedelta(seconds=1)
        entry.save(update_fields=["expires_at"])
        self.assertEqual(self.client.post(enrollment, body, format="json").status_code, 400)
        entry.expires_at = expires_at
        entry.save(update_fields=["expires_at"])
        Deployment.objects.filter(pk=demo.pk).update(environment_url=f"https://{HOST}/changed/")
        self.assertEqual(self.client.post(enrollment, body, format="json").status_code, 400)
        Deployment.objects.filter(pk=demo.pk).update(environment_url=demo.environment_url)

        health = {"installation_id": config["installation_id"], "version": 1,
                  "capabilities": ["discover_accounts", "admin_reset_eligibility", "set_admin_password"]}
        snapshot = {"results": [{"id": "admin", "display_name": "Demo administrator", "status": "active",
                                 "login": "codverts@gmail.com", "is_rotation_account": True,
                                 "protected": False, "eligible_admin": True}], "next_cursor": None}
        receipt = (404, {"code": "operation_not_found"}, {})
        exchanges = [(200, health, {}), receipt, (200, health, {}), (200, snapshot, {})]
        with tls_peer("wrong.example.test", []) as (port, cert, requests), route_test_socket(port, cert):
            self.assertEqual(self.client.post(enrollment, body, format="json").status_code, 400)
            self.assertEqual(requests, [])
        self.assertTrue(DeploymentConnectionCode.objects.filter(deployment=demo).exists())
        self.assertFalse(DeploymentConnectorCredentials.objects.filter(deployment=demo).exists())
        with tls_peer(HOST, exchanges) as (port, cert, requests), route_test_socket(port, cert):
            response = self.client.post(enrollment, body, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, {"verified_accounts": 1, "reset_verified": True, "enrolled": True, "shared_admin_found": True})
        self.assertTrue(all(request[0] == "GET" for request in requests))
        self.assertFalse(DeploymentConnectionCode.objects.filter(deployment=demo).exists())
        self.assertEqual(self.client.post(enrollment, body, format="json").status_code, 400)
        self.assertTrue(ManagedDeploymentAccount.objects.get(deployment=demo, remote_id="admin").is_rotation_account)
        self.assertEqual(direct_reset_client(demo).secret, bytes.fromhex(config["reset_keys"]["reset"]))
        connected = self.client.get(summary).data
        self.assertEqual(set(connected), {"status", "reset_enabled", "last_verified_at"})
        self.assertEqual(connected["status"], "verified")
        self.assertTrue(connected["reset_enabled"])
        self.assertIsNotNone(connected["last_verified_at"])
        previous_check = timezone.now() - timedelta(minutes=25)
        DeploymentConnectorCredentials.objects.filter(deployment=demo).update(last_checked_at=previous_check)
        with tls_peer(HOST, exchanges) as (port, cert, requests), route_test_socket(port, cert):
            call_command("check_account_connections", deployment=demo.pk)
        checked = DeploymentConnectorCredentials.objects.get(deployment=demo)
        self.assertGreater(checked.last_checked_at, previous_check)
        self.assertFalse(checked.check_failed)
        self.assertTrue(all(request[0] == "GET" for request in requests))
        self.assertGreater(self.client.get(summary).data["last_verified_at"], connected["last_verified_at"])
        DeploymentConnectorCredentials.objects.filter(deployment=demo).update(check_failed=True)
        self.assertEqual(self.client.get(summary).data["status"], "needs_attention")
        revoke = reverse("account-management-revoke-connection", args=[demo.pk])
        self.assertEqual(self.client.post(revoke, {"current_password": body["current_password"]}, format="json").status_code, 204)
        self.assertEqual(self.client.get(summary).data["status"], "disconnected")
        self.assertTrue(AuditLog.objects.filter(actor=self.outsider, model_label="systems.DeploymentAccountDiscoveryState").exists())

    @override_settings(SECRETS_ENCRYPTION_KEY=Fernet.generate_key())
    def test_enrollment_requires_platform_admin_and_saves_audited_snapshot_only_after_preflight(self):
        deployment = self.other_account.deployment
        url = reverse("account-management-enroll", args=[deployment.pk])
        fields = {
            "installation": "other-pos", "key_id": "read", "secret": "ab" * 32,
            "reset_key_id": "write", "reset_secret": "cd" * 32,
            "current_password": "fixture-outside-password", "check_only": True,
        }
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.post(url, fields, format="json").status_code, 403)
        role, _ = Role.objects.get_or_create(slug="administrator", defaults={"name": "Administrator"})
        self.outsider.roles.add(role)
        from .account_test_helpers import grant_account_permissions

        grant_account_permissions(
            self.outsider,
            "verify_accounts",
            "manage_connections",
            "manage_emails",
            "rotate_password",
            "bulk_rotate",
            "approve_rotation",
            "view_history",
            "view_vault",
            "reveal_passwords",
            "manage_access",
        )
        self.client.force_authenticate(self.outsider)
        audit = AuditLog.objects.filter(model_label="systems.DeploymentAccountDiscoveryState")
        snapshot = {"admin": {"display_name": "Fresh admin", "enabled": True, "eligible_admin": True, "protected": False}}
        with (
            patch.object(DiscoveryClient, "snapshots", return_value=snapshot) as discover,
            patch.object(DiscoveryClient, "capabilities", return_value=["set_admin_password"]),
            patch("apps.systems.account_reset_dispatch.ResetConnectorClient.get_receipt", return_value=None),
        ):
            rejected = self.client.post(url, {**fields, "current_password": "wrong"}, format="json")
            self.assertEqual(rejected.status_code, 403)
            discover.assert_not_called()
            preflight = self.client.post(url, fields, format="json")
            self.assertEqual(preflight.status_code, 200, preflight.data)
            self.assertEqual(preflight.data, {"verified_accounts": 1, "reset_verified": True, "enrolled": False})
            self.assertFalse(DeploymentAccountDiscoveryState.objects.filter(deployment=deployment).exists())
            self.assertFalse(audit.exists())
            self.assertFalse(DeploymentConnectorCredentials.objects.filter(deployment=deployment).exists())
            saved = self.client.post(url, {**fields, "check_only": False}, format="json")
            self.assertEqual(saved.status_code, 200, saved.data)
            self.assertTrue(saved.data["enrolled"])
            stored = DeploymentConnectorCredentials.objects.get(deployment=deployment)
            self.assertNotIn(fields["secret"], stored.encrypted_credentials)
            self.assertNotIn(fields["reset_secret"], stored.encrypted_credentials)
            self.assertEqual(direct_reset_client(deployment).secret, bytes.fromhex(fields["reset_secret"]))
            self.assertRaises(DiscoveryError, direct_reset_client, Deployment(
                pk=deployment.pk, environment_url="https://changed.example.test",
            ))
            binding = DeploymentAccountDiscoveryState.objects.get(deployment=deployment)
            self.assertEqual(binding.installation_id, "other-pos")
            self.assertEqual(audit.get().actor, self.outsider)
            self.assertEqual(audit.get().changes, {
                "deployment_id": deployment.pk, "installation_id": "other-pos", "verified_accounts": 1,
            })

            account = ManagedDeploymentAccount.objects.get(deployment=deployment, remote_id="admin")
            body = {
                "account": account.pk, "reason": "Test browser enrollment", "idempotency_key": str(uuid4()),
                "current_password": fields["current_password"], "new_password": "disposable-new-password",
            }
            with patch.object(ResetConnectorClient, "set_password", side_effect=DiscoveryError("Connection lost")) as reset:
                response = self.client.post(reverse("admin-reset-request-list"), body, format="json")
            self.assertEqual(response.status_code, 201, response.data)
            dispatch = AdminResetDispatch.objects.get(request__account=account)
            reset.assert_called_once_with(dispatch.request_id, "admin", body["new_password"])
            self.assertEqual(dispatch.remote_status, "direct_pending")

            AdminResetDispatch.objects.filter(pk=dispatch.pk).update(next_attempt_at=timezone.now())
            with (
                patch("apps.systems.management.commands.run_admin_reset_worker.close_old_connections"),
                patch.object(ResetConnectorClient, "get_receipt", return_value="password_changed"),
            ):
                call_command("run_admin_reset_worker", saved_connections=True, once=True)
            dispatch.refresh_from_db()
            self.assertEqual(dispatch.remote_status, "password_changed")

            read_only = {key: value for key, value in fields.items() if not key.startswith("reset_")}
            response = self.client.post(url, {**read_only, "check_only": False}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            self.assertIsNone(direct_reset_client(deployment))
            refresh = reverse("account-management-refresh-connection", args=[deployment.pk])
            refreshed = self.client.post(refresh, {"current_password": fields["current_password"]}, format="json")
            self.assertEqual(refreshed.status_code, 200, refreshed.data)
            self.assertEqual(refreshed.data, {"verified_accounts": 1, "reset_verified": False, "enrolled": True})
            self.assertNotIn(fields["secret"], str(refreshed.data))

            self.client.force_authenticate(self.requester)
            operator_password = {"current_password": "fixture-request-password"}
            self.assertEqual(self.client.post(refresh, operator_password, format="json").status_code, 404)
            DeploymentAccountGrant.objects.create(user=self.requester, deployment=deployment, can_request=True)
            operator_row = next(
                row for row in self.client.get(reverse("account-management-list")).data["results"]
                if row["id"] == deployment.pk
            )
            self.assertTrue(operator_row["can_check_connection"])
            self.assertFalse(operator_row["can_enroll"])
            self.assertFalse(operator_row["has_saved_connector"])
            self.assertEqual(self.client.post(refresh, {}, format="json").status_code, 400)
            refreshed = self.client.post(refresh, operator_password, format="json")
            self.assertEqual(refreshed.status_code, 200, refreshed.data)
            self.assertEqual(refreshed.data["verified_accounts"], 1)
            self.assertEqual(self.client.post(url, fields, format="json").status_code, 403)
            self.client.force_authenticate(self.outsider)

            DeploymentConnectorCredentials.objects.filter(deployment=deployment).update(last_checked_at=None)
            discover.side_effect = DiscoveryError("Disposable connector offline")
            call_command("check_account_connections")
            connection = DeploymentConnectorCredentials.objects.get(deployment=deployment)
            self.assertTrue(connection.check_failed)
            self.assertIsNotNone(connection.last_checked_at)
            alerts = ConnectionNotification.objects.filter(deployment=deployment)
            self.assertEqual(list(alerts.values_list("user_id", "failed")), [(self.outsider.pk, True)])
            DeploymentConnectorCredentials.objects.filter(deployment=deployment).update(last_checked_at=None)
            call_command("check_account_connections")
            self.assertEqual(alerts.count(), 1)
            unread = reverse("account-management-connection-notification-count")
            self.assertEqual(self.client.get(unread).data["count"], 1)
            alert_list = reverse("account-management-connection-notifications")
            self.assertNotIn(fields["secret"], str(self.client.get(alert_list).data))
            attention = self.client.get(reverse("account-management-list"), {"needs_attention": True})
            row = next(row for row in attention.data["results"] if row["id"] == deployment.pk)
            self.assertTrue(row["connection_check_failed"])
            self.assertNotIn(fields["secret"], str(attention.data))
            self.client.force_authenticate(self.requester)
            self.assertEqual(self.client.get(reverse("account-management-list"), {"needs_attention": True}).status_code, 403)
            self.client.force_authenticate(self.outsider)
            discover.side_effect = None
            refreshed = self.client.post(refresh, {"current_password": fields["current_password"]}, format="json")
            self.assertEqual(refreshed.status_code, 200)
            connection.refresh_from_db()
            self.assertFalse(connection.check_failed)
            self.assertEqual(set(alerts.values_list("failed", flat=True)), {True, False})
            self.assertEqual(self.client.get(unread).data["count"], 2)
            alert_id = alerts.get(failed=True).pk
            mark_read = reverse("account-management-read-connection-notification", args=[alert_id])
            self.client.force_authenticate(self.requester)
            self.assertEqual(self.client.get(alert_list).status_code, 403)
            self.assertEqual(self.client.post(mark_read).status_code, 403)
            self.client.force_authenticate(self.outsider)
            self.assertEqual(self.client.post(mark_read).status_code, 204)
            self.assertEqual(self.client.get(unread).data["count"], 1)
            self.assertEqual(self.client.post(reverse("account-management-read-all-connection-notifications")).status_code, 204)
            self.assertEqual(self.client.get(unread).data["count"], 0)

            revoke = reverse("account-management-revoke-connection", args=[deployment.pk])
            confirmation = {"current_password": fields["current_password"]}
            self.client.force_authenticate(self.requester)
            self.assertEqual(self.client.post(revoke, confirmation, format="json").status_code, 403)
            self.client.force_authenticate(self.outsider)
            self.assertEqual(self.client.post(revoke, confirmation, format="json").status_code, 204)
            self.assertEqual(self.client.post(revoke, confirmation, format="json").status_code, 204)
            connection.refresh_from_db()
            self.assertEqual(connection.encrypted_credentials, "")
            self.assertRaisesMessage(DiscoveryError, "revoked", direct_reset_client, deployment)
            self.assertEqual(self.client.post(refresh, confirmation, format="json").status_code, 400)
            self.assertEqual(AuditLog.objects.filter(object_repr="Account connection revoked").count(), 1)
            discover.reset_mock()
            with (
                patch("apps.systems.management.commands.check_account_connections.close_old_connections"),
                patch("apps.systems.management.commands.check_account_connections.sleep",
                      side_effect=[None, KeyboardInterrupt]) as delay,
                self.assertRaises(KeyboardInterrupt),
            ):
                call_command("check_account_connections", deployment=deployment.pk, watch=True)
            self.assertEqual(delay.call_count, 2)
            discover.assert_not_called()
            listing = self.client.get(reverse("account-management-list"), {"needs_attention": True})
            revoked = next(row for row in listing.data["results"] if row["id"] == deployment.pk)
            self.assertTrue(revoked["connection_revoked"])
            self.assertFalse(revoked["has_saved_connector"])

    def approved_operation(self):
        return AdminResetRequest.objects.create(
            account=self.account, requester=self.requester, idempotency_key=uuid4(), reason="Fixture",
            status=AdminResetRequest.Status.APPROVED, decided_by=self.approver, decided_at=timezone.now(),
        )

    def queue_reset(self):
        historical = self.approved_operation()
        scope = StagingResetScope(str(self.deployment.pk), self.deployment.environment_url, "first-pos")
        self.client.force_authenticate(self.requester)
        with patch(
            "apps.systems.account_reset_queue.StagingResetScope.configured", return_value=scope,
        ):
            url = reverse("admin-reset-request-list")
            body = self.request_body()
            response = self.client.post(url, body, format="json")
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(response.data["remote_status"], "scheduled")
            self.assertEqual(self.client.post(url, body, format="json").status_code, 200)
        self.assertEqual(AdminResetDispatch.objects.count(), 1)
        self.assertFalse(AdminResetDispatch.objects.filter(request=historical).exists())
        return scope, AdminResetDispatch.objects.get()

    def test_worker_reclaims_after_exit_and_reconciles_without_resending(self):
        scope, job = self.queue_reset()
        abandoned = claim_reset(scope)
        self.assertIsNone(claim_reset(scope))
        AdminResetDispatch.objects.update(next_attempt_at=timezone.now() - timedelta(seconds=1))
        replacement = claim_reset(scope)
        finish_attempt(abandoned, "blocked")
        job.refresh_from_db()
        self.assertEqual(job.lease_token, replacement.lease_token)
        self.assertEqual(job.remote_status, "scheduled")
        AdminResetDispatch.objects.update(next_attempt_at=timezone.now() - timedelta(seconds=1))
        remote = Mock(installation="first-pos")
        remote.get_receipt.side_effect = (None, "queued", "link_sent")
        remote.submit.side_effect = DiscoveryError("Connection lost")
        for expected in ("receipt_pending", "queued", "link_sent"):
            self.assertTrue(run_one_reset(scope, remote))
            job.refresh_from_db()
            self.assertEqual(job.remote_status, expected)
            AdminResetDispatch.objects.filter(next_attempt_at__isnull=False).update(
                next_attempt_at=timezone.now() - timedelta(seconds=1),
            )
        remote.submit.assert_called_once_with(job.request_id, "admin")
        self.assertFalse(run_one_reset(scope, remote))

    def test_worker_isolates_deployments_and_blocks_revoked_reset_access(self):
        scope, job = self.queue_reset()
        remote = Mock(installation="first-pos")
        remote.get_receipt.return_value = None
        self.assertFalse(run_one_reset(StagingResetScope("9999", scope.environment_url, "first-pos"), remote))
        remote.get_receipt.assert_not_called()
        DeploymentAccountGrant.objects.filter(user=self.requester, deployment=self.deployment).update(can_request=False)
        self.assertTrue(run_one_reset(scope, remote))
        remote.submit.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.remote_status, "blocked")
        self.assertIsNone(job.next_attempt_at)

    def test_worker_expires_authorization_before_any_new_submission(self):
        scope, job = self.queue_reset()
        AdminResetRequest.objects.filter(pk=job.request_id).update(decided_at=timezone.now() - timedelta(minutes=61))
        remote = Mock(installation="first-pos")
        remote.get_receipt.return_value = None
        self.assertTrue(run_one_reset(scope, remote))
        remote.submit.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.remote_status, "expired")
        self.assertIsNone(job.next_attempt_at)

    def test_direct_reset_transmits_password_once_and_reconciles_receipt(self):
        self.client.force_authenticate(self.requester)
        body = self.request_body(new_password="disposable-new-password")
        scope = StagingResetScope(str(self.deployment.pk), self.deployment.environment_url, "first-pos")
        remote = Mock(installation="first-pos", host="one.example.test")
        remote.set_password.side_effect = DiscoveryError("Connection lost")
        url = reverse("admin-reset-request-list")
        with (
            patch("apps.systems.account_reset_queue.StagingResetScope.configured", return_value=scope),
            patch("apps.systems.account_reset_dispatch.direct_reset_client", return_value=remote),
        ):
            created = self.client.post(url, body, format="json")
            self.assertEqual(created.status_code, 201, created.data)
            self.assertEqual(created.data["remote_status"], "direct_pending")
            self.assertNotIn(body["new_password"], str(created.data))
            self.assertEqual(self.client.post(url, body, format="json").status_code, 200)
        job = AdminResetDispatch.objects.get()
        remote.set_password.assert_called_once_with(job.request_id, "admin", body["new_password"])
        for receipt in (None, "password_changed"):
            AdminResetDispatch.objects.update(next_attempt_at=timezone.now() - timedelta(seconds=1))
            remote.get_receipt.return_value = receipt
            self.assertTrue(run_one_reset(scope, remote))
        remote.submit.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.remote_status, "password_changed")
        self.assertIsNone(job.next_attempt_at)

    def test_manifest_routes_resets_and_receipts_by_verified_deployment(self):
        second = self.other_account.deployment
        DeploymentAccountGrant.objects.create(deployment=second, user=self.requester, can_request=True)
        DeploymentAccountDiscoveryState.objects.create(
            deployment=second, environment_url=second.environment_url,
            installation_id="second-pos", last_started_at=timezone.now(),
        )
        self.client.force_authenticate(self.requester)
        deployments = [(self.deployment, self.account, "first-pos", "11"), (second, self.other_account, "second-pos", "22")]
        entries = [
            {"deployment_id": deployment.pk, "origin": deployment.environment_url, "installation_id": installation,
             "key_id": f"write-{key}", "mount": "/connect", "secret_env": f"CODVERTS_RESET_SECRET_{key}"}
            for deployment, _, installation, key in deployments
        ]
        receipts = {}

        def lost_response(client, operation_id, remote_id, password):
            receipts[operation_id] = (client.installation, client.key_id, client.secret)
            raise DiscoveryError("Connection lost")

        def get_receipt(client, operation_id):
            self.assertEqual(receipts[operation_id], (client.installation, client.key_id, client.secret))
            return "password_changed"

        with TemporaryDirectory() as directory:
            config = Path(directory) / "deployments.json"
            config.write_text(json.dumps(entries))
            with (
                patch.dict("os.environ", {
                    "CODVERTS_RESET_DEPLOYMENTS_FILE": str(config),
                    "CODVERTS_RESET_SECRET_11": "11" * 32, "CODVERTS_RESET_SECRET_22": "22" * 32,
                }),
                patch.object(ResetConnectorClient, "set_password", autospec=True, side_effect=lost_response),
                patch.object(ResetConnectorClient, "get_receipt", autospec=True, side_effect=get_receipt),
                patch.object(ResetConnectorClient, "submit", autospec=True) as send_email,
                patch("apps.systems.management.commands.run_admin_reset_worker.close_old_connections"),
            ):
                url = reverse("admin-reset-request-list")
                for _, account, installation, key in deployments:
                    response = self.client.post(
                        url, self.request_body(account=account.pk, new_password="disposable-password"), format="json",
                    )
                    self.assertEqual(response.status_code, 201, response.data)
                    self.assertEqual(response.data["remote_status"], "direct_pending")
                    operation = AdminResetRequest.objects.get(pk=response.data["id"])
                    self.assertEqual(receipts[operation.pk], (installation, f"write-{key}", bytes.fromhex(key * 32)))
                AdminResetDispatch.objects.update(next_attempt_at=timezone.now())
                for _ in range(2):
                    call_command("run_admin_reset_worker", once=True)
                self.assertEqual(AdminResetDispatch.objects.filter(remote_status="password_changed", next_attempt_at=None).count(), 2)
                send_email.assert_not_called()

                with patch.dict("os.environ", {"CODVERTS_RESET_SECRET_22": "11" * 32}):
                    refused = self.client.post(url, self.request_body(new_password="disposable-password"), format="json")
                    self.assertEqual(refused.status_code, 503)
                    self.assertEqual(AdminResetDispatch.objects.count(), 2)

    def test_dispatch_reconciles_lost_response_without_resending(self):
        operation = self.approved_operation()
        client = Mock(installation="first-pos")
        client.get_receipt.side_effect = (None, "queued", "link_sent")
        client.submit.side_effect = DiscoveryError("Connection lost")
        with self.assertRaises(DiscoveryError):
            dispatch_reset(operation.pk, client)
        self.assertEqual(AdminResetDispatch.objects.get(request=operation).remote_status, "receipt_pending")
        self.assertEqual(dispatch_reset(operation.pk, client), "queued")
        self.assertEqual(dispatch_reset(operation.pk, client), "link_sent")
        self.assertEqual(dispatch_reset(operation.pk, client), "link_sent")
        client.submit.assert_called_once_with(operation.pk, "admin")
        self.assertEqual(list(operation.events.values_list("action", flat=True)), ["receipt_pending", "queued", "link_sent"])
        self.assertTrue(operation.events.filter(actor__isnull=True, action="link_sent").exists())

    def test_dispatch_rechecks_permissions_and_never_resends_after_receipt_disappears(self):
        operation = self.approved_operation()
        remote = Mock(installation="first-pos")
        remote.get_receipt.return_value = None
        remote.submit.return_value = "queued"
        self.assertEqual(dispatch_reset(operation.pk, remote), "queued")
        self.assertEqual(dispatch_reset(operation.pk, remote), "needs_review")
        remote.submit.assert_called_once()
        remote.get_receipt.return_value = "link_sent"
        self.assertEqual(dispatch_reset(operation.pk, remote), "link_sent")
        second = self.approved_operation()
        DeploymentAccountGrant.objects.filter(user=self.approver, deployment=self.deployment).update(can_approve=False)
        with self.assertRaises(DiscoveryError):
            dispatch_reset(second.pk, remote)
        self.assertEqual(remote.submit.call_count, 1)


class ResetClaimConcurrencyTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update_skip_locked")
    def test_second_worker_skips_locked_job_then_claims_after_rollback(self):
        client = Client.objects.create(name="Concurrency fixture")
        deployment = Deployment.objects.create(client=client, environment_url="https://one.example.test")
        account = ManagedDeploymentAccount.objects.create(
            deployment=deployment, remote_id="admin", display_name="Admin", verified_at=timezone.now(),
        )
        requester = get_user_model().objects.create_user(email="requester@example.test")
        approver = get_user_model().objects.create_user(email="approver@example.test")
        reset = AdminResetRequest.objects.create(
            account=account, requester=requester, decided_by=approver, decided_at=timezone.now(),
            idempotency_key=uuid4(), status=AdminResetRequest.Status.APPROVED,
        )
        scope = StagingResetScope(str(deployment.pk), deployment.environment_url, "first-pos")
        job = AdminResetDispatch.objects.create(
            request=reset, installation_id=scope.installation_id, environment_url=scope.environment_url,
            remote_id=account.remote_id, remote_status="scheduled", next_attempt_at=timezone.now(),
        )

        def claim_from_other_connection():
            try:
                return claim_reset(scope)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                self.assertEqual(claim_reset(scope).pk, job.pk)
                self.assertIsNone(pool.submit(claim_from_other_connection).result(timeout=5))
                transaction.set_rollback(True)
            self.assertEqual(pool.submit(claim_from_other_connection).result(timeout=5).pk, job.pk)

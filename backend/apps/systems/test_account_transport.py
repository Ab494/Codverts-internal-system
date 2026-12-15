import hashlib
import hmac
import json
import socket
import ssl
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from django.test import SimpleTestCase

from .account_discovery import DiscoveryError
from .account_reset_dispatch import ResetConnectorClient

HOST = "pos.example.test"
VALIDATED_ADDRESS = "93.184.215.14"
KEY = "ab" * 32


@contextmanager
def tls_peer(hostname, replies):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            requests.append((self.command, self.path, self.headers, body))
            code, result, extra_headers = replies[len(requests) - 1]
            payload = json.dumps(result).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            for field, value in extra_headers.items():
                self.send_header(field, value)
            self.end_headers()
            self.wfile.write(payload)

        do_GET = reply
        do_POST = reply

    with TemporaryDirectory() as directory:
        certificate = Path(directory) / "cert.pem"
        private_key = Path(directory) / "key.pem"
        certificate.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        private_key.write_bytes(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
        ))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certificate, private_key)
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            port = server.server_port
            server.socket = context.wrap_socket(server.socket, server_side=True)
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                yield port, certificate, requests
            finally:
                server.shutdown()
                worker.join(timeout=3)


@contextmanager
def route_test_socket(port, certificate=None):
    connect = socket.create_connection
    context = ssl.create_default_context(cafile=str(certificate) if certificate else None)
    connected = []

    def connect_fixture(address, **kwargs):
        connected.append(address)
        return connect(("127.0.0.1", port), **kwargs)

    # Inject only the fixture's DNS answer, socket destination and trust root.
    # The production HTTP client still negotiates TLS and validates the hostname.
    with (
        patch("apps.systems.account_discovery.public_addresses", return_value=[VALIDATED_ADDRESS]),
        patch("apps.systems.account_discovery.socket.create_connection", side_effect=connect_fixture),
        patch("apps.systems.account_discovery.ssl.create_default_context", return_value=context),
    ):
        yield connected


def reset_client():
    return ResetConnectorClient(f"https://{HOST}/", "/connect", "fixture-installation", "write-key", KEY)


class ConnectorTransportTests(SimpleTestCase):
    def test_real_tls_dispatch_signs_body_and_reconciles_receipt(self):
        operation = uuid4()
        receipt = {"id": str(operation), "status": "queued"}
        exchanges = [(404, {"code": "operation_not_found"}, {}), (202, receipt, {}), (200, receipt, {})]
        with tls_peer(HOST, exchanges) as (port, cert, requests), route_test_socket(port, cert) as connected:
            client = reset_client()
            self.assertIsNone(client.get_receipt(operation))
            self.assertEqual(client.submit(operation, "fixture-admin"), "queued")
            self.assertEqual(client.get_receipt(operation), "queued")
            self.assertEqual(connected, [(VALIDATED_ADDRESS, 443)] * 3)
            self.assertEqual(len({headers["X-Codverts-Nonce"] for _, _, headers, _ in requests}), 3)
            method, path, headers, body = requests[1]
            self.assertEqual((method, path, headers["Host"]), ("POST", "/connect/v1/operations", HOST))
            self.assertEqual(json.loads(body), {"id": str(operation), "action": "send_admin_reset", "account_id": "fixture-admin"})
            message = "\n".join(("codverts-connector-v1", "fixture-installation", "write-key", method, path,
                                 headers["X-Codverts-Timestamp"], headers["X-Codverts-Nonce"], hashlib.sha256(body).hexdigest()))
            self.assertEqual(headers["X-Codverts-Signature"], hmac.digest(bytes.fromhex(KEY), message.encode(), "sha256").hex())

    def test_tls_rejects_untrusted_certificate_and_wrong_hostname(self):
        for hostname, trust in ((HOST, False), ("other.example.test", True)):
            with self.subTest(hostname=hostname, trust=trust), tls_peer(hostname, []) as (port, cert, requests):
                with route_test_socket(port, cert if trust else None), self.assertRaises(DiscoveryError):
                    reset_client().get_receipt(uuid4())
                self.assertEqual(requests, [])

    def test_redirect_and_misleading_missing_receipt_cannot_trigger_resubmission(self):
        for reply in ((302, {}, {"Location": "https://other.example.test/"}),
                      (200, {"code": "operation_not_found"}, {}),
                      (404, {"code": "unexpected_route"}, {})):
            with self.subTest(status=reply[0]), tls_peer(HOST, [reply]) as (port, cert, requests):
                with route_test_socket(port, cert) as connected, self.assertRaises(DiscoveryError):
                    reset_client().get_receipt(uuid4())
                self.assertEqual(len(requests), 1)
                self.assertEqual(connected, [(VALIDATED_ADDRESS, 443)])


class EmailLookupTransportTests(SimpleTestCase):
    def client_for_lookup(self):
        from .account_discovery import DiscoveryClient

        return DiscoveryClient(
            f"https://{HOST}/",
            "/connect",
            "fixture-installation",
            "read-key",
            KEY,
        )

    def health(self, supported=True):
        capabilities = [
            "discover_accounts",
            "admin_reset_eligibility",
        ]

        if supported:
            capabilities.append("lookup_account_by_email_post")

        return {
            "installation_id": "fixture-installation",
            "version": 1,
            "capabilities": capabilities,
        }

    def test_real_tls_email_lookup_signs_request_body(self):
        result = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "admin@example.test",
            },
        }

        exchanges = [
            (200, self.health(), {}),
            (200, result, {}),
        ]

        with (
            tls_peer(HOST, exchanges) as (port, cert, requests),
            route_test_socket(port, cert) as connected,
        ):
            client = self.client_for_lookup()

            self.assertEqual(
                client.lookup_account(" ADMIN@EXAMPLE.TEST "),
                result,
            )

            self.assertEqual(len(requests), 2)
            self.assertEqual(
                connected,
                [(VALIDATED_ADDRESS, 443)] * 2,
            )

            method, path, headers, body = requests[1]

            self.assertEqual(method, "POST")
            self.assertEqual(path, "/connect/v1/accounts/lookup")
            self.assertEqual(headers["Host"], HOST)
            self.assertEqual(
                headers["Content-Type"],
                "application/json",
            )
            self.assertEqual(
                json.loads(body),
                {"email": "admin@example.test"},
            )

            message = "\n".join((
                "codverts-connector-v1",
                "fixture-installation",
                "read-key",
                method,
                path,
                headers["X-Codverts-Timestamp"],
                headers["X-Codverts-Nonce"],
                hashlib.sha256(body).hexdigest(),
            ))

            self.assertEqual(
                headers["X-Codverts-Signature"],
                hmac.digest(
                    bytes.fromhex(KEY),
                    message.encode(),
                    "sha256",
                ).hex(),
            )

            self.assertNotEqual(
                requests[0][2]["X-Codverts-Nonce"],
                requests[1][2]["X-Codverts-Nonce"],
            )

    def test_legacy_connector_does_not_receive_email(self):
        exchanges = [(200, self.health(False), {})]

        with (
            tls_peer(HOST, exchanges) as (port, cert, requests),
            route_test_socket(port, cert),
        ):
            self.assertEqual(
                self.client_for_lookup().lookup_account(
                    "admin@example.test",
                ),
                {"status": "unsupported"},
            )

            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0][0], "GET")
            self.assertEqual(requests[0][3], b"")

    def test_lookup_rejects_wrong_installation(self):
        health = self.health()
        health["installation_id"] = "different-installation"

        with (
            tls_peer(HOST, [(200, health, {})])
            as (port, cert, requests),
            route_test_socket(port, cert),
        ):
            with self.assertRaises(DiscoveryError):
                self.client_for_lookup().lookup_account(
                    "admin@example.test",
                )

            self.assertEqual(len(requests), 1)

    def test_lookup_rejects_redirect(self):
        exchanges = [
            (200, self.health(), {}),
            (302, {}, {
                "Location": "https://other.example.test/",
            }),
        ]

        with (
            tls_peer(HOST, exchanges) as (port, cert, requests),
            route_test_socket(port, cert) as connected,
        ):
            with self.assertRaises(DiscoveryError):
                self.client_for_lookup().lookup_account(
                    "admin@example.test",
                )

            self.assertEqual(len(requests), 2)
            self.assertEqual(len(connected), 2)

    def test_lookup_rejects_invalid_tls(self):
        for hostname, trust in (
            (HOST, False),
            ("other.example.test", True),
        ):
            with (
                self.subTest(hostname=hostname, trust=trust),
                tls_peer(hostname, []) as (port, cert, requests),
                route_test_socket(port, cert if trust else None),
            ):
                with self.assertRaises(DiscoveryError):
                    self.client_for_lookup().lookup_account(
                        "admin@example.test",
                    )

                self.assertEqual(requests, [])


class AlternativePasswordTransportTests(SimpleTestCase):
    def test_alternative_password_submission_and_reconciliation(self):
        operation = uuid4()
        email = "admin@example.test"
        password = "synthetic-fixture-password"

        receipt = {
            "id": str(operation),
            "action": "set_alternative_admin_password",
            "account_id": "42",
            "email": email,
            "status": "password_changed",
        }

        exchanges = [
            (200, receipt, {}),
            (200, receipt, {}),
        ]

        with tls_peer(HOST, exchanges) as (port, cert, requests):
            with route_test_socket(port, cert) as connected:
                client = reset_client()

                self.assertEqual(
                    client.set_alternative_password(
                        operation, "42", email, password,
                    ),
                    "password_changed",
                )

                self.assertEqual(
                    client.get_alternative_receipt(
                        operation, "42", email,
                    ),
                    "password_changed",
                )

                self.assertEqual(
                    connected, [(VALIDATED_ADDRESS, 443)] * 2,
                )

        self.assertEqual(len(requests), 2)

        method, path, headers, body = requests[0]

        self.assertEqual(method, "POST")
        self.assertEqual(path, "/connect/v1/operations")

        self.assertEqual(json.loads(body), {
            "id": str(operation),
            "action": "set_alternative_admin_password",
            "account_id": "42",
            "email": email,
            "password": password,
        })

        message = "\n".join((
            "codverts-connector-v1",
            "fixture-installation",
            "write-key",
            method,
            path,
            headers["X-Codverts-Timestamp"],
            headers["X-Codverts-Nonce"],
            hashlib.sha256(body).hexdigest(),
        ))

        self.assertEqual(
            headers["X-Codverts-Signature"],
            hmac.digest(
                bytes.fromhex(KEY),
                message.encode(),
                "sha256",
            ).hex(),
        )

        self.assertEqual(requests[1][0], "GET")
        self.assertEqual(
            requests[1][1],
            f"/connect/v1/operations/{operation}",
        )
        self.assertEqual(requests[1][3], b"")

        self.assertNotEqual(
            requests[0][2]["X-Codverts-Nonce"],
            requests[1][2]["X-Codverts-Nonce"],
        )

    def test_alternative_receipt_rejects_wrong_account(self):
        operation = uuid4()

        receipt = {
            "id": str(operation),
            "action": "set_alternative_admin_password",
            "account_id": "99",
            "email": "admin@example.test",
            "status": "password_changed",
        }

        with tls_peer(HOST, [(200, receipt, {})]) as (port, cert, requests):
            with route_test_socket(port, cert):
                with self.assertRaises(DiscoveryError):
                    reset_client().get_alternative_receipt(
                        operation, "42", "admin@example.test",
                    )

        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][0], "GET")

    def test_alternative_password_rejects_invalid_tls(self):
        for hostname, trust in (
            (HOST, False),
            ("other.example.test", True),
        ):
            with self.subTest(hostname=hostname, trust=trust):
                with tls_peer(hostname, []) as (port, cert, requests):
                    with route_test_socket(port, cert if trust else None):
                        with self.assertRaises(DiscoveryError):
                            reset_client().set_alternative_password(
                                uuid4(),
                                "42",
                                "admin@example.test",
                                "synthetic-fixture-password",
                            )

                self.assertEqual(requests, [])


class AlternativeLookupTransportTests(SimpleTestCase):
    def client_for_lookup(self):
        from .account_discovery import DiscoveryClient

        return DiscoveryClient(
            f"https://{HOST}/",
            "/connect",
            "fixture-installation",
            "read-key",
            KEY,
        )

    def health(self):
        return {
            "installation_id": "fixture-installation",
            "version": 1,
            "capabilities": [
                "discover_accounts",
                "admin_reset_eligibility",
                "lookup_alternative_admin_post",
                "set_alternative_admin_password",
            ],
        }

    def test_signed_alternative_lookup_over_tls(self):
        result = {
            "status": "found",
            "account": {
                "id": "42",
                "email": "admin@example.test",
            },
        }

        exchanges = [
            (200, self.health(), {}),
            (200, result, {}),
        ]

        with tls_peer(HOST, exchanges) as (port, cert, requests):
            with route_test_socket(port, cert) as connected:
                self.assertEqual(
                    self.client_for_lookup().lookup_alternative_account(
                        " ADMIN@EXAMPLE.TEST ",
                    ),
                    result,
                )

                self.assertEqual(
                    connected, [(VALIDATED_ADDRESS, 443)] * 2,
                )

        self.assertEqual(len(requests), 2)

        method, path, headers, body = requests[1]

        self.assertEqual(method, "POST")
        self.assertEqual(
            path, "/connect/v1/accounts/alternative-lookup",
        )
        self.assertEqual(headers["Host"], HOST)
        self.assertEqual(headers["X-Codverts-Key"], "read-key")

        self.assertEqual(
            json.loads(body),
            {"email": "admin@example.test"},
        )

        message = "\n".join((
            "codverts-connector-v1",
            "fixture-installation",
            "read-key",
            method,
            path,
            headers["X-Codverts-Timestamp"],
            headers["X-Codverts-Nonce"],
            hashlib.sha256(body).hexdigest(),
        ))

        self.assertEqual(
            headers["X-Codverts-Signature"],
            hmac.digest(
                bytes.fromhex(KEY),
                message.encode(),
                "sha256",
            ).hex(),
        )

        self.assertNotEqual(
            requests[0][2]["X-Codverts-Nonce"],
            requests[1][2]["X-Codverts-Nonce"],
        )

    def test_missing_rotation_capability_blocks_lookup(self):
        health = self.health()
        health["capabilities"].remove(
            "set_alternative_admin_password",
        )

        with tls_peer(HOST, [(200, health, {})]) as (port, cert, requests):
            with route_test_socket(port, cert):
                self.assertEqual(
                    self.client_for_lookup().lookup_alternative_account(
                        "admin@example.test",
                    ),
                    {"status": "unsupported"},
                )

        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][0], "GET")
        self.assertEqual(requests[0][3], b"")

    def test_wrong_installation_blocks_lookup(self):
        health = self.health()
        health["installation_id"] = "wrong-installation"

        with tls_peer(HOST, [(200, health, {})]) as (port, cert, requests):
            with route_test_socket(port, cert):
                with self.assertRaises(DiscoveryError):
                    self.client_for_lookup().lookup_alternative_account(
                        "admin@example.test",
                    )

        self.assertEqual(len(requests), 1)

    def test_alternative_lookup_rejects_invalid_tls(self):
        for hostname, trust in (
            (HOST, False),
            ("other.example.test", True),
        ):
            with self.subTest(hostname=hostname, trust=trust):
                with tls_peer(hostname, []) as (port, cert, requests):
                    with route_test_socket(port, cert if trust else None):
                        with self.assertRaises(DiscoveryError):
                            self.client_for_lookup().lookup_alternative_account(
                                "admin@example.test",
                            )

                self.assertEqual(requests, [])

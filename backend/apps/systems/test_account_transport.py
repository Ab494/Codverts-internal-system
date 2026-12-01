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

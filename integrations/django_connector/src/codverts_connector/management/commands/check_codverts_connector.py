import django

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, DEFAULT_DB_ALIAS
from django.db.migrations.executor import MigrationExecutor
from django.urls import resolve, Resolver404

from ...validation import validate_configuration
from ...account_policy import validate_shared_admin


class Command(BaseCommand):
    help = "Check connector installation readiness without modifying data."

    def add_arguments(self, parser):
        parser.add_argument("--mount", default="/connect")
        parser.add_argument(
            "--allow-legacy",
            action="store_true",
            help="Permit an explicitly approved Django 4.1.5 legacy installation.",
        )
        parser.add_argument("--shared-admin", action="store_true",
                            help="Verify shared administrator policy.")
        parser.add_argument("--database", default=DEFAULT_DB_ALIAS)

    def handle(self, *args, **options):
        failures = []

        def report(label, passed):
            if passed:
                self.stdout.write(self.style.SUCCESS(f"[PASS] {label}"))
            else:
                self.stdout.write(self.style.ERROR(f"[FAIL] {label}"))
                failures.append(label)

        self.stdout.write("\nCodverts Connector - Installation Check\n")

        version = django.VERSION[:3]
        standard_supported = (5, 2) <= version[:2] < (7, 0)
        legacy_supported = (
            options["allow_legacy"]
            and version == (4, 1, 5)
            and django.VERSION[3] == "final"
        )

        report(
            f"Django {django.get_version()} supported",
            standard_supported or legacy_supported,
        )

        if legacy_supported:
            self.stdout.write(self.style.WARNING(
                "[WARNING] Django 4.1.5 is no longer security-supported. "
                "Use only for approved legacy deployments."
            ))

        report(
            "Connector application installed",
            apps.is_installed("codverts_connector"),
        )

        errors = validate_configuration()
        report("Connector configuration valid", not errors)

        for error in errors:
            self.stdout.write(f"       {error}")

        mount = options["mount"].rstrip("/")

        try:
            match = resolve(f"{mount}/v1/health")
            route_valid = match.url_name == "codverts-connector-health"
        except Resolver404:
            route_valid = False

        report("Connector health URL configured", route_valid)

        try:
            connection = connections[options["database"]]
            executor = MigrationExecutor(connection)

            targets = executor.loader.graph.leaf_nodes(
                "codverts_connector"
            )

            migrations_ready = bool(targets) and not executor.migration_plan(
                targets
            )
        except Exception:
            migrations_ready = False

        report("Connector database migrations applied", migrations_ready)

        if options["shared_admin"]:
            if not failures:
                policy_errors = validate_shared_admin()
                report("Shared administrator policy valid", not policy_errors)
                for error in policy_errors:
                    self.stdout.write(f"       {error}")
            else:
                self.stdout.write("[SKIP] Shared administrator policy")

        if failures:
            raise CommandError(
                f"Preflight failed: {len(failures)} check(s) require attention."
            )

        self.stdout.write(
            self.style.SUCCESS("\nLocal installation checks passed.")
        )

        if not options["shared_admin"]:
            self.stdout.write(
                "Shared administrator policy has not been verified."
            )

        self.stdout.write(
            "Remote connectivity and enrollment must still be verified."
        )

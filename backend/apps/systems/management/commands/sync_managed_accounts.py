import os

from django.core.management.base import BaseCommand, CommandError
from django.views.decorators.debug import sensitive_variables

from ...account_discovery import DiscoveryError, parse_origin
from ...account_enrollment import enroll_deployment
from ...account_reset_config import load_reset_deployment_config
from ...models import Deployment


class Command(BaseCommand):
    help = "Enroll or refresh an existing deployment through its verified HTTPS connector."

    def add_arguments(self, parser):
        parser.add_argument("deployment", type=int)
        parser.add_argument("--configured", action="store_true", help="Use the registered deployment configuration and its secret references.")
        parser.add_argument("--origin", help="Explicitly approved connector HTTPS origin.")
        parser.add_argument("--installation")
        parser.add_argument("--key-id")
        parser.add_argument("--mount")
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--check-only", action="store_true", help="Verify discovery without saving account records.")
        mode.add_argument("--validate-config", action="store_true", help="Check configured deployment inputs without contacting the connector.")
        parser.add_argument("--reset-key-id", help="Also require direct password reset support and verify the write credential.")

    def handle(self, *args, **options):
        if options["validate_config"] and not options["configured"]:
            raise CommandError("--validate-config requires --configured.")
        deployment = Deployment.objects.filter(pk=options["deployment"], status=Deployment.Status.ACTIVE).first()
        if deployment is None:
            raise CommandError("Choose an active deployment.")
        try:
            count = self.enroll(deployment, options)
        except DiscoveryError as error:
            raise CommandError(str(error)) from None
        if options["validate_config"]:
            self.stdout.write(self.style.SUCCESS("Enrollment configuration validated."))
        elif options["check_only"]:
            self.stdout.write(self.style.SUCCESS(f"Verified {count} account records. No enrollment changes saved."))
        else:
            self.stdout.write(self.style.SUCCESS(f"Verified {count} account records."))

    @sensitive_variables()
    def enroll(self, deployment, options):
        if options["configured"]:
            if any(options[field] is not None for field in ("origin", "installation", "key_id", "mount", "reset_key_id")):
                raise DiscoveryError("Use --configured without manual connector options.")
            targets = load_reset_deployment_config()
            target = (targets or {}).get(deployment.pk)
            if target is None or target.discovery_secret_env is None:
                raise DiscoveryError("Configure this deployment and its discovery credential in the reset deployments file.")
            if target.scope.environment_url != deployment.environment_url:
                raise DiscoveryError("The configured origin differs from the deployment record.")
            return enroll_deployment(
                deployment, installation=target.scope.installation_id, key_id=target.discovery_key_id, mount=target.mount,
                secret=os.environ.get(target.discovery_secret_env, ""),
                reset_key_id=target.key_id, reset_secret=os.environ.get(target.secret_env),
                check_only=options["check_only"], validate_only=options["validate_config"],
            )

        if not all(options[field] for field in ("origin", "installation", "key_id")):
            raise DiscoveryError("Specify --configured or provide --origin, --installation, and --key-id.")
        if parse_origin(options["origin"]) != parse_origin(deployment.environment_url):
            raise DiscoveryError("The approved connector origin differs from the deployment record.")
        return enroll_deployment(
            deployment, installation=options["installation"], key_id=options["key_id"], mount=options["mount"] or "/connect",
            secret=os.environ.get("CODVERTS_DISCOVERY_SECRET", ""),
            reset_key_id=options["reset_key_id"], reset_secret=os.environ.get("CODVERTS_ENROLLMENT_RESET_SECRET"),
            check_only=options["check_only"],
        )

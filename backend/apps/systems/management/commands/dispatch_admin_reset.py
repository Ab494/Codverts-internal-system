import os
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from rest_framework.exceptions import ValidationError

from ...account_discovery import DiscoveryError, parse_origin
from ...account_management_models import AdminResetRequest, DeploymentAccountDiscoveryState
from ...account_reset_dispatch import ResetConnectorClient, dispatch_reset


class Command(BaseCommand):
    help = "Dispatch or reconcile an independently approved staging administrator reset."

    def add_arguments(self, parser):
        parser.add_argument("operation", type=UUID)
        parser.add_argument("--origin", required=True)
        parser.add_argument("--key-id", required=True)
        parser.add_argument("--mount", default="/connect")

    def handle(self, *args, **options):
        operation_id = options["operation"]
        try:
            reset = AdminResetRequest.objects.select_related("account__deployment").get(pk=operation_id)
            binding = DeploymentAccountDiscoveryState.objects.get(deployment=reset.account.deployment)
            if parse_origin(options["origin"]) != parse_origin(binding.environment_url):
                raise DiscoveryError("The approved origin does not match the verified deployment.")
            if os.environ.get("CODVERTS_RESET_STAGING_INSTALLATION") != binding.installation_id:
                raise DiscoveryError("This installation has not been configured for the staging pilot.")
            client = ResetConnectorClient(binding.environment_url, options["mount"], binding.installation_id,
                                          options["key_id"], os.environ.get("CODVERTS_RESET_STAGING_SECRET", ""))
            state = dispatch_reset(operation_id, client)
        except (AdminResetRequest.DoesNotExist, DeploymentAccountDiscoveryState.DoesNotExist):
            raise CommandError("No reset with a verified deployment exists for that ID.") from None
        except (DiscoveryError, ValidationError) as error:
            raise CommandError(str(error)) from None
        self.stdout.write(f"Reset operation state: {state}")

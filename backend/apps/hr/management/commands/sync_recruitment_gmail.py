import base64
import json
import os
from urllib.error import URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from rest_framework.exceptions import ValidationError

from apps.hr.recruitment_email import import_application

MAILBOX = "evans@codverts.co.ke"
LABEL = "Recruitment Pilot"
GMAIL_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
MAX_EMAIL_BYTES = 25 * 1024 * 1024


def request_json(request, limit=1024 * 1024):
    try:
        with urlopen(request, timeout=30) as response:
            payload = response.read(limit + 1)
        if len(payload) > limit:
            raise CommandError("Google returned a response larger than the pilot allows.")
        return json.loads(payload)
    except (URLError, TimeoutError, ValueError):
        raise CommandError("Google request failed. Check the Gmail API and OAuth configuration.") from None


def access_token():
    fields = {
        field: os.environ.get(f"RECRUITMENT_GMAIL_{field.upper()}")
        for field in ("client_id", "client_secret", "refresh_token")
    }
    if not all(fields.values()):
        raise CommandError("Set the recruitment Gmail OAuth client ID, client secret and refresh token.")
    fields["grant_type"] = "refresh_token"
    result = request_json(Request("https://oauth2.googleapis.com/token", data=urlencode(fields).encode()))
    if not result.get("access_token"):
        raise CommandError("Google did not return a Gmail access token.")
    return result["access_token"]


class Command(BaseCommand):
    help = "Preview or import job application emails with the Recruitment Pilot Gmail label."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write applications to the database.")

    def handle(self, *args, **options):
        token = access_token()

        def gmail(path, params=None, limit=1024 * 1024):
            query = f"?{urlencode(params)}" if params else ""
            return request_json(
                Request(f"{GMAIL_URL}/{path}{query}", headers={"Authorization": f"Bearer {token}"}),
                limit,
            )

        if gmail("profile").get("emailAddress", "").casefold() != MAILBOX:
            raise CommandError("The authorized Gmail account does not match the pilot mailbox.")
        label_id = next(
            (label["id"] for label in gmail("labels").get("labels", [])
             if label.get("type") == "user" and label.get("name") == LABEL),
            None,
        )
        if not label_id:
            raise CommandError(f"Create the {LABEL} label in the pilot Gmail account.")

        counts = dict(selected=0, imported=0, existing=0, skipped=0)
        params = {"labelIds": label_id, "maxResults": 100}
        while True:
            page = gmail("messages", params)
            for message in page.get("messages", []):
                counts["selected"] += 1
                if not options["apply"]:
                    continue
                path = f"messages/{quote(message['id'], safe='')}"
                metadata = gmail(path, {"format": "metadata", "fields": "labelIds,sizeEstimate"})
                if label_id not in metadata.get("labelIds", []) or metadata.get("sizeEstimate", 0) > MAX_EMAIL_BYTES:
                    counts["skipped"] += 1
                    continue
                result = gmail(path, {"format": "raw", "fields": "labelIds,raw"}, limit=36 * 1024 * 1024)
                if label_id not in result.get("labelIds", []):
                    counts["skipped"] += 1
                    continue
                encoded = result.get("raw", "")
                try:
                    raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
                    _, created = import_application(ContentFile(raw))
                except (ValidationError, ValueError):
                    counts["skipped"] += 1
                else:
                    counts["imported" if created else "existing"] += 1
            if not page.get("nextPageToken"):
                break
            params["pageToken"] = page["nextPageToken"]

        if options["apply"]:
            self.stdout.write(
                "Selected {selected}, imported {imported}, already imported {existing}, skipped {skipped}.".format(**counts)
            )
        else:
            self.stdout.write(f"Found {counts['selected']} labeled messages. Use --apply to import them.")

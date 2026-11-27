import hashlib
import re
from email import policy
from email.errors import MessageError
from email.parser import BytesParser
from email.utils import getaddresses

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.core.validators import validate_email
from django.db import transaction
from rest_framework.exceptions import ValidationError

from .document_storage import safe_download_name
from .models import Applicant, ApplicantAttachment, Vacancy


def parse_application(upload):
    if upload.size > 25 * 1024 * 1024:
        raise ValidationError({"file": "Choose an email file no larger than 25 MB."})
    raw = upload.read()
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw)
        addresses = getaddresses([str(value) for value in message.get_all("From", [])])
        if len(addresses) != 1:
            raise ValueError("Expected one sender")
        name, address = addresses[0]
        validate_email(address)
        if len(address) > 254:
            raise ValueError("Sender address too long")
        subject = clean_text(str(message.get("Subject", "")))
        message_id = str(message.get("Message-ID", "")).strip()
    except (DjangoValidationError, MessageError, ValueError):
        raise ValidationError({"file": "Choose a valid email file with one sender address."}) from None
    fingerprint = f"{address.casefold()}\n{message_id}".encode() if message_id else raw
    key = hashlib.sha256(fingerprint).hexdigest()
    references = {int(value) for value in re.findall(r"\bVAC-([0-9]{1,18})\b", subject, flags=re.IGNORECASE)}
    vacancy = Vacancy.objects.filter(pk=references.pop()).first() if len(references) == 1 else None
    body = message.get_body(preferencelist=("plain",))
    excerpt = ""
    if body is not None:
        payload = body.get_payload(decode=True)
        if payload:
            try:
                excerpt = payload.decode(body.get_content_charset() or "utf-8", errors="replace")
            except LookupError:
                excerpt = payload.decode("utf-8", errors="replace")

    application = {
        "name": (clean_text(name).strip() or address)[:150],
        "email": address,
        "vacancy": vacancy,
        "email_subject": subject[:255],
        "email_message": excerpt.replace("\x00", "").strip()[:4000],
    }
    return key, application, message


def clean_text(text):
    return re.sub(r"[\x00-\x1f\x7f]", " ", text).strip()


def import_application(upload):
    key, defaults, message = parse_application(upload)
    stored_files = []
    try:
        with transaction.atomic():
            applicant, created = Applicant.objects.get_or_create(email_import_key=key, defaults=defaults)
            if created:
                for part in message.walk():
                    if part.is_multipart() or not (part.get_filename() or part.get_content_disposition() == "attachment"):
                        continue
                    payload = part.get_payload(decode=True)
                    if not payload:
                        continue
                    name = safe_download_name(part.get_filename() or "attachment")
                    attachment = ApplicantAttachment(applicant=applicant, original_name=name)
                    attachment.file.save(name, ContentFile(payload), save=False)
                    stored_files.append(attachment.file)
                    attachment.save()
    except Exception:
        for file in stored_files:
            file.storage.delete(file.name)
        raise
    return applicant, created

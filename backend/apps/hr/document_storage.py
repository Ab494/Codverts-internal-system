import re
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class EmployeeDocumentStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(file_permissions_mode=0o600, directory_permissions_mode=0o700)

    @property
    def base_location(self):
        return self.location

    @property
    def location(self):
        root = Path(getattr(settings, "HR_DOCUMENT_ROOT", settings.BASE_DIR / ".private_media")).resolve()
        public = Path(settings.MEDIA_ROOT).resolve()
        if root.is_relative_to(public) or public.is_relative_to(root):
            raise ImproperlyConfigured("The HR document directory must be separate from public media.")
        return str(root)

    def url(self, name):
        raise ValueError("Employee documents are only served through the authenticated download API.")


def employee_document_path(instance, filename):
    return f"employee-documents/{uuid4().hex}"


def applicant_attachment_path(instance, filename):
    return f"recruitment-attachments/{uuid4().hex}"


def safe_download_name(name, fallback="document"):
    basename = name.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"[\x00-\x1f\x7f]", "", basename).strip()[:255] or fallback


def exit_document_path(instance, filename):
    return f"exit-documents/{uuid4().hex}"

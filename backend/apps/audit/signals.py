from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.accounts.models import Role, RolePermission
from apps.clients.models import Client
from apps.hr.models import EmployeePrivate, EmploymentRecord
from apps.organization.models import Assessment, Department, EmployeeProfile, Skill
from apps.sales.models import Quotation, SalesOrder
from apps.projects.models import Project, Phase
from apps.systems.models import Deployment, Module, System
from apps.finance.models import Invoice, Payment
from apps.meetings.models import Meeting

from .middleware import get_current_request, get_current_user
from .models import AuditLog

User = get_user_model()

SENSITIVE_FIELDS = {
    User: {"password"},
    EmployeeProfile: {"national_id", "date_of_birth", "emergency_contact_name", "emergency_contact_phone"},
    EmploymentRecord: {"note"},
    EmployeePrivate: {
        "national_id_enc", "national_id_last4", "national_id_hash",
        "kra_pin_enc", "kra_pin_last4", "kra_pin_hash",
        "nssf_number_enc", "nssf_number_last4",
        "sha_number_enc", "sha_number_last4",
        "bank_name", "bank_branch", "bank_account_name",
        "bank_account_number_enc", "bank_account_number_last4",
    },
}

TRACKED_MODELS = (
    User, Role, RolePermission, Department, EmployeeProfile, EmploymentRecord, EmployeePrivate,
    Skill, Assessment, Client, Quotation, SalesOrder, Project, Invoice, Payment, System,
    Module, Deployment, Phase, Meeting,
)


def _label(instance):
    return f"{instance._meta.app_label}.{instance._meta.object_name}"


def _get_actor():
    user = get_current_user()
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    return None


def _get_ip():
    request = get_current_request()
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR")


@receiver(pre_save)
def capture_pre_save_state(sender, instance, **kwargs):
    if sender not in TRACKED_MODELS or not instance.pk:
        return
    try:
        instance._audit_previous = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        instance._audit_previous = None


@receiver(post_save)
def log_save(sender, instance, created, **kwargs):
    if sender not in TRACKED_MODELS:
        return

    changes = None
    previous = getattr(instance, "_audit_previous", None)
    if previous is not None:
        changes = {}
        sensitive_fields = SENSITIVE_FIELDS.get(sender, ())
        for field in instance._meta.fields:
            name = field.name
            old_value = getattr(previous, name, None)
            new_value = getattr(instance, name, None)
            if old_value != new_value:
                if name in sensitive_fields:
                    changes[name] = {"old": "hidden", "new": "hidden"}
                else:
                    changes[name] = {"old": str(old_value), "new": str(new_value)}
        changes.pop("last_login", None)
        if not changes:
            return

    AuditLog.objects.create(
        actor=_get_actor(),
        action=AuditLog.Action.CREATE if created else AuditLog.Action.UPDATE,
        model_label=_label(instance),
        object_id=str(instance.pk),
        object_repr=str(instance)[:255],
        changes=changes,
        ip_address=_get_ip(),
    )


@receiver(post_delete)
def log_delete(sender, instance, **kwargs):
    if sender not in TRACKED_MODELS:
        return
    AuditLog.objects.create(
        actor=_get_actor(),
        action=AuditLog.Action.DELETE,
        model_label=_label(instance),
        object_id=str(instance.pk),
        object_repr=str(instance)[:255],
        ip_address=_get_ip(),
    )


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    AuditLog.objects.create(
        actor=user,
        action=AuditLog.Action.LOGIN,
        model_label=_label(user),
        object_id=str(user.pk),
        object_repr=str(user),
        ip_address=request.META.get("REMOTE_ADDR") if request else None,
    )


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    if user is None:
        return
    AuditLog.objects.create(
        actor=user,
        action=AuditLog.Action.LOGOUT,
        model_label=_label(user),
        object_id=str(user.pk),
        object_repr=str(user),
        ip_address=request.META.get("REMOTE_ADDR") if request else None,
    )


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request=None, **kwargs):
    AuditLog.objects.create(
        actor=None,
        action=AuditLog.Action.LOGIN_FAILED,
        model_label=_label(User),
        object_repr=credentials.get("email", "unknown"),
        ip_address=request.META.get("REMOTE_ADDR") if request else None,
    )

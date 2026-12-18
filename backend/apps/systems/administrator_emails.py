from django.db import IntegrityError, transaction
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables

from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.audit.models import AuditLog

from .account_management import (
    PasswordConfirmation,
    confirm_password,
    has_full_account_access,
    operator_deployments,
)
from .account_management_models import ManagedAdministratorEmail


class AdministratorEmailSerializer(serializers.ModelSerializer):
    class Meta:
        model = ManagedAdministratorEmail
        fields = [
            "id", "email", "label", "is_active", "is_default",
            "created_by", "created_at", "updated_at",
        ]
        read_only_fields = fields


class AdministratorEmailInput(PasswordConfirmation):
    email = serializers.EmailField(max_length=254)
    label = serializers.CharField(
        max_length=100, required=False, allow_blank=True,
    )
    is_active = serializers.BooleanField(required=False)

    def validate_email(self, value):
        return value.strip().lower()


def require_administrator(user):
    from .account_permissions import require_account_permission

    require_account_permission(user, "manage_emails")
    if not has_full_account_access(user):
        raise PermissionDenied(
            "Only platform administrators can manage administrator emails."
        )


def email_snapshot(entry):
    return {
        "email": entry.email,
        "label": entry.label,
        "is_active": entry.is_active,
        "is_default": entry.is_default,
    }


def audit_email(actor, entry, before=None):
    after = email_snapshot(entry)
    changes = {
        field: {
            "old": before.get(field) if before else None,
            "new": value,
        }
        for field, value in after.items()
        if before is None or before.get(field) != value
    }

    if changes:
        AuditLog.objects.create(
            actor=actor,
            action=(
                AuditLog.Action.CREATE
                if before is None
                else AuditLog.Action.UPDATE
            ),
            model_label="systems.ManagedAdministratorEmail",
            object_id=str(entry.pk),
            object_repr=entry.email,
            changes=changes,
        )


@method_decorator(never_cache, name="dispatch")
class AdministratorEmailViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = AdministratorEmailSerializer
    lookup_value_regex = r"[0-9]+"

    def get_queryset(self):
        user = self.request.user
        from .account_permissions import require_account_permission

        require_account_permission(user, "access")
        queryset = ManagedAdministratorEmail.objects.all()

        if has_full_account_access(user):
            return queryset

        if not operator_deployments(user).exists():
            raise PermissionDenied(
                "You do not have access to administrator emails."
            )

        return queryset.filter(is_active=True)

    def list(self, request):
        return Response(
            self.get_serializer(self.get_queryset(), many=True).data
        )

    @sensitive_variables()
    def create(self, request):
        require_administrator(request.user)

        serializer = AdministratorEmailInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)

        confirm_password(
            request.user, values.pop("current_password")
        )

        try:
            with transaction.atomic():
                entry = ManagedAdministratorEmail.objects.create(
                    created_by=request.user,
                    **values,
                )
                audit_email(request.user, entry)
        except IntegrityError as error:
            constraint = getattr(
                getattr(error.__cause__, "diag", None),
                "constraint_name",
                None,
            )
            if constraint != "systems_unique_admin_email":
                raise

            raise ValidationError({
                "email": "This administrator email already exists."
            }) from None

        return Response(
            self.get_serializer(entry).data,
            status=status.HTTP_201_CREATED,
        )

    @sensitive_variables()
    def partial_update(self, request, pk=None):
        require_administrator(request.user)

        serializer = AdministratorEmailInput(
            data=request.data, partial=True,
        )
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)

        if "current_password" not in values:
            raise ValidationError({
                "current_password": "Confirm your Ops password."
            })

        confirm_password(
            request.user, values.pop("current_password")
        )

        try:
            with transaction.atomic():
                entry = self.get_object_locked(pk)
                before = email_snapshot(entry)

                if entry.is_default and values.get("is_active") is False:
                    raise ValidationError({
                        "is_active": (
                            "Set another default administrator "
                            "before deactivating this email."
                        )
                    })

                for field, value in values.items():
                    setattr(entry, field, value)

                if before != email_snapshot(entry):
                    entry.save()
                    audit_email(request.user, entry, before)

        except IntegrityError as error:
            constraint = getattr(
                getattr(error.__cause__, "diag", None),
                "constraint_name",
                None,
            )
            if constraint != "systems_unique_admin_email":
                raise

            raise ValidationError({
                "email": "This administrator email already exists."
            }) from None

        return Response(self.get_serializer(entry).data)

    def get_object_locked(self, pk):
        from django.shortcuts import get_object_or_404

        return get_object_or_404(
            ManagedAdministratorEmail.objects.select_for_update(),
            pk=pk,
        )

    @action(detail=True, methods=["post"], url_path="set-default")
    @sensitive_variables()
    def set_default(self, request, pk=None):
        require_administrator(request.user)

        serializer = PasswordConfirmation(data=request.data)
        serializer.is_valid(raise_exception=True)

        confirm_password(
            request.user,
            serializer.validated_data["current_password"],
        )

        try:
            with transaction.atomic():
                entries = list(
                    ManagedAdministratorEmail.objects
                    .select_for_update()
                    .order_by("pk")
                )

                target = next(
                    (entry for entry in entries if str(entry.pk) == pk),
                    None,
                )

                if target is None:
                    from rest_framework.exceptions import NotFound
                    raise NotFound("Administrator email not found.")

                if not target.is_active:
                    raise ValidationError(
                        "An inactive email cannot be the default."
                    )

                for entry in entries:
                    if entry.is_default and entry.pk != target.pk:
                        before = email_snapshot(entry)
                        entry.is_default = False
                        entry.save(update_fields=[
                            "is_default", "updated_at",
                        ])
                        audit_email(request.user, entry, before)

                if not target.is_default:
                    before = email_snapshot(target)
                    target.is_default = True
                    target.save(update_fields=[
                        "is_default", "updated_at",
                    ])
                    audit_email(request.user, target, before)

        except IntegrityError:
            raise ValidationError(
                "The default email changed concurrently. Please retry."
            ) from None

        return Response(self.get_serializer(target).data)

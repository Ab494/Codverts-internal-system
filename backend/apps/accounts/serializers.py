from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from django.db import transaction

from apps.audit.models import AuditLog

from .catalogue import all_codes
from .models import Role, RolePermission

User = get_user_model()


class RoleBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "name", "slug"]


class RoleSerializer(serializers.ModelSerializer):
    user_count = serializers.IntegerField(read_only=True)
    permissions = serializers.SerializerMethodField()
    permission_codes = serializers.ListField(
        child=serializers.ChoiceField(choices=all_codes()), write_only=True, required=False
    )

    class Meta:
        model = Role
        fields = [
            "id", "name", "slug", "description", "is_system", "user_count",
            "permissions", "permission_codes",
        ]
        read_only_fields = ["slug", "is_system", "user_count"]

    def get_permissions(self, obj):
        return sorted(g.code for g in obj.grants.all())

    def validate_name(self, value):
        if self.instance is not None and self.instance.is_system and value != self.instance.name:
            raise serializers.ValidationError("The name of a system role cannot be changed.")
        return value

    def _apply(self, role, codes):
        request = self.context["request"]
        codes = set(codes)
        current = set(role.grants.values_list("code", flat=True))
        added, removed = codes - current, current - codes
        if not request.user.is_superuser and any(
            code.startswith("account_management.")
            for code in added | removed
        ):
            raise serializers.ValidationError({
                "permission_codes": "Only superusers can change Account Management permissions."
            })
        if removed:
            role.grants.filter(code__in=removed).delete()
        RolePermission.objects.bulk_create([RolePermission(role=role, code=c) for c in added])
        if added or removed:
            AuditLog.objects.create(
                actor=request.user,
                action=AuditLog.Action.UPDATE,
                model_label="accounts.Role",
                object_id=str(role.pk),
                object_repr=str(role)[:255],
                changes={"permissions": {"added": sorted(added), "removed": sorted(removed)}},
                ip_address=request.META.get("REMOTE_ADDR"),
            )

    @transaction.atomic
    def create(self, validated_data):
        codes = validated_data.pop("permission_codes", None)
        role = super().create(validated_data)
        if codes:
            self._apply(role, codes)
        return role

    @transaction.atomic
    def update(self, instance, validated_data):
        codes = validated_data.pop("permission_codes", None)
        role = super().update(instance, validated_data)
        if codes is not None:
            self._apply(role, codes)
        return role


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)
    roles = RoleBriefSerializer(many=True, read_only=True)
    role_ids = serializers.PrimaryKeyRelatedField(
        queryset=Role.objects.all(), many=True, required=False, write_only=True, source="roles"
    )

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "phone",
            "is_active",
            "is_superuser",
            "roles",
            "role_ids",
            "password",
            "date_joined",
            "last_login",
        ]
        read_only_fields = ["id", "is_superuser", "date_joined", "last_login"]

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def validate_role_ids(self, roles):
        request = self.context.get("request")
        if request and not request.user.is_superuser:
            if any(role.slug == "super-admin" for role in roles):
                raise serializers.ValidationError(
                    "Only a superuser can assign the Super Admin role."
                )
        if request and not request.user.is_superuser:
            protected_roles = RolePermission.objects.filter(
                role__in=roles,
                code__startswith="account_management.",
            ).exists()

            existing_protected = (
                self.instance is not None
                and RolePermission.objects.filter(
                    role__users=self.instance,
                    code__startswith="account_management.",
                ).exists()
            )

            if protected_roles or existing_protected:
                raise serializers.ValidationError(
                    "Only superusers can assign or change Account Management roles."
                )

        return roles

    def validate_is_active(self, value):
        request = self.context.get("request")
        if (
            self.instance is not None
            and request
            and self.instance.pk == request.user.pk
            and value is False
        ):
            raise serializers.ValidationError("You cannot deactivate your own account.")
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        if (
            self.instance is not None
            and request
            and not request.user.is_superuser
            and (
                self.instance.roles.filter(
                    slug__in=["administrator", "super-admin"]
                ).exists()
                or RolePermission.objects.filter(
                    role__users=self.instance,
                    code__startswith="account_management.",
                ).exists()
            )
        ):
            raise serializers.ValidationError(
                "Only superusers can modify privileged accounts."
            )

        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError({"password": "A password is required."})
        return attrs

    def create(self, validated_data):
        roles = validated_data.pop("roles", [])
        password = validated_data.pop("password")
        user = User.objects.create_user(password=password, **validated_data)
        user.roles.set(roles)
        return user

    def update(self, instance, validated_data):
        roles = validated_data.pop("roles", None)
        password = validated_data.pop("password", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        if roles is not None:
            instance.roles.set(roles)
        return instance
import re

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, viewsets
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.audit.models import AuditLog
from apps.organization.models import EmployeeProfile

from .models import NextOfKin, SensitiveAccessLog


class KinPermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return (
            user.is_active and has_code(user, "people.view_records")
            and has_code(user, "people.view_next_of_kin")
            and (request.method in SAFE_METHODS or has_code(user, "people.manage_next_of_kin"))
        )


class KinSerializer(serializers.ModelSerializer):
    class Meta:
        model = NextOfKin
        fields = ("id", "full_name", "relationship", "phone", "alternative_phone", "email", "address", "is_primary")

    def to_internal_value(self, data):
        if not isinstance(data, dict) or not data or set(data) - (set(self.fields) - {"id"}):
            raise serializers.ValidationError({"detail": "Provide only next of kin fields."})
        for key, value in data.items():
            if not isinstance(value, bool if key == "is_primary" else str):
                raise serializers.ValidationError({key: "Invalid field type."})
        return super().to_internal_value(data)

    def validate(self, attrs):
        for key in ("phone", "alternative_phone"):
            value = attrs.get(key)
            if value and (not re.fullmatch(r"\+?[0-9 ()-]+", value) or not re.search(r"[0-9]", value)):
                raise serializers.ValidationError({key: "Enter a valid phone number."})
        return attrs


def audit(request, contact, action):
    AuditLog.objects.create(
        actor=request.user, action=action, model_label=contact._meta.label,
        object_id=str(contact.pk), ip_address=request.META.get("REMOTE_ADDR") or None,
    )


@method_decorator(never_cache, name="dispatch")
class KinViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, KinPermission]
    serializer_class = KinSerializer
    parser_classes = [JSONParser]
    queryset = NextOfKin.objects.none()
    lookup_value_regex = "[0-9]+"
    filter_backends = []
    pagination_class = None

    def list(self, request, employee_id):
        employee = get_object_or_404(EmployeeProfile, pk=employee_id)
        data = self.get_serializer(employee.next_of_kin.all(), many=True).data
        SensitiveAccessLog.objects.create(
            employee=employee, user=request.user, kind="next_of_kin",
            ip_address=request.META.get("REMOTE_ADDR") or None,
        )
        return Response(data)

    @extend_schema(responses={201: None})
    def create(self, request, employee_id):
        return self._save(request, employee_id)

    @extend_schema(responses={204: None})
    def partial_update(self, request, employee_id, pk):
        return self._save(request, employee_id, pk)

    @transaction.atomic
    def _save(self, request, employee_id, pk=None):
        # Lock the parent even for the first contact, when no child row exists.
        employee = get_object_or_404(EmployeeProfile.objects.select_for_update(), pk=employee_id)
        contacts = employee.next_of_kin.all()
        current = get_object_or_404(contacts, pk=pk) if pk else None
        serializer = self.get_serializer(current, data=request.data, partial=bool(pk))
        serializer.is_valid(raise_exception=True)
        primary = contacts.filter(is_primary=True).first()
        make_primary = serializer.validated_data.get("is_primary", False)
        if current and current.is_primary and not serializer.validated_data.get("is_primary", True):
            raise serializers.ValidationError({"detail": "Choose another primary contact first."})
        if make_primary and primary and primary != current:
            primary.is_primary = False
            primary.save(update_fields=["is_primary"])
            audit(request, primary, AuditLog.Action.UPDATE)
        contact = serializer.save(employee=employee, is_primary=not primary or make_primary or primary == current)
        audit(request, contact, AuditLog.Action.UPDATE if pk else AuditLog.Action.CREATE)
        return Response(status=204 if pk else 201)

    @transaction.atomic
    def destroy(self, request, employee_id, pk):
        employee = get_object_or_404(EmployeeProfile.objects.select_for_update(), pk=employee_id)
        contact = get_object_or_404(employee.next_of_kin.all(), pk=pk)
        if contact.is_primary and employee.next_of_kin.exclude(pk=pk).exists():
            raise serializers.ValidationError({"detail": "Choose another primary contact first."})
        audit(request, contact, AuditLog.Action.DELETE)
        contact.delete()
        return Response(status=204)

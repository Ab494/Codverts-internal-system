import re

from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .models import SensitiveAccessLog


class PersonalDetailsPermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user.is_active or not has_code(user, "people.view_records"):
            return False
        if request.method == "PATCH":
            return has_code(user, "people.manage_personal_details")
        return has_code(user, "people.view_personal_details")


class PersonalDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeProfile
        fields = ("date_of_birth", "emergency_contact_name", "emergency_contact_phone")

    def to_internal_value(self, data):
        if not isinstance(data, dict) or not data or set(data) - set(self.fields):
            raise serializers.ValidationError({"detail": "Provide only personal detail fields."})
        for field in ("emergency_contact_name", "emergency_contact_phone"):
            if field in data and not isinstance(data[field], str):
                raise serializers.ValidationError({field: "Enter text or leave this field blank."})
        return super().to_internal_value(data)

    def validate_date_of_birth(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError("Choose today or an earlier date.")
        return value

    def validate_emergency_contact_phone(self, value):
        if value and (not re.fullmatch(r"\+?[0-9 ()-]+", value) or not any(c.isdigit() for c in value)):
            raise serializers.ValidationError("Enter a phone number, including the country code if needed.")
        return value

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*validated_data, "updated_at"])
        return instance


@method_decorator(never_cache, name="dispatch")
class PersonalDetailsView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated, PersonalDetailsPermission]
    parser_classes = [JSONParser]
    serializer_class = PersonalDetailsSerializer
    queryset = EmployeeProfile.objects.all()
    filter_backends = []

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method == "PATCH":
            return queryset.select_for_update()
        return queryset

    def get(self, request, pk):
        profile = self.get_object()
        data = self.get_serializer(profile).data
        SensitiveAccessLog.objects.create(
            user=request.user, employee=profile, kind="personal_details",
            ip_address=request.META.get("REMOTE_ADDR") or None,
        )
        return Response(data)

    @extend_schema(responses={204: None})
    @transaction.atomic
    def patch(self, request, pk):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(status=status.HTTP_204_NO_CONTENT)

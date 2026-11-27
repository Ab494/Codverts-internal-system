from rest_framework import serializers

from apps.organization.serializers import TeamMemberSerializer

from .models import EmploymentRecord, SECRET_FIELDS


class PeopleProfileSerializer(TeamMemberSerializer):
    class Meta(TeamMemberSerializer.Meta):
        fields = TeamMemberSerializer.Meta.fields + ["date_ended"]
        read_only_fields = fields


class EmploymentHistorySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    position_title = serializers.CharField(source="position.title", read_only=True, default="")
    supervisor_name = serializers.CharField(source="supervisor.full_name", read_only=True, default="")

    class Meta:
        model = EmploymentRecord
        fields = [
            "id", "effective_from", "department", "department_name", "position", "position_title",
            "supervisor", "supervisor_name", "employment_type", "status", "reason",
        ]
        read_only_fields = fields


class RevealIdentifierSerializer(serializers.Serializer):
    field = serializers.ChoiceField(
        choices=SECRET_FIELDS, error_messages={"invalid_choice": "Select a supported identifier."}
    )


class RevealedIdentifierSerializer(RevealIdentifierSerializer):
    value = serializers.CharField()


class MaskedPrivateDetailsSerializer(serializers.Serializer):
    national_id = serializers.CharField()
    kra_pin = serializers.CharField()
    nssf_number = serializers.CharField()
    sha_number = serializers.CharField()
    bank_account_number = serializers.CharField()

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.views.decorators.debug import sensitive_variables
from rest_framework import serializers

from apps.accounts.models import User
from apps.organization.models import Department, EmployeeProfile
from apps.organization.serializers import TeamMemberSerializer

from .models import EmploymentRecord, Position, SECRET_FIELDS
from .services import hire_employee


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


def unassigned_accounts():
    return User.objects.filter(is_active=True, employee_profile__isnull=True)


def supervisor_accounts():
    return User.objects.filter(is_active=True, employee_profile__isnull=False).exclude(
        employee_profile__employment_status=EmployeeProfile.EmploymentStatus.TERMINATED
    )


class HireAccountSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100)
    password = serializers.CharField(max_length=128, write_only=True, trim_whitespace=False)

    @sensitive_variables()
    def validate(self, attrs):
        user = User(email=attrs["email"], first_name=attrs["first_name"], last_name=attrs["last_name"])
        try:
            validate_password(attrs["password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from None
        return attrs


class HirePrivateDetailsSerializer(serializers.Serializer):
    national_id = serializers.CharField(max_length=30, required=False, allow_blank=True)
    kra_pin = serializers.CharField(max_length=40, required=False, allow_blank=True)
    nssf_number = serializers.CharField(max_length=40, required=False, allow_blank=True)
    sha_number = serializers.CharField(max_length=40, required=False, allow_blank=True)
    bank_account_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    bank_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    bank_branch = serializers.CharField(max_length=100, required=False, allow_blank=True)
    bank_account_name = serializers.CharField(max_length=150, required=False, allow_blank=True)


class HireEmployeeSerializer(serializers.Serializer):
    existing_user = serializers.PrimaryKeyRelatedField(queryset=unassigned_accounts(), required=False)
    new_account = HireAccountSerializer(required=False, write_only=True)
    employee_id = serializers.CharField(max_length=20)
    date_hired = serializers.DateField()
    employment_type = serializers.ChoiceField(choices=EmployeeProfile.EmploymentType.choices)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.all(), required=False, allow_null=True)
    position = serializers.PrimaryKeyRelatedField(queryset=Position.objects.filter(is_active=True), required=False)
    position_title = serializers.CharField(max_length=120, required=False)
    supervisor = serializers.PrimaryKeyRelatedField(queryset=supervisor_accounts(), required=False, allow_null=True)
    private_details = HirePrivateDetailsSerializer(required=False, write_only=True)

    @sensitive_variables()
    def validate(self, attrs):
        if ("existing_user" in attrs) == ("new_account" in attrs):
            raise serializers.ValidationError("Choose an existing account or create a new one.")
        if ("position" in attrs) == ("position_title" in attrs):
            raise serializers.ValidationError("Choose an existing position or enter a new job title.")
        details = attrs.get("private_details", {})
        attrs["private_details"] = {key: value for key, value in details.items() if value}
        return attrs

    @sensitive_variables()
    def create(self, validated_data):
        return hire_employee(actor=self.context["request"].user, **validated_data)


class HireAccountOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "full_name", "email"]


class HireDepartmentOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name"]


class HirePositionOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Position
        fields = ["id", "title", "department"]


class DirectoryOptionsSerializer(serializers.Serializer):
    departments = HireDepartmentOptionSerializer(many=True)
    statuses = serializers.DictField(child=serializers.CharField())


class HireOptionsSerializer(serializers.Serializer):
    accounts = HireAccountOptionSerializer(many=True)
    supervisors = HireAccountOptionSerializer(many=True)
    departments = HireDepartmentOptionSerializer(many=True)
    positions = HirePositionOptionSerializer(many=True)

from django.db import transaction
from rest_framework import serializers

from apps.accounts.permissions import can_read_module
from apps.audit.models import AuditLog
from apps.projects.models import Project, ProjectMember

from .access import can_see_private
from .models import Assessment, Department, EmployeeProfile, Skill


class DepartmentSerializer(serializers.ModelSerializer):
    head_name = serializers.CharField(source="head.full_name", read_only=True, default="")
    employee_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Department
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "head",
            "head_name",
            "employee_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "created_at", "updated_at"]


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ["id", "name"]
        read_only_fields = ["id"]


class AssessmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    assessed_by_name = serializers.CharField(
        source="assessed_by.full_name", read_only=True, default=""
    )

    class Meta:
        model = Assessment
        fields = [
            "id",
            "employee",
            "employee_name",
            "title",
            "assessment_type",
            "score",
            "notes",
            "assessed_by",
            "assessed_by_name",
            "assessed_on",
            "created_at",
        ]
        read_only_fields = ["id", "assessed_by", "created_at"]

    def validate_employee(self, employee):
        request = self.context["request"]
        if self.instance is not None and employee != self.instance.employee:
            raise serializers.ValidationError("The employee cannot be changed.")
        if not can_see_private(request.user, employee):
            raise serializers.ValidationError("You can only assess people you supervise.")
        return employee


class EmployeeProfileSerializer(serializers.ModelSerializer):
    """HR view of a profile with a masked national ID."""

    national_id = serializers.SerializerMethodField()
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    user_email = serializers.CharField(source="user.email", read_only=True)
    department_name = serializers.CharField(
        source="department.name", read_only=True, default=""
    )
    supervisor_name = serializers.CharField(
        source="supervisor.full_name", read_only=True, default=""
    )
    skills = SkillSerializer(many=True, read_only=True)
    skill_ids = serializers.PrimaryKeyRelatedField(
        queryset=Skill.objects.all(),
        many=True,
        required=False,
        write_only=True,
        source="skills",
    )

    class Meta:
        model = EmployeeProfile
        fields = [
            "id",
            "user",
            "user_name",
            "user_email",
            "employee_id",
            "department",
            "department_name",
            "job_title",
            "supervisor",
            "supervisor_name",
            "employment_type",
            "employment_status",
            "date_hired",
            "date_ended",
            "national_id",
            "github_url",
            "specialization",
            "skills",
            "skill_ids",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    @transaction.atomic
    def update(self, instance, validated_data):
        # HR locks the same profile before appending a dated employment record.
        # Reload here so a stale Team form cannot undo a concurrent HR update.
        current = EmployeeProfile.objects.select_for_update().get(pk=instance.pk)
        if current.employment_records.exists():
            protected = (
                "department", "supervisor", "job_title", "employment_type",
                "employment_status", "date_hired", "date_ended",
            )
            errors = {}
            for field in protected:
                if field not in validated_data:
                    continue
                value = validated_data.pop(field)
                if field in ("department", "supervisor"):
                    changed = getattr(value, "pk", None) != getattr(current, field + "_id")
                else:
                    changed = value != getattr(current, field)
                if changed:
                    errors[field] = "HR manages this field. Refresh the profile or contact HR."
            if errors:
                raise serializers.ValidationError(errors)
        return super().update(current, validated_data)

    def get_national_id(self, profile) -> str:
        private = getattr(profile, "private", None)
        return private.masked("national_id") if private else ""

    def validate_user(self, user):
        if self.instance is not None and user != self.instance.user:
            raise serializers.ValidationError("The user cannot be changed.")
        return user

    def validate(self, attrs):
        if "national_id" in self.initial_data:
            raise serializers.ValidationError({"national_id": "This field is read-only here."})
        user = attrs.get("user", getattr(self.instance, "user", None))
        supervisor = attrs.get("supervisor", getattr(self.instance, "supervisor", None))
        if user and supervisor and user.pk == supervisor.pk:
            raise serializers.ValidationError(
                {"supervisor": "A person cannot supervise themselves."}
            )
        return attrs


class TeamMemberSerializer(serializers.ModelSerializer):
    """Directory view visible to all staff. No confidential fields."""

    full_name = serializers.CharField(source="user.full_name", read_only=True)
    email = serializers.CharField(source="user.email", read_only=True)
    phone = serializers.CharField(source="user.phone", read_only=True)
    department_name = serializers.CharField(
        source="department.name", read_only=True, default=""
    )
    supervisor_name = serializers.CharField(
        source="supervisor.full_name", read_only=True, default=""
    )
    skills = SkillSerializer(many=True, read_only=True)

    class Meta:
        model = EmployeeProfile
        fields = [
            "id",
            "user",
            "full_name",
            "email",
            "phone",
            "employee_id",
            "job_title",
            "department",
            "department_name",
            "supervisor",
            "supervisor_name",
            "specialization",
            "github_url",
            "skills",
            "employment_type",
            "employment_status",
            "date_hired",
        ]
        read_only_fields = fields


class TeamMemberDetailSerializer(TeamMemberSerializer):
    can_view_private = serializers.SerializerMethodField()
    projects = serializers.SerializerMethodField()
    assessments = serializers.SerializerMethodField()
    recent_activity = serializers.SerializerMethodField()

    class Meta(TeamMemberSerializer.Meta):
        fields = TeamMemberSerializer.Meta.fields + [
            "can_view_private",
            "projects",
            "assessments",
            "recent_activity",
        ]
        read_only_fields = fields

    def _user(self):
        return self.context["request"].user

    def get_can_view_private(self, obj):
        return can_see_private(self._user(), obj)

    def get_projects(self, obj):
        if not can_read_module(self._user(), "projects"):
            return []
        rows = []
        seen = set()
        members = ProjectMember.objects.filter(user=obj.user).select_related("project")
        for m in members:
            seen.add(m.project_id)
            rows.append(
                {
                    "id": m.project_id,
                    "name": m.project.name,
                    "slug": m.project.slug,
                    "status": m.project.status,
                    "role": m.role,
                }
            )
        for project in Project.objects.filter(project_manager=obj.user).exclude(id__in=seen):
            rows.append(
                {
                    "id": project.id,
                    "name": project.name,
                    "slug": project.slug,
                    "status": project.status,
                    "role": "project_manager",
                }
            )
        return rows

    def get_assessments(self, obj):
        if not can_see_private(self._user(), obj):
            return []
        qs = obj.assessments.select_related("employee__user", "assessed_by")
        return AssessmentSerializer(qs, many=True, context=self.context).data

    def get_recent_activity(self, obj):
        if not can_see_private(self._user(), obj):
            return []
        logs = AuditLog.objects.filter(actor=obj.user).order_by("-created_at")[:10]
        return [
            {
                "id": log.id,
                "action": log.action,
                "model_label": log.model_label,
                "object_repr": log.object_repr,
                "created_at": log.created_at,
            }
            for log in logs
        ]

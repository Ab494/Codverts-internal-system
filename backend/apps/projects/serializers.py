from django.db import transaction
from rest_framework import serializers

from apps.organization.models import Skill
from apps.sales.models import SalesOrder

from .models import Project, ProjectActivity, ProjectDocument, ProjectMember


class ProjectMemberSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = ProjectMember
        fields = ["id", "project", "user", "user_name", "role", "joined_at"]
        read_only_fields = ["id", "joined_at"]


class ProjectDocumentSerializer(serializers.ModelSerializer):
    uploaded_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = ProjectDocument
        fields = ["id", "project", "title", "file", "uploaded_by", "uploaded_at"]
        read_only_fields = ["id", "uploaded_by", "uploaded_at"]


class ProjectActivitySerializer(serializers.ModelSerializer):
    logged_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = ProjectActivity
        fields = [
            "id",
            "project",
            "activity_type",
            "summary",
            "details",
            "logged_by",
            "occurred_at",
            "created_at",
        ]
        read_only_fields = ["id", "logged_by", "created_at"]


class ProjectListSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    system_name = serializers.CharField(source="system.name", read_only=True, default="")
    project_manager_name = serializers.CharField(
        source="project_manager.full_name", read_only=True, default=""
    )

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "slug",
            "client",
            "client_name",
            "status",
            "priority",
            "project_manager",
            "project_manager_name",
            "system",
            "system_name",
            "deadline",
            "updated_at",
        ]


class ProjectDetailSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True)
    system_name = serializers.CharField(source="system.name", read_only=True, default="")
    project_manager_name = serializers.CharField(
        source="project_manager.full_name", read_only=True, default=""
    )
    sales_order_reference = serializers.CharField(
        source="sales_order.reference", read_only=True, default=""
    )
    project_members = ProjectMemberSerializer(many=True, read_only=True)
    technologies = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Skill.objects.all(), required=False
    )
    technology_names = serializers.SerializerMethodField()
    task_total = serializers.SerializerMethodField()
    task_done = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "slug",
            "client",
            "client_name",
            "sales_order",
            "sales_order_reference",
            "system",
            "system_name",
            "status",
            "priority",
            "description",
            "project_manager",
            "project_manager_name",
            "start_date",
            "deadline",
            "completed_at",
            "repository_url",
            "linear_project_url",
            "production_url",
            "requirements",
            "technologies",
            "technology_names",
            "project_members",
            "task_total",
            "task_done",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "created_by", "created_at", "updated_at"]

    def get_technology_names(self, obj):
        return [t.name for t in obj.technologies.all()]

    def _can_see_tasks(self):
        from apps.accounts.permissions import can_read_module

        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and can_read_module(user, "tasks"))

    def get_task_total(self, obj):
        return obj.tasks.count() if self._can_see_tasks() else None

    def get_task_done(self, obj):
        return obj.tasks.filter(status="done").count() if self._can_see_tasks() else None


class ProjectCreateFromSalesOrderSerializer(serializers.Serializer):
    sales_order = serializers.PrimaryKeyRelatedField(queryset=SalesOrder.objects.all())
    name = serializers.CharField(max_length=150)
    project_manager = serializers.IntegerField(required=False, allow_null=True)
    start_date = serializers.DateField(required=False, allow_null=True)
    deadline = serializers.DateField(required=False, allow_null=True)

    def validate_sales_order(self, value):
        if hasattr(value, "project"):
            raise serializers.ValidationError("This sales order already has a project.")
        return value

    def save(self, **kwargs):
        user = self.context["request"].user
        sales_order = self.validated_data["sales_order"]

        with transaction.atomic():
            project = Project.objects.create(
                name=self.validated_data["name"],
                client=sales_order.client,
                sales_order=sales_order,
                project_manager_id=self.validated_data.get("project_manager"),
                start_date=self.validated_data.get("start_date"),
                deadline=self.validated_data.get("deadline"),
                created_by=user,
            )
            sales_order.status = SalesOrder.Status.IN_PROGRESS
            sales_order.save(update_fields=["status", "updated_at"])

        return project
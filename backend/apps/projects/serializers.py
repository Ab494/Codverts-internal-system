from django.db import transaction
from rest_framework import serializers

from apps.organization.models import Skill
from apps.sales.models import SalesOrder
from apps.accounts.permissions import can_read_module, has_code
from apps.finance.models import Invoice
from apps.systems.models import System

from .models import Project, ProjectActivity, ProjectDocument, ProjectMember


def _can_write_systems(user):
    return has_code(user, "systems.edit")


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
    client_name = serializers.CharField(source="client.name", read_only=True, default="")
    system_name = serializers.CharField(source="system.name", read_only=True, default="")
    based_on_name = serializers.CharField(source="based_on.name", read_only=True, default="")
    module_count = serializers.IntegerField(source="modules.count", read_only=True)
    deployment_count = serializers.IntegerField(source="deployments.count", read_only=True)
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
            "kind",
            "based_on",
            "based_on_name",
            "module_count",
            "deployment_count",
            "deadline",
            "updated_at",
        ]


class ProjectDetailSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.name", read_only=True, default="")
    system_name = serializers.CharField(source="system.name", read_only=True, default="")
    based_on_name = serializers.CharField(source="based_on.name", read_only=True, default="")
    module_count = serializers.IntegerField(source="modules.count", read_only=True)
    deployment_count = serializers.IntegerField(source="deployments.count", read_only=True)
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
    new_system_name = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=150)
    new_system_kind = serializers.ChoiceField(
        choices=System.Kind.choices, write_only=True, required=False, default=System.Kind.CUSTOM
    )
    invoice = serializers.PrimaryKeyRelatedField(
        queryset=Invoice.objects.all(), write_only=True, required=False, allow_null=True
    )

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
            "kind",
            "based_on",
            "based_on_name",
            "module_count",
            "deployment_count",
            "new_system_name",
            "new_system_kind",
            "invoice",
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

    def validate(self, attrs):
        inst = self.instance
        kind = attrs.get("kind", inst.kind if inst else "custom")
        client = attrs.get("client", inst.client if inst else None)
        if kind == "custom" and client is None:
            raise serializers.ValidationError({"client": "A custom system needs a client."})
        based_on = attrs.get("based_on")
        if inst and based_on and based_on.pk == inst.pk:
            raise serializers.ValidationError({"based_on": "A system cannot be based on itself."})
        name = (attrs.get("new_system_name") or "").strip()
        if name:
            if attrs.get("system"):
                raise serializers.ValidationError(
                    {"new_system_name": "Choose an existing system or create a new one, not both."}
                )
            request = self.context.get("request")
            user = getattr(request, "user", None)
            if not user or not _can_write_systems(user):
                raise serializers.ValidationError(
                    {"new_system_name": "Your role cannot create systems."}
                )
            if System.objects.filter(name__iexact=name).exists():
                raise serializers.ValidationError(
                    {"new_system_name": "A system with this name already exists. Pick it from the list instead."}
                )
            attrs["new_system_name"] = name
        invoice = attrs.get("invoice")
        if invoice is not None:
            self._check_invoice(invoice, project=inst, client=client)
        return attrs

    def _apply_new_system(self, validated_data):
        name = validated_data.pop("new_system_name", "")
        kind = validated_data.pop("new_system_kind", System.Kind.CUSTOM)
        if name:
            validated_data["system"] = System.objects.create(name=name, kind=kind)

    def _check_invoice(self, invoice, project, client):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if not user or not can_read_module(user, "finance"):
            raise serializers.ValidationError({"invoice": "Your role cannot link invoices."})
        if invoice.status == Invoice.Status.CANCELLED:
            raise serializers.ValidationError({"invoice": "This invoice is cancelled."})
        if invoice.project_id and (project is None or invoice.project_id != project.pk):
            raise serializers.ValidationError(
                {"invoice": "This invoice is already linked to another system."}
            )
        if client is not None and invoice.client_id != client.pk:
            raise serializers.ValidationError({"invoice": "This invoice belongs to a different client."})

    def _link_invoice(self, project, invoice):
        """Runs inside the create/update transaction; the row lock stops two systems claiming one invoice."""
        if invoice is None:
            return
        locked = Invoice.objects.select_for_update().get(pk=invoice.pk)
        self._check_invoice(locked, project=project, client=project.client)
        if locked.project_id != project.pk:
            locked.project = project
            locked.save(update_fields=["project", "updated_at"])

    @transaction.atomic
    def create(self, validated_data):
        invoice = validated_data.pop("invoice", None)
        self._apply_new_system(validated_data)
        project = super().create(validated_data)
        self._link_invoice(project, invoice)
        return project

    @transaction.atomic
    def update(self, instance, validated_data):
        invoice = validated_data.pop("invoice", None)
        self._apply_new_system(validated_data)
        project = super().update(instance, validated_data)
        self._link_invoice(project, invoice)
        return project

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
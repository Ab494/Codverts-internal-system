from django.db.models import Count, Q, Sum
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, viewsets
from rest_framework.exceptions import ValidationError

from apps.accounts.permissions import ModuleRolePermission, can_read_module

from .models import Phase


class PhaseSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    task_total = serializers.SerializerMethodField()
    task_done = serializers.SerializerMethodField()

    class Meta:
        model = Phase
        fields = [
            "id", "project", "project_name", "name", "order", "status", "start_date", "end_date",
            "payment_percent", "task_total", "task_done", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def _can_see_tasks(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and can_read_module(user, "tasks"))

    def get_task_total(self, obj):
        if not self._can_see_tasks():
            return None
        n = getattr(obj, "task_count", None)
        return n if n is not None else obj.tasks.count()

    def get_task_done(self, obj):
        if not self._can_see_tasks():
            return None
        n = getattr(obj, "done_count", None)
        return n if n is not None else obj.tasks.filter(status="done").count()

    def validate(self, attrs):
        inst = self.instance
        if inst and "project" in attrs and attrs["project"] != inst.project:
            raise serializers.ValidationError({"project": "A phase cannot be moved to another project."})
        project = attrs.get("project") or (inst.project if inst else None)
        start = attrs.get("start_date", inst.start_date if inst else None)
        end = attrs.get("end_date", inst.end_date if inst else None)
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "End date cannot be before the start date."})
        pct = attrs.get("payment_percent", inst.payment_percent if inst else None)
        if project and pct is not None:
            others = (
                Phase.objects.filter(project=project)
                .exclude(pk=inst.pk if inst else None)
                .aggregate(total=Sum("payment_percent"))["total"]
                or 0
            )
            if others + pct > 100:
                raise serializers.ValidationError(
                    {"payment_percent": f"Other phases already use {others}%, so this would pass 100%."}
                )
        return attrs


class PhaseViewSet(viewsets.ModelViewSet):
    serializer_class = PhaseSerializer
    permission_classes = [ModuleRolePermission]
    module = "projects"
    action_codes = {
        "create": "systems.add_phases",
        "update": "systems.edit_phases",
        "partial_update": "systems.edit_phases",
        "destroy": "systems.delete_phases",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["project", "status"]
    search_fields = ["name", "project__name"]
    ordering_fields = ["order", "start_date", "end_date"]
    ordering = ["project", "order"]

    def get_queryset(self):
        return Phase.objects.select_related("project").annotate(
            task_count=Count("tasks", distinct=True),
            done_count=Count("tasks", filter=Q(tasks__status="done"), distinct=True),
        )

    def perform_destroy(self, instance):
        if instance.tasks.exists():
            raise ValidationError("This phase still has tasks. Move or remove them first.")
        instance.delete()

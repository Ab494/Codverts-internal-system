from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile

from .models import OnboardingChecklist, OnboardingTask, OnboardingTemplate, OnboardingTemplateTask


class CanManageOnboarding(BasePermission):
    def has_permission(self, request, view):
        return has_code(request.user, "people.manage_onboarding")


class TemplateSerializer(serializers.ModelSerializer):
    tasks = serializers.ListField(
        child=serializers.CharField(max_length=150), min_length=1, max_length=50, write_only=True,
    )

    class Meta:
        model = OnboardingTemplate
        fields = ["id", "name", "tasks"]

    @transaction.atomic
    def create(self, validated_data):
        titles = validated_data.pop("tasks")
        template = OnboardingTemplate.objects.create(**validated_data)
        OnboardingTemplateTask.objects.bulk_create(
            OnboardingTemplateTask(template=template, title=title, position=position)
            for position, title in enumerate(titles, start=1)
        )
        return template


class TaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = OnboardingTask
        fields = ["id", "title", "completed_at"]


class ChecklistSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    template_name = serializers.CharField(source="template.name", read_only=True)
    template = serializers.PrimaryKeyRelatedField(queryset=OnboardingTemplate.objects.filter(is_active=True))
    tasks = TaskSerializer(many=True, read_only=True)

    class Meta:
        model = OnboardingChecklist
        fields = ["id", "employee", "employee_name", "template", "template_name", "tasks"]
        extra_kwargs = {"employee": {"validators": []}}

    @transaction.atomic
    def create(self, validated_data):
        template = validated_data["template"]
        titles = list(template.tasks.values_list("title", flat=True))
        if not titles:
            raise serializers.ValidationError({"template": "Choose a template with at least one task."})
        checklist, created = OnboardingChecklist.objects.get_or_create(
            employee=validated_data["employee"], defaults={"template": template},
        )
        if not created:
            raise serializers.ValidationError({"employee": "This employee already has an onboarding checklist."})
        OnboardingTask.objects.bulk_create(
            OnboardingTask(checklist=checklist, title=title, position=position)
            for position, title in enumerate(titles, start=1)
        )
        return checklist


class EmployeeOptionSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = EmployeeProfile
        fields = ["id", "employee_id", "name"]


class TaskCompletionSerializer(serializers.Serializer):
    completed = serializers.BooleanField()


@method_decorator(never_cache, name="dispatch")
class OnboardingViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [CanManageOnboarding]
    serializer_class = ChecklistSerializer
    queryset = OnboardingChecklist.objects.select_related("employee__user", "template").prefetch_related("tasks").order_by("-pk")

    @action(detail=False, methods=["get", "post"], serializer_class=TemplateSerializer)
    def templates(self, request):
        if request.method == "GET":
            templates = OnboardingTemplate.objects.filter(is_active=True)
            return Response(self.get_serializer(templates, many=True).data)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, serializer_class=EmployeeOptionSerializer)
    def employees(self, request):
        employees = EmployeeProfile.objects.filter(onboarding_checklist__isnull=True).select_related("user")
        return Response(self.get_serializer(employees.order_by("employee_id"), many=True).data)

    @action(detail=True, methods=["patch"], url_path=r"tasks/(?P<task_id>[0-9]+)", serializer_class=TaskCompletionSerializer)
    def task(self, request, pk=None, task_id=None):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        checklist = self.get_object()
        with transaction.atomic():
            task = get_object_or_404(OnboardingTask.objects.select_for_update(), checklist=checklist, pk=task_id)
            completed = serializer.validated_data["completed"]
            if completed != (task.completed_at is not None):
                task.completed_at = timezone.now() if completed else None
                task.save(update_fields=["completed_at"])
        return Response(TaskSerializer(task).data)

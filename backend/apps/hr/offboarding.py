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

from .models import ExitCase, OffboardingChecklist, OffboardingTask, OffboardingTemplate, OffboardingTemplateTask
from .onboarding import EmployeeOptionSerializer, TaskCompletionSerializer


class CanManageOffboarding(BasePermission):
    def has_permission(self, request, view):
        return has_code(request.user, "people.manage_offboarding")


class OffboardingTemplateSerializer(serializers.ModelSerializer):
    tasks = serializers.ListField(child=serializers.CharField(max_length=150), min_length=1, max_length=50, write_only=True)

    class Meta:
        model = OffboardingTemplate
        fields = ["id", "name", "tasks"]

    @transaction.atomic
    def create(self, validated_data):
        titles = validated_data.pop("tasks")
        template = super().create(validated_data)
        OffboardingTemplateTask.objects.bulk_create(
            OffboardingTemplateTask(template=template, title=title, position=position)
            for position, title in enumerate(titles, start=1)
        )
        return template


class OffboardingTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = OffboardingTask
        fields = ["id", "title", "required", "completed_at"]


class ExitCaseSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    template = serializers.PrimaryKeyRelatedField(queryset=OffboardingTemplate.objects.filter(is_active=True), write_only=True)
    template_name = serializers.CharField(source="checklist.template.name", read_only=True, default="")
    tasks = OffboardingTaskSerializer(source="checklist.tasks", read_only=True, many=True, default=list)

    class Meta:
        model = ExitCase
        fields = ["id", "employee", "employee_name", "last_working_day", "reason", "status",
                  "template", "template_name", "tasks", "created_at"]
        read_only_fields = ["status"]

    @transaction.atomic
    def create(self, validated_data):
        template = validated_data.pop("template")
        tasks = list(template.tasks.values("title", "position", "required"))
        if not tasks:
            raise serializers.ValidationError({"template": "Choose a template with at least one task."})
        employee = validated_data.pop("employee")
        exit_case, created = ExitCase.objects.get_or_create(
            employee=employee, status=ExitCase.Status.OPEN, defaults=validated_data,
        )
        if not created:
            raise serializers.ValidationError({"employee": "This employee already has an open exit case."})
        checklist = OffboardingChecklist.objects.create(exit_case=exit_case, template=template)
        OffboardingTask.objects.bulk_create(OffboardingTask(checklist=checklist, **task) for task in tasks)
        return exit_case


class ExitStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[ExitCase.Status.COMPLETED, ExitCase.Status.CANCELLED])


@method_decorator(never_cache, name="dispatch")
class OffboardingViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [CanManageOffboarding]
    serializer_class = ExitCaseSerializer
    queryset = ExitCase.objects.select_related("employee__user", "checklist__template").prefetch_related("checklist__tasks")

    @action(detail=False, methods=["get", "post"], serializer_class=OffboardingTemplateSerializer)
    def templates(self, request):
        if request.method == "GET":
            return Response(self.get_serializer(OffboardingTemplate.objects.filter(is_active=True), many=True).data)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, serializer_class=EmployeeOptionSerializer)
    def employees(self, request):
        employees = EmployeeProfile.objects.exclude(exit_cases__status=ExitCase.Status.OPEN).select_related("user")
        return Response(self.get_serializer(employees.order_by("employee_id"), many=True).data)

    @action(detail=True, methods=["patch"], url_path=r"tasks/(?P<task_id>[0-9]+)", serializer_class=TaskCompletionSerializer)
    @transaction.atomic
    def task(self, request, pk=None, task_id=None):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exit_case = get_object_or_404(ExitCase.objects.select_for_update(), pk=pk)
        if exit_case.status != ExitCase.Status.OPEN:
            raise serializers.ValidationError("Only open exit cases can be updated.")
        task = get_object_or_404(OffboardingTask, checklist__exit_case=exit_case, pk=task_id)
        completed = serializer.validated_data["completed"]
        if completed != bool(task.completed_at):
            task.completed_at = timezone.now() if completed else None
            task.save(update_fields=["completed_at"])
        return Response(OffboardingTaskSerializer(task).data)

    @action(detail=True, methods=["patch"], serializer_class=ExitStatusSerializer)
    @transaction.atomic
    def transition(self, request, pk=None):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exit_case = get_object_or_404(ExitCase.objects.select_for_update(), pk=pk)
        target = serializer.validated_data["status"]
        if exit_case.status == target:
            return Response(ExitCaseSerializer(exit_case).data)
        if exit_case.status != ExitCase.Status.OPEN:
            raise serializers.ValidationError("Only open exit cases can be closed.")
        if target == ExitCase.Status.COMPLETED and (
            not hasattr(exit_case, "checklist") or exit_case.checklist.tasks.filter(required=True, completed_at__isnull=True).exists()
        ):
            raise serializers.ValidationError("Complete all required tasks before closing this exit case.")
        exit_case.status = target
        exit_case.save(update_fields=["status"])
        return Response(ExitCaseSerializer(exit_case).data)

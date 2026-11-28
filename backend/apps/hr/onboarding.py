from datetime import date

from django.db import transaction
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import Department, EmployeeProfile

from .models import OnboardingChecklist, OnboardingTask, OnboardingTemplate, OnboardingTemplateTask


class CanManageOnboarding(BasePermission):
    def has_permission(self, request, view):
        return has_code(request.user, "people.manage_onboarding")


class TemplateTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = OnboardingTemplateTask
        fields = ["title", "required"]


class TemplateSerializer(serializers.ModelSerializer):
    tasks = serializers.ListField(
        child=serializers.CharField(max_length=150), min_length=1, max_length=50, write_only=True, required=False,
    )
    items = TemplateTaskSerializer(source="tasks", many=True, min_length=1, max_length=50, required=False)
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    assigned = serializers.IntegerField(read_only=True)

    class Meta:
        model = OnboardingTemplate
        fields = ["id", "name", "description", "category", "department", "department_name",
                  "created_at", "updated_at", "is_active", "assigned", "tasks", "items"]
        read_only_fields = ["is_active"]

    def validate(self, attrs):
        if "items" in self.initial_data and "tasks" in self.initial_data:
            raise serializers.ValidationError("Provide one task list.")
        if "tasks" in self.initial_data:
            attrs["tasks"] = [{"title": title, "required": True} for title in attrs["tasks"]]
        if self.instance is None and "tasks" not in attrs:
            raise serializers.ValidationError({"items": "Add at least one task."})
        if any("title" not in item for item in attrs.get("tasks", [])):
            raise serializers.ValidationError({"items": "Each task needs a title."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        tasks = validated_data.pop("tasks")
        template = super().create(validated_data)
        self.replace_tasks(template, tasks)
        return template

    @transaction.atomic
    def update(self, instance, validated_data):
        tasks = validated_data.pop("tasks", None)
        template = OnboardingTemplate.objects.select_for_update().get(pk=instance.pk)
        template = super().update(template, validated_data)
        if tasks is not None:
            template.tasks.all().delete()
            self.replace_tasks(template, tasks)
        return template

    def replace_tasks(self, template, tasks):
        OnboardingTemplateTask.objects.bulk_create(
            OnboardingTemplateTask(template=template, position=position, **data)
            for position, data in enumerate(tasks, start=1)
        )


class TaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = OnboardingTask
        fields = ["id", "title", "required", "completed_at"]


class ChecklistSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    job_title = serializers.CharField(source="employee.job_title", read_only=True)
    department_name = serializers.CharField(source="employee.department.name", default="", read_only=True)
    template_name = serializers.CharField(source="template.name", read_only=True)
    template = serializers.PrimaryKeyRelatedField(queryset=OnboardingTemplate.objects.filter(is_active=True))
    tasks = TaskSerializer(many=True, read_only=True)

    class Meta:
        model = OnboardingChecklist
        fields = ["id", "employee", "employee_name", "job_title", "department_name",
                  "template", "template_name", "created_at", "due_date", "tasks"]
        extra_kwargs = {"employee": {"validators": []}}

    @transaction.atomic
    def create(self, validated_data):
        template = validated_data["template"]
        template = OnboardingTemplate.objects.select_for_update().get(pk=template.pk)
        employee = validated_data["employee"]
        if template.department_id is not None and employee.department_id != template.department_id:
            raise serializers.ValidationError({"employee": "Choose an employee from this template’s department."})
        tasks = list(template.tasks.values("title", "required"))
        if not tasks:
            raise serializers.ValidationError({"template": "Choose a template with at least one task."})
        checklist, created = OnboardingChecklist.objects.get_or_create(
            employee=employee, defaults={"template": template, "due_date": validated_data.get("due_date")},
        )
        if not created:
            raise serializers.ValidationError({"employee": "This employee already has an onboarding checklist."})
        OnboardingTask.objects.bulk_create(
            OnboardingTask(checklist=checklist, position=position, **data)
            for position, data in enumerate(tasks, start=1)
        )
        return checklist


class EmployeeOptionSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = EmployeeProfile
        fields = ["id", "employee_id", "name", "department"]


class TaskCompletionSerializer(serializers.Serializer):
    completed = serializers.BooleanField()


@method_decorator(never_cache, name="dispatch")
class OnboardingViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [CanManageOnboarding]
    serializer_class = ChecklistSerializer
    queryset = OnboardingChecklist.objects.select_related("employee__user", "employee__department", "template").prefetch_related("tasks").order_by("-pk")

    def get_queryset(self):
        queryset = super().get_queryset()
        template_id = self.request.query_params.get("template")
        if template_id is not None:
            if not template_id.isascii() or not template_id.isdecimal() or len(template_id) > 18:
                raise serializers.ValidationError({"template": "Choose a valid template."})
            queryset = queryset.filter(template_id=int(template_id))
        return queryset

    @action(detail=False)
    def summary(self, request):
        assignments = OnboardingChecklist.objects.annotate(
            task_count=Count("tasks"),
            outstanding_required=Count("tasks", filter=Q(tasks__required=True, tasks__completed_at__isnull=True)),
        )
        completed = assignments.filter(task_count__gt=0, outstanding_required=0)
        unfinished = assignments.exclude(task_count__gt=0, outstanding_required=0)
        overdue = unfinished.filter(due_date__lt=timezone.localdate())
        return Response({
            "active": unfinished.count(),
            "completed": completed.count(),
            "overdue": overdue.count(),
            "templates": OnboardingTemplate.objects.filter(is_active=True).count(),
            "total": assignments.count(),
            "today": timezone.localdate(),
        })

    @action(detail=False)
    def report(self, request):
        period = request.query_params.get("months", "3")
        if period not in ("3", "6", "12"):
            raise serializers.ValidationError({"months": "Choose 3, 6, or 12 months."})
        today = timezone.localdate()
        month_index = today.year * 12 + today.month - 1
        months = [date(index // 12, index % 12 + 1, 1) for index in range(month_index + 1 - int(period), month_index + 1)]
        trend = {month.isoformat(): {"month": month.isoformat(), "started": 0, "completed": 0} for month in months}
        assignments = self.get_queryset().prefetch_related(None).filter(
            created_at__date__range=(months[0], today),
        ).annotate(
            task_count=Count("tasks"),
            outstanding=Count("tasks", filter=Q(tasks__required=True, tasks__completed_at__isnull=True)),
            last_required=Max("tasks__completed_at", filter=Q(tasks__required=True)),
        )
        department = request.query_params.get("department")
        if department is not None:
            if not department.isascii() or not department.isdecimal() or len(department) > 18:
                raise serializers.ValidationError({"department": "Choose a valid department."})
            assignments = assignments.filter(employee__department_id=int(department))
        performance = {}
        activity = []
        completed_count = 0
        for row in assignments.iterator(chunk_size=250):
            started_on = timezone.localdate(row.created_at)
            complete = bool(row.task_count and not row.outstanding)
            status_code = "completed" if complete else "overdue" if row.due_date and row.due_date < today else "in_progress"
            trend[started_on.replace(day=1).isoformat()]["started"] += 1
            group = performance.setdefault(row.template_id, {
                "id": row.template_id, "name": row.template.name, "assigned": 0, "completed": 0,
            })
            group["assigned"] += 1
            if complete:
                completed_count += 1
                group["completed"] += 1
                finished = timezone.localdate(row.last_required) if row.last_required else started_on
                month = trend.get(finished.replace(day=1).isoformat())
                if month:
                    month["completed"] += 1
            if len(activity) < 10:
                activity.append({
                    "id": row.pk, "employee": row.employee.user.full_name, "template": row.template.name,
                    "started_on": started_on, "status": status_code,
                })
        return Response({
            "assigned": sum(group["assigned"] for group in performance.values()),
            "completed": completed_count,
            "trend": list(trend.values()),
            "performance": sorted(performance.values(), key=lambda group: group["name"].casefold()),
            "activity": activity,
        })

    @action(detail=False, methods=["get", "post"], serializer_class=TemplateSerializer)
    def templates(self, request):
        if request.method == "GET":
            templates = (
                OnboardingTemplate.objects.filter(is_active=True)
                .select_related("department")
                .prefetch_related("tasks")
                .annotate(assigned=Count("checklists"))
            )
            return Response(self.get_serializer(templates, many=True).data)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get", "patch"], url_path=r"templates/(?P<template_id>[0-9]+)",
            serializer_class=TemplateSerializer)
    def template_detail(self, request, template_id=None):
        template = get_object_or_404(OnboardingTemplate.objects.select_related("department"), pk=template_id, is_active=True)
        if request.method == "PATCH":
            serializer = self.get_serializer(template, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            template = serializer.save()
        assignments = template.checklists.select_related("employee__user").annotate(
            task_count=Count("tasks"),
            completed_count=Count("tasks", filter=Q(tasks__completed_at__isnull=False)),
            outstanding_required=Count("tasks", filter=Q(tasks__required=True, tasks__completed_at__isnull=True)),
        )
        completed = assignments.filter(task_count__gt=0, outstanding_required=0).count()
        return Response({
            **self.get_serializer(template).data,
            "assigned": assignments.count(),
            "completed": completed,
            "recent_assignments": [
                {"id": item.pk, "name": item.employee.user.full_name, "tasks": item.task_count,
                 "done": item.completed_count, "complete": bool(item.task_count and not item.outstanding_required)}
                for item in assignments.order_by("-pk")[:3]
            ],
        })

    @action(detail=False)
    def departments(self, request):
        return Response(list(Department.objects.order_by("name").values("id", "name")))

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

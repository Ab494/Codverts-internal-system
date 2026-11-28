from calendar import monthrange
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import Department, EmployeeProfile

from .document_storage import safe_download_name
from .models import (
    ExitCase, ExitCaseEvent, ExitDocument, OffboardingChecklist, OffboardingGroup,
    OffboardingTask, OffboardingTemplate, OffboardingTemplateTask,
)
from .onboarding import EmployeeOptionSerializer


class CanManageOffboarding(BasePermission):
    def has_permission(self, request, view):
        return has_code(request.user, "people.manage_offboarding")


def record_event(case, actor, action, *, task_title="", note=""):
    ExitCaseEvent.objects.create(
        exit_case=case, actor=actor, actor_name=(actor.full_name or actor.email)[:255],
        action=action, task_title=task_title, note=note,
    )


class TemplateItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OffboardingTemplateTask
        fields = ["title", "group", "required"]


class OffboardingTemplateSerializer(serializers.ModelSerializer):
    tasks = serializers.ListField(child=serializers.CharField(max_length=150), min_length=1, max_length=50, write_only=True, required=False)
    items = TemplateItemSerializer(source="tasks", many=True, min_length=1, max_length=50, required=False)
    assigned = serializers.IntegerField(read_only=True)
    task_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = OffboardingTemplate
        fields = ["id", "name", "tasks", "items", "assigned", "task_count", "is_active", "updated_at"]
        read_only_fields = ["is_active", "updated_at"]

    def validate(self, attrs):
        if "tasks" in self.initial_data and "items" in self.initial_data:
            raise serializers.ValidationError("Provide one task list.")
        if "tasks" in self.initial_data:
            attrs["tasks"] = [{"title": title} for title in attrs["tasks"]]
        if self.instance is None and "tasks" not in attrs:
            raise serializers.ValidationError({"items": "Add at least one task."})
        if any("title" not in task for task in attrs.get("tasks", [])):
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
        template = OffboardingTemplate.objects.select_for_update().get(pk=instance.pk)
        if not template.is_active:
            raise serializers.ValidationError("Archived templates are read-only.")
        template = super().update(template, validated_data)
        if tasks is not None:
            template.tasks.all().delete()
            self.replace_tasks(template, tasks)
        return template

    def replace_tasks(self, template, tasks):
        OffboardingTemplateTask.objects.bulk_create(
            OffboardingTemplateTask(template=template, position=position, **item)
            for position, item in enumerate(tasks, start=1)
        )


class TemplateRegisterSerializer(OffboardingTemplateSerializer):
    class Meta(OffboardingTemplateSerializer.Meta):
        fields = ["id", "name", "assigned", "task_count", "is_active", "updated_at"]


class TemplateFilters(serializers.Serializer):
    search = serializers.CharField(max_length=150, required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=["active", "archived"], required=False)


class TemplateNameSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)


class OffboardingTaskSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.user.full_name", default="", read_only=True)
    class Meta:
        model = OffboardingTask
        fields = ["id", "title", "required", "group", "owner", "owner_name", "due_date", "notes", "completed_at"]


class ExitCaseSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_id = serializers.CharField(source="employee.employee_id", read_only=True)
    job_title = serializers.CharField(source="employee.job_title", read_only=True)
    department = serializers.CharField(source="employee.department.name", default="", read_only=True)
    template = serializers.PrimaryKeyRelatedField(queryset=OffboardingTemplate.objects.filter(is_active=True), write_only=True)
    template_name = serializers.CharField(source="checklist.template.name", read_only=True, default="")
    tasks = OffboardingTaskSerializer(source="checklist.tasks", read_only=True, many=True, default=list)

    class Meta:
        model = ExitCase
        fields = ["id", "employee", "employee_name", "employee_id", "job_title", "department", "last_working_day", "reason", "status",
                  "template", "template_name", "tasks", "created_at"]
        read_only_fields = ["status"]

    @transaction.atomic
    def create(self, validated_data):
        selected = validated_data.pop("template")
        template = OffboardingTemplate.objects.select_for_update().get(pk=selected.pk)
        if not template.is_active:
            raise serializers.ValidationError({"template": "Choose an active template."})
        tasks = list(template.tasks.values("title", "position", "required", "group"))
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
        record_event(exit_case, self.context["request"].user, "opened")
        return exit_case


class ExitStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ExitCase.Status.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)

    def validate(self, attrs):
        if attrs["status"] == ExitCase.Status.OPEN and not attrs.get("note"):
            raise serializers.ValidationError({"note": "Give a reason for reopening this case."})
        return attrs


class TaskUpdateSerializer(serializers.Serializer):
    completed = serializers.BooleanField(required=False)
    owner = serializers.PrimaryKeyRelatedField(queryset=EmployeeProfile.objects.all(), allow_null=True, required=False)
    due_date = serializers.DateField(allow_null=True, required=False)
    notes = serializers.CharField(max_length=2000, allow_blank=True, required=False)


class EventSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExitCaseEvent
        fields = ["id", "actor_name", "action", "task_title", "note", "created_at"]


class ExitDocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)

    class Meta:
        model = ExitDocument
        fields = ["id", "original_name", "created_at", "file"]
        read_only_fields = ["original_name"]

    def validate_file(self, file):
        if file.size > 25 * 1024 * 1024:
            raise serializers.ValidationError("Choose a file no larger than 25 MB.")
        return file


class ExitCaseFilters(serializers.Serializer):
    search = serializers.CharField(max_length=150, required=False, allow_blank=True)
    department = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)
    status = serializers.ChoiceField(
        choices=["active", "awaiting_clearance", "overdue", "completed", "cancelled"], required=False,
    )
    period = serializers.ChoiceField(choices=["last_3_months", "next_30_days"], required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError("The start date must be on or before the end date.")
        return attrs


def case_statuses(today):
    active = Q(status=ExitCase.Status.OPEN)
    return {
        "active": active,
        "awaiting_clearance": active & Q(has_tasks=True, has_outstanding_required=False),
        "overdue": active & Q(last_working_day__lt=today),
        "completed": Q(status=ExitCase.Status.COMPLETED),
        "cancelled": Q(status=ExitCase.Status.CANCELLED),
    }


def with_clearance_status(queryset):
    tasks = OffboardingTask.objects.filter(checklist__exit_case_id=OuterRef("pk"))
    return queryset.annotate(
        has_tasks=Exists(tasks),
        has_outstanding_required=Exists(tasks.filter(required=True, completed_at__isnull=True)),
    )


class ExitCaseDetailSerializer(ExitCaseSerializer):
    supervisor_name = serializers.CharField(source="employee.supervisor.full_name", default="", read_only=True)
    events = EventSerializer(many=True, read_only=True)
    documents = ExitDocumentSerializer(many=True, read_only=True)

    class Meta(ExitCaseSerializer.Meta):
        fields = [*ExitCaseSerializer.Meta.fields, "events", "documents", "supervisor_name"]


@method_decorator(never_cache, name="dispatch")
class OffboardingViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [CanManageOffboarding]
    serializer_class = ExitCaseSerializer
    queryset = ExitCase.objects.select_related("employee__user", "employee__department", "checklist__template").prefetch_related("checklist__tasks__owner__user")

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "retrieve":
            return queryset.select_related("employee__supervisor").prefetch_related("events", "documents")
        if self.action != "list":
            return queryset

        filters = ExitCaseFilters(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        today = timezone.localdate()
        for term in values.get("search", "").split():
            queryset = queryset.filter(
                Q(employee__user__first_name__icontains=term) |
                Q(employee__user__last_name__icontains=term) |
                Q(employee__employee_id__icontains=term)
            )
        if "department" in values:
            queryset = queryset.filter(employee__department_id=values["department"])
        if "status" in values:
            queryset = with_clearance_status(queryset).filter(case_statuses(today)[values["status"]])
        if values.get("period") == "last_3_months":
            year, month = divmod(today.year * 12 + today.month - 4, 12)
            month += 1
            start = today.replace(year=year, month=month, day=min(today.day, monthrange(year, month)[1]))
            queryset = queryset.filter(last_working_day__range=(start, today))
        if values.get("period") == "next_30_days":
            queryset = queryset.filter(last_working_day__range=(today, today + timedelta(days=30)))
        if "date_from" in values:
            queryset = queryset.filter(last_working_day__gte=values["date_from"])
        if "date_to" in values:
            queryset = queryset.filter(last_working_day__lte=values["date_to"])
        return queryset

    @action(detail=False)
    def summary(self, request):
        today = timezone.localdate()
        statuses = case_statuses(today)
        counts = with_clearance_status(ExitCase.objects.all()).aggregate(**{
            key: Count("pk", filter=statuses[key])
            for key in ("active", "awaiting_clearance", "completed", "overdue")
        })
        return Response({**counts, "today": today})

    @action(detail=False)
    def departments(self, request):
        return Response(list(Department.objects.order_by("name", "pk").values("id", "name")))

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ExitCaseDetailSerializer
        return super().get_serializer_class()

    def open_case(self, pk):
        exit_case = get_object_or_404(ExitCase.objects.select_for_update(), pk=pk)
        if exit_case.status != ExitCase.Status.OPEN:
            raise serializers.ValidationError("Reopen this case before making changes.")
        return exit_case

    @action(detail=False)
    def owners(self, request):
        profiles = EmployeeProfile.objects.select_related("user").order_by("employee_id")
        return Response(EmployeeOptionSerializer(profiles, many=True).data)

    @action(detail=False)
    def report(self, request):
        counts = {row["status"]: row["total"] for row in ExitCase.objects.values("status").annotate(total=Count("pk"))}
        groups = OffboardingTask.objects.filter(checklist__exit_case__status=ExitCase.Status.OPEN).values("group").annotate(
            tasks=Count("pk"), completed=Count("completed_at"),
        ).order_by("group")
        return Response({"open": counts.get("open", 0), "completed": counts.get("completed", 0),
                         "cancelled": counts.get("cancelled", 0), "groups": list(groups)})

    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser], serializer_class=ExitDocumentSerializer)
    def documents(self, request, pk=None):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = serializer.validated_data["file"]
        document = None
        try:
            with transaction.atomic():
                exit_case = self.open_case(pk)
                document = ExitDocument(exit_case=exit_case, original_name=safe_download_name(upload.name))
                document.file.save(document.original_name, upload, save=False)
                document.save()
                record_event(exit_case, request.user, "document_added")
        except Exception:
            if document is not None and document.file.name:
                document.file.storage.delete(document.file.name)
            raise
        return Response(self.get_serializer(document).data, status=status.HTTP_201_CREATED)

    @action(detail=True, url_path=r"documents/(?P<document_id>[0-9]+)/download")
    def download(self, request, pk=None, document_id=None):
        document = get_object_or_404(ExitDocument, exit_case_id=pk, pk=document_id)
        try:
            stream = document.file.open("rb")
        except FileNotFoundError:
            raise Http404("This document is unavailable.") from None
        response = FileResponse(stream, as_attachment=True, filename=document.original_name, content_type="application/octet-stream")
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @action(detail=False, methods=["get", "post"], serializer_class=OffboardingTemplateSerializer)
    def templates(self, request):
        if request.method == "GET":
            return Response(self.get_serializer(OffboardingTemplate.objects.filter(is_active=True).annotate(assigned=Count("checklists")).prefetch_related("tasks"), many=True).data)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def template_records(self):
        return OffboardingTemplate.objects.annotate(
            assigned=Count("checklists", distinct=True), task_count=Count("tasks", distinct=True),
        ).order_by("name", "pk")

    @action(detail=False, url_path="template-register", serializer_class=TemplateRegisterSerializer)
    def template_register(self, request):
        filters = TemplateFilters(data=request.query_params)
        filters.is_valid(raise_exception=True)
        queryset = self.template_records()
        if filters.validated_data.get("search"):
            queryset = queryset.filter(name__icontains=filters.validated_data["search"])
        if "status" in filters.validated_data:
            queryset = queryset.filter(is_active=filters.validated_data["status"] == "active")
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @action(detail=False, methods=["get", "patch"], url_path=r"templates/(?P<template_id>[0-9]+)",
            serializer_class=OffboardingTemplateSerializer)
    def template_detail(self, request, template_id=None):
        template = get_object_or_404(self.template_records().prefetch_related("tasks"), pk=template_id)
        if request.method == "PATCH":
            serializer = self.get_serializer(template, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            template = self.template_records().prefetch_related("tasks").get(pk=template_id)
        return Response(self.get_serializer(template).data)

    @action(detail=False, methods=["post"], url_path=r"templates/(?P<template_id>[0-9]+)/duplicate",
            serializer_class=TemplateNameSerializer)
    @transaction.atomic
    def template_duplicate(self, request, template_id=None):
        source = get_object_or_404(OffboardingTemplate.objects.select_for_update(), pk=template_id)
        name = self.get_serializer(data=request.data)
        name.is_valid(raise_exception=True)
        serializer = OffboardingTemplateSerializer(data={
            "name": name.validated_data["name"], "items": list(source.tasks.values("title", "group", "required")),
        })
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path=r"templates/(?P<template_id>[0-9]+)/archive")
    @transaction.atomic
    def template_archive(self, request, template_id=None):
        template = get_object_or_404(OffboardingTemplate.objects.select_for_update(), pk=template_id)
        if template.is_active:
            template.is_active = False
            template.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, serializer_class=EmployeeOptionSerializer)
    def employees(self, request):
        employees = EmployeeProfile.objects.exclude(exit_cases__status=ExitCase.Status.OPEN).select_related("user")
        return Response(self.get_serializer(employees.order_by("employee_id"), many=True).data)

    @action(detail=True, methods=["patch"], url_path=r"tasks/(?P<task_id>[0-9]+)", serializer_class=TaskUpdateSerializer)
    @transaction.atomic
    def task(self, request, pk=None, task_id=None):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exit_case = self.open_case(pk)
        task = get_object_or_404(OffboardingTask, checklist__exit_case=exit_case, pk=task_id)
        changes = dict(serializer.validated_data)
        completed = changes.pop("completed", bool(task.completed_at))
        updated = [field for field, value in changes.items() if getattr(task, field) != value]
        for field in updated:
            setattr(task, field, changes[field])
        if updated:
            task.save(update_fields=updated)
            record_event(exit_case, request.user, "task_updated", task_title=task.title)
        if completed != bool(task.completed_at):
            task.completed_at = timezone.now() if completed else None
            task.save(update_fields=["completed_at"])
            record_event(exit_case, request.user, "task_completed" if completed else "task_reopened", task_title=task.title)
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
        if target == ExitCase.Status.OPEN and exit_case.status != ExitCase.Status.COMPLETED:
            raise serializers.ValidationError("Only completed cases can be reopened.")
        if target != ExitCase.Status.OPEN and exit_case.status != ExitCase.Status.OPEN:
            raise serializers.ValidationError("Only open exit cases can be closed.")
        if target == ExitCase.Status.COMPLETED and (
            not hasattr(exit_case, "checklist") or exit_case.checklist.tasks.filter(required=True, completed_at__isnull=True).exists()
        ):
            raise serializers.ValidationError("Complete all required tasks before closing this exit case.")
        exit_case.status = target
        try:
            with transaction.atomic():
                exit_case.save(update_fields=["status"])
        except IntegrityError:
            if target == ExitCase.Status.OPEN and ExitCase.objects.filter(
                employee=exit_case.employee, status=ExitCase.Status.OPEN,
            ).exists():
                raise serializers.ValidationError("This employee already has an open exit case.") from None
            raise
        action = {"completed": "hr_cleared", "open": "reopened", "cancelled": "cancelled"}[target]
        record_event(exit_case, request.user, action, note=serializer.validated_data.get("note", ""))
        return Response(ExitCaseSerializer(exit_case).data)

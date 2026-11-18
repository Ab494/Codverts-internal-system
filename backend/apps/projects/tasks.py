from django.db.models import Count
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import (
    FULL_ACCESS_ROLES,
    MODULE_ACCESS,
    ModuleRolePermission,
    can_read_module,
    has_code,
    user_role_slugs,
)

from .models import Task, TaskComment

ASSIGNEE_EDITABLE = {"status", "progress"}


def can_write_tasks(user):
    return has_code(user, "tasks.edit_task")


class TaskReadPermission(BasePermission):
    message = "Your role does not have access to tasks."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and can_read_module(user, "tasks"))


class TaskSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True, default="")
    source_meeting_title = serializers.CharField(source="source_meeting.title", read_only=True, default="")
    assignee_name = serializers.SerializerMethodField()
    phase_name = serializers.CharField(source="phase.name", read_only=True, default="")
    module_name = serializers.CharField(source="module.name", read_only=True, default="")
    is_overdue = serializers.BooleanField(read_only=True)
    comment_count = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()
    can_update_status = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id", "project", "project_name", "source_meeting", "source_meeting_title", "title", "description", "assignee", "assignee_name",
            "phase", "phase_name", "module", "module_name",
            "status", "priority", "due_date", "progress", "completed_at", "is_overdue",
            "comment_count", "can_edit", "can_update_status", "created_by", "created_at", "updated_at",
        ]
        read_only_fields = ["completed_at", "created_by", "created_at", "updated_at", "source_meeting"]

    def validate(self, attrs):
        inst = self.instance
        if inst is None and not attrs.get("project"):
            raise serializers.ValidationError({"project": "This field is required."})
        project = attrs.get("project") or (inst.project if inst else None)
        phase = attrs.get("phase", inst.phase if inst else None)
        module = attrs.get("module", inst.module if inst else None)
        if phase and project and phase.project_id != project.id:
            raise serializers.ValidationError({"phase": "This phase belongs to a different project."})
        if module and project:
            if module.project_id is not None:
                ok = module.project_id == project.id
            else:  # legacy module that still hangs off a system
                ok = bool(project.system_id) and module.system_id == project.system_id
            if not ok:
                raise serializers.ValidationError({"module": "This module belongs to a different system."})
        return attrs

    def get_assignee_name(self, obj):
        return obj.assignee.full_name if obj.assignee else ""

    def _user(self):
        request = self.context.get("request")
        return request.user if request else None

    def get_can_edit(self, obj):
        user = self._user()
        return bool(user and can_write_tasks(user))

    def get_can_update_status(self, obj):
        user = self._user()
        return bool(user and (can_write_tasks(user) or obj.assignee_id == user.id))


class TaskViewSet(viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    module = "tasks"
    action_codes = {
        "create": "tasks.add_task",
        "destroy": "tasks.delete_task",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["project", "assignee", "status", "priority", "phase", "module", "source_meeting"]
    search_fields = ["title", "project__name"]
    ordering_fields = ["due_date", "created_at", "updated_at", "priority"]
    ordering = ["due_date", "-created_at"]

    @action(detail=False, methods=["get"])
    def meta(self, request):
        return Response({"can_create": has_code(request.user, "tasks.add_task")})

    def get_permissions(self):
        if self.action in ("update", "partial_update"):
            return [TaskReadPermission()]
        return [ModuleRolePermission()]

    def get_queryset(self):
        qs = Task.objects.select_related("project", "assignee", "phase", "module", "source_meeting").annotate(comment_count=Count("comments"))
        params = self.request.query_params
        if params.get("mine") in ("1", "true", "True"):
            qs = qs.filter(assignee=self.request.user)
        if params.get("overdue") in ("1", "true", "True"):
            qs = qs.filter(due_date__lt=timezone.localdate()).exclude(status=Task.Status.DONE)
        return qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        user = self.request.user
        if not can_write_tasks(user):
            if serializer.instance.assignee_id != user.id:
                raise PermissionDenied("Only the assignee or a project manager can update this task.")
            if set(self.request.data.keys()) - ASSIGNEE_EDITABLE:
                raise PermissionDenied("Assignees can only update a task's status and progress.")
        serializer.save()


class TaskCommentSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = TaskComment
        fields = ["id", "task", "kind", "body", "author", "author_name", "created_at"]
        read_only_fields = ["author", "created_at"]

    def get_author_name(self, obj):
        return obj.author.full_name if obj.author else ""


class TaskCommentViewSet(viewsets.ModelViewSet):
    queryset = TaskComment.objects.select_related("task", "author")
    serializer_class = TaskCommentSerializer
    permission_classes = [TaskReadPermission]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["task", "kind"]

    def perform_create(self, serializer):
        comment = serializer.save(author=self.request.user)
        task = comment.task
        if comment.kind == TaskComment.Kind.BLOCKER and task.status != Task.Status.DONE:
            task.status = Task.Status.BLOCKED
            task.save()
        elif comment.kind == TaskComment.Kind.SOLUTION and task.status == Task.Status.BLOCKED:
            task.status = Task.Status.IN_PROGRESS
            task.save()

    def _own_or_writer(self, comment):
        user = self.request.user
        if comment.author_id != user.id and not can_write_tasks(user):
            raise PermissionDenied("You can only change your own comments.")

    def perform_update(self, serializer):
        self._own_or_writer(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._own_or_writer(instance)
        instance.delete()

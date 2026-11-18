import csv
import os
import uuid

import django_filters
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.accounts.permissions import can_read_module, has_code
from apps.projects.models import Task
from apps.projects.tasks import TaskSerializer

from .access import can_edit_meeting, visible_meetings
from .models import (
    Meeting, MeetingActivity, MeetingAgendaItem, MeetingAttachment,
    MeetingAttendee, MeetingMinutes,
)
from .serializers import (
    ActionItemInputSerializer, MeetingActivitySerializer, MeetingAgendaItemSerializer,
    MeetingAttachmentSerializer, MeetingAttendeeSerializer, MeetingMinutesSerializer,
    MeetingSerializer,
)
from .services import create_action_item, fmt_when, log_activity, meeting_recipients, notify

MINUTES_FIELDS = ["summary", "topics_discussed", "decisions", "challenges", "recommendations", "next_steps"]


class MeetingsAccess(BasePermission):
    message = "Your role does not have access to meetings."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and can_read_module(user, "meetings"))


def require(user, code):
    if not has_code(user, code):
        raise PermissionDenied("Your role does not have permission to do this.")


def require_editor(user, meeting):
    if not can_edit_meeting(user, meeting):
        raise PermissionDenied("Only the organizer or a meetings administrator can do this.")


def missing_minutes(qs):
    return qs.filter(status=Meeting.Status.COMPLETED).filter(
        Q(minutes__isnull=True) | Q(minutes__summary="")
    )


class MeetingFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(field_name="start_at", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="start_at", lookup_expr="date__lte")
    project = django_filters.NumberFilter(field_name="projects__id")
    attendee = django_filters.NumberFilter(field_name="attendees__user_id")

    class Meta:
        model = Meeting
        fields = ["status", "meeting_type", "priority", "organizer", "department"]


class MeetingViewSet(viewsets.ModelViewSet):
    serializer_class = MeetingSerializer
    permission_classes = [MeetingsAccess]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = MeetingFilter
    search_fields = ["title", "description", "organizer__first_name", "organizer__last_name", "projects__name"]
    ordering_fields = ["start_at", "title", "status", "meeting_type", "created_at"]
    ordering = ["-start_at"]

    def get_queryset(self):
        user = self.request.user
        qs = (
            visible_meetings(user)
            .select_related("organizer", "department")
            .prefetch_related(
                "projects", "agenda_items__presenter",
                "attendees__user__employee_profile__department",
            )
            .annotate(action_item_count=Count("action_items", distinct=True))
        )
        params = self.request.query_params
        now = timezone.now()
        scope = params.get("scope")
        if scope == "upcoming":
            qs = qs.filter(status=Meeting.Status.SCHEDULED, start_at__gte=now)
        elif scope == "today":
            qs = qs.filter(start_at__date=timezone.localdate())
        elif scope == "past":
            qs = qs.filter(end_at__lt=now)
        if params.get("mine") in ("1", "true", "True"):
            qs = qs.filter(Q(organizer=user) | Q(attendees__user=user))
        role = params.get("role")
        if role == "organizer":
            qs = qs.filter(organizer=user)
        elif role in ("required", "optional"):
            qs = qs.filter(attendees__user=user, attendees__attendance_type=role)
        if params.get("invited") == "pending":
            qs = qs.filter(
                attendees__user=user, attendees__invitation_status="pending",
                status=Meeting.Status.SCHEDULED,
            )
        if params.get("needs_minutes") in ("1", "true", "True"):
            qs = missing_minutes(qs)
        return qs.distinct()

    def perform_create(self, serializer):
        require(self.request.user, "meetings.add_meeting")
        serializer.save()

    def update(self, request, *args, **kwargs):
        require_editor(request.user, self.get_object())
        return super().update(request, *args, **kwargs)

    def perform_destroy(self, instance):
        require(self.request.user, "meetings.delete_meeting")
        instance.delete()

    # ----- dashboard -------------------------------------------------------
    @action(detail=False, methods=["get"])
    def stats(self, request):
        qs = visible_meetings(request.user)
        now = timezone.now()
        ids = qs.values("pk")
        user = request.user
        return Response({
            "total": qs.count(),
            "upcoming": qs.filter(status="scheduled", start_at__gte=now).count(),
            "today": qs.filter(start_at__date=timezone.localdate()).exclude(status="cancelled").count(),
            "completed": qs.filter(status="completed").count(),
            "cancelled": qs.filter(status="cancelled").count(),
            "missing_minutes": missing_minutes(qs).count(),
            "pending_action_items": Task.objects.filter(source_meeting__in=ids).exclude(status="done").count(),
            "my_pending_invitations": MeetingAttendee.objects.filter(
                user=user, invitation_status="pending", meeting__status="scheduled",
                meeting__in=ids,
            ).count(),
            "permissions": {
                "can_create": has_code(user, "meetings.add_meeting"),
                "can_view_reports": has_code(user, "meetings.view_reports"),
                "can_view_all": has_code(user, "meetings.view_all"),
            },
        })

    # ----- lifecycle -------------------------------------------------------
    # ----- reports, export, per-user summary -------------------------------
    @action(detail=False, methods=["get"])
    def reports(self, request):
        require(request.user, "meetings.view_reports")
        ids = list(self.filter_queryset(self.get_queryset()).values_list("pk", flat=True))
        base = Meeting.objects.filter(pk__in=ids)
        type_labels = dict(Meeting.Type.choices)

        by_type = [
            {"type": r["meeting_type"], "label": type_labels.get(r["meeting_type"], r["meeting_type"]),
             "count": r["count"]}
            for r in base.order_by().values("meeting_type").annotate(count=Count("id")).order_by("-count")
        ]
        by_department = [
            {"department": r["department__name"] or "No department", "count": r["count"]}
            for r in base.order_by().values("department__name").annotate(count=Count("id")).order_by("-count")
        ]
        by_organizer = [
            {"organizer": f"{r['organizer__first_name']} {r['organizer__last_name']}".strip(),
             "count": r["count"]}
            for r in base.order_by()
            .values("organizer__first_name", "organizer__last_name")
            .annotate(count=Count("id")).order_by("-count")
        ]
        attendance = {key: 0 for key, _ in MeetingAttendee.Attendance.choices}
        rows = (
            MeetingAttendee.objects.filter(meeting_id__in=ids).order_by()
            .values("attendance_status").annotate(count=Count("id"))
        )
        for r in rows:
            attendance[r["attendance_status"]] = r["count"]

        tasks = Task.objects.filter(source_meeting_id__in=ids)
        missing = missing_minutes(base)
        return Response({
            "total": len(ids),
            "held": base.filter(status=Meeting.Status.COMPLETED).count(),
            "completed": base.filter(status=Meeting.Status.COMPLETED).count(),
            "cancelled": base.filter(status=Meeting.Status.CANCELLED).count(),
            "rescheduled": base.filter(reschedule_count__gt=0).count(),
            "by_type": by_type,
            "by_department": by_department,
            "by_organizer": by_organizer,
            "attendance": attendance,
            "action_items": {
                "outstanding": tasks.exclude(status=Task.Status.DONE).count(),
                "completed": tasks.filter(status=Task.Status.DONE).count(),
            },
            "missing_minutes_count": missing.count(),
            "missing_minutes": list(missing.order_by("-start_at").values("id", "title", "start_at")[:100]),
        })

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        require(request.user, "meetings.view_reports")
        qs = self.filter_queryset(self.get_queryset())

        def safe(value):
            text = "" if value is None else str(value)
            return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="meetings.csv"'
        writer = csv.writer(response)
        writer.writerow([
            "Title", "Type", "Status", "Priority", "Date", "Start", "End", "Organizer",
            "Department", "Attendees", "Projects", "Location", "Reschedules",
        ])
        for m in qs:
            start, end = timezone.localtime(m.start_at), timezone.localtime(m.end_at)
            writer.writerow([safe(x) for x in [
                m.title, m.get_meeting_type_display(), m.get_status_display(), m.priority,
                start.strftime("%Y-%m-%d"), start.strftime("%H:%M"), end.strftime("%H:%M"),
                m.organizer.full_name, m.department.name if m.department else "",
                len(m.attendees.all()), ", ".join(p.name for p in m.projects.all()),
                m.location or m.online_url, m.reschedule_count,
            ]])
        return response

    @action(detail=False, methods=["get"], url_path="user-summary")
    def user_summary(self, request):
        try:
            uid = int(request.query_params.get("user", request.user.id))
        except (TypeError, ValueError):
            raise ValidationError({"user": "A numeric user id is required."})
        if uid != request.user.id and not can_read_module(request.user, "team"):
            raise PermissionDenied("Your role does not have access to this person's meetings.")
        qs = visible_meetings(request.user).filter(
            Q(organizer_id=uid) | Q(attendees__user_id=uid)
        ).distinct()
        ids = qs.values("pk")
        now = timezone.now()
        attendance = {key: 0 for key, _ in MeetingAttendee.Attendance.choices}
        rows = (
            MeetingAttendee.objects.filter(user_id=uid, meeting__in=ids).order_by()
            .values("attendance_status").annotate(count=Count("id"))
        )
        for r in rows:
            attendance[r["attendance_status"]] = r["count"]
        return Response({
            "upcoming": qs.filter(status="scheduled", start_at__gte=now).count(),
            "past": qs.filter(end_at__lt=now).count(),
            "organized": qs.filter(organizer_id=uid).count(),
            "attendance": attendance,
            "outstanding_action_items": Task.objects.filter(
                assignee_id=uid, source_meeting__in=ids
            ).exclude(status="done").count(),
        })

    # ----- lookups and cross-meeting action items --------------------------
    @action(detail=False, methods=["get"])
    def lookups(self, request):
        from django.contrib.auth import get_user_model

        from apps.organization.models import Department
        from apps.projects.models import Project

        users = []
        qs = get_user_model().objects.filter(is_active=True).select_related(
            "employee_profile__department"
        ).order_by("first_name", "last_name")
        for u in qs:
            profile = getattr(u, "employee_profile", None)
            users.append({
                "id": u.id,
                "name": u.full_name,
                "job_title": profile.job_title if profile else "",
                "department": profile.department.name if profile and profile.department else "",
            })
        projects = []
        if can_read_module(request.user, "projects"):
            projects = list(Project.objects.order_by("name").values("id", "name"))
        return Response({
            "users": users,
            "departments": list(Department.objects.order_by("name").values("id", "name")),
            "projects": projects,
        })

    @action(detail=False, methods=["get"], url_path="action-items")
    def all_action_items(self, request):
        ids = visible_meetings(request.user).values("pk")
        qs = (
            Task.objects.filter(source_meeting__in=ids)
            .select_related("project", "assignee", "phase", "module", "source_meeting")
            .annotate(comment_count=Count("comments"))
            .order_by("due_date", "-created_at")
        )
        params = request.query_params
        if params.get("mine") in ("1", "true", "True"):
            qs = qs.filter(assignee=request.user)
        if params.get("open") in ("1", "true", "True"):
            qs = qs.exclude(status=Task.Status.DONE)
        page = self.paginate_queryset(qs)
        data = TaskSerializer(page, many=True, context=self.get_serializer_context()).data
        return self.get_paginated_response(data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        meeting = self.get_object()
        require(request.user, "meetings.cancel_meeting")
        require_editor(request.user, meeting)
        if meeting.status != Meeting.Status.SCHEDULED:
            raise ValidationError("Only scheduled meetings can be cancelled.")
        meeting.status = Meeting.Status.CANCELLED
        meeting.cancelled_reason = str(request.data.get("reason", ""))[:255]
        meeting.cancelled_at = timezone.now()
        meeting.save()
        log_activity(
            meeting, MeetingActivity.Action.CANCELLED, "Meeting cancelled", request.user,
            {"reason": meeting.cancelled_reason},
        )
        notify(
            meeting_recipients(meeting), "cancelled", f"{meeting.title} was cancelled",
            meeting=meeting, exclude=request.user,
        )
        return Response(self.get_serializer(meeting).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        meeting = self.get_object()
        require_editor(request.user, meeting)
        if meeting.status != Meeting.Status.SCHEDULED:
            raise ValidationError("Only scheduled meetings can be completed.")
        meeting.status = Meeting.Status.COMPLETED
        meeting.completed_at = timezone.now()
        meeting.save()
        log_activity(meeting, MeetingActivity.Action.COMPLETED, "Meeting completed", request.user)
        return Response(self.get_serializer(meeting).data)

    @action(detail=True, methods=["post"])
    def respond(self, request, pk=None):
        meeting = self.get_object()
        answer = request.data.get("response")
        if answer not in ("accepted", "declined"):
            raise ValidationError({"response": "Use 'accepted' or 'declined'."})
        if meeting.status != Meeting.Status.SCHEDULED:
            raise ValidationError("You can only respond to scheduled meetings.")
        invite = MeetingAttendee.objects.filter(meeting=meeting, user=request.user).first()
        if invite is None:
            raise PermissionDenied("You are not invited to this meeting.")
        invite.invitation_status = answer
        invite.responded_at = timezone.now()
        invite.save()
        return Response(self.get_serializer(self.get_object()).data)

    # ----- attendees -------------------------------------------------------
    @action(detail=True, methods=["post"], url_path="attendees")
    def add_attendee(self, request, pk=None):
        meeting = self.get_object()
        require(request.user, "meetings.manage_attendees")
        require_editor(request.user, meeting)
        ser = MeetingAttendeeSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        user = ser.validated_data["user"]
        if MeetingAttendee.objects.filter(meeting=meeting, user=user).exists():
            raise ValidationError({"user": "This person is already invited."})
        attendee = ser.save(meeting=meeting)
        log_activity(
            meeting, MeetingActivity.Action.ATTENDEE_ADDED,
            f"{user.full_name} added as {attendee.attendance_type} attendee", request.user,
        )
        notify(
            [user], "invitation",
            f"You are invited to {meeting.title} on {fmt_when(meeting.start_at)}",
            meeting=meeting, exclude=request.user,
        )
        return Response(MeetingAttendeeSerializer(attendee).data, status=201)

    @action(detail=True, methods=["patch", "delete"], url_path=r"attendees/(?P<user_id>\d+)")
    def attendee(self, request, pk=None, user_id=None):
        meeting = self.get_object()
        require(request.user, "meetings.manage_attendees")
        require_editor(request.user, meeting)
        attendee = get_object_or_404(MeetingAttendee, meeting=meeting, user_id=user_id)
        if request.method == "DELETE":
            name = attendee.user.full_name
            attendee.delete()
            log_activity(
                meeting, MeetingActivity.Action.ATTENDEE_REMOVED, f"{name} removed", request.user,
            )
            return Response(status=204)
        ser = MeetingAttendeeSerializer(attendee, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        if "user" in ser.validated_data and ser.validated_data["user"] != attendee.user:
            raise ValidationError({"user": "Remove and re-invite to change the person."})
        ser.save()
        return Response(ser.data)

    # ----- minutes, activity, action items ---------------------------------
    @action(detail=True, methods=["get", "put"])
    def minutes(self, request, pk=None):
        meeting = self.get_object()
        if request.method == "GET":
            obj = MeetingMinutes.objects.filter(meeting=meeting).select_related("updated_by").first()
            if obj is None:
                blank = {f: "" for f in MINUTES_FIELDS}
                return Response({**blank, "updated_by_name": "", "updated_at": None})
            return Response(MeetingMinutesSerializer(obj).data)
        require(request.user, "meetings.record_minutes")
        if meeting.status == Meeting.Status.CANCELLED:
            raise ValidationError("A cancelled meeting can't have minutes.")
        obj, _ = MeetingMinutes.objects.get_or_create(meeting=meeting)
        ser = MeetingMinutesSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save(updated_by=request.user)
        log_activity(meeting, MeetingActivity.Action.MINUTES_UPDATED, "Minutes updated", request.user)
        return Response(ser.data)

    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        meeting = self.get_object()
        rows = meeting.activities.select_related("actor")[:100]
        return Response(MeetingActivitySerializer(rows, many=True).data)

    @action(detail=True, methods=["get", "post"], url_path="action-items")
    def action_items(self, request, pk=None):
        meeting = self.get_object()
        ctx = self.get_serializer_context()
        if request.method == "GET":
            tasks = (
                Task.objects.filter(source_meeting=meeting)
                .select_related("project", "assignee", "phase", "module", "source_meeting")
                .annotate(comment_count=Count("comments"))
                .order_by("due_date", "-created_at")
            )
            return Response(TaskSerializer(tasks, many=True, context=ctx).data)
        require(request.user, "meetings.manage_actions")
        ser = ActionItemInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        task = create_action_item(meeting, request.user, **ser.validated_data)
        return Response(TaskSerializer(task, context=ctx).data, status=201)


class AgendaItemViewSet(viewsets.ModelViewSet):
    serializer_class = MeetingAgendaItemSerializer
    permission_classes = [MeetingsAccess]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["meeting"]

    def get_queryset(self):
        return MeetingAgendaItem.objects.filter(
            meeting__in=visible_meetings(self.request.user).values("pk")
        ).select_related("presenter", "meeting")

    def perform_create(self, serializer):
        meeting = serializer.validated_data["meeting"]
        require_editor(self.request.user, meeting)
        extra = {}
        if "order" not in self.request.data:
            top = meeting.agenda_items.aggregate(m=Max("order"))["m"] or 0
            extra["order"] = top + 1
        serializer.save(**extra)

    def perform_update(self, serializer):
        item = serializer.instance
        require_editor(self.request.user, item.meeting)
        if serializer.validated_data.get("meeting", item.meeting) != item.meeting:
            raise ValidationError({"meeting": "An agenda item can't move to another meeting."})
        serializer.save()

    def perform_destroy(self, instance):
        require_editor(self.request.user, instance.meeting)
        instance.delete()

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        try:
            meeting_id = int(request.data.get("meeting"))
        except (TypeError, ValueError):
            raise ValidationError({"meeting": "A meeting id is required."})
        meeting = get_object_or_404(visible_meetings(request.user), pk=meeting_id)
        require_editor(request.user, meeting)
        ids = request.data.get("order")
        current = list(meeting.agenda_items.values_list("id", flat=True))
        if not isinstance(ids, list) or sorted(ids) != sorted(current):
            raise ValidationError({"order": "Send every agenda item id exactly once."})
        with transaction.atomic():
            for position, pk in enumerate(ids, 1):
                MeetingAgendaItem.objects.filter(pk=pk, meeting=meeting).update(order=position)
        items = meeting.agenda_items.select_related("presenter")
        return Response(MeetingAgendaItemSerializer(items, many=True, context={"request": request}).data)


class AttachmentViewSet(
    mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin, viewsets.GenericViewSet,
):
    serializer_class = MeetingAttachmentSerializer
    permission_classes = [MeetingsAccess]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["meeting", "kind"]

    def get_queryset(self):
        return MeetingAttachment.objects.filter(
            meeting__in=visible_meetings(self.request.user).values("pk")
        ).select_related("uploaded_by", "meeting")

    def perform_create(self, serializer):
        require(self.request.user, "meetings.upload_documents")
        upload = serializer.validated_data["file"]
        original = os.path.basename(upload.name)[:255]
        upload.name = f"{uuid.uuid4().hex}{os.path.splitext(original)[1].lower()}"
        serializer.save(
            file=upload, original_name=original, size=upload.size,
            content_type=(upload.content_type or "")[:100], uploaded_by=self.request.user,
        )

    def perform_destroy(self, instance):
        user = self.request.user
        require(user, "meetings.upload_documents")
        if instance.uploaded_by_id != user.id:
            require_editor(user, instance.meeting)
        instance.file.delete(save=False)
        instance.delete()

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        attachment = self.get_object()
        return FileResponse(
            attachment.file.open("rb"), as_attachment=True, filename=attachment.original_name
        )

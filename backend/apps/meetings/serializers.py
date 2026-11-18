import os
import zoneinfo

from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers

from apps.accounts.permissions import has_code
from apps.projects.models import Project

from .access import can_edit_meeting, visible_meetings
from .models import (
    Meeting, MeetingActivity, MeetingAgendaItem, MeetingAttachment,
    MeetingAttendee, MeetingMinutes,
)
from .services import fmt_when, log_activity, meeting_recipients, notify

User = get_user_model()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_UPLOADS = {  # extension -> allowed leading bytes (None = text, must not contain NUL)
    ".pdf": (b"%PDF",),
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".docx": (b"PK\x03\x04",),
    ".xlsx": (b"PK\x03\x04",),
    ".pptx": (b"PK\x03\x04",),
    ".doc": (b"\xd0\xcf\x11\xe0",),
    ".xls": (b"\xd0\xcf\x11\xe0",),
    ".ppt": (b"\xd0\xcf\x11\xe0",),
    ".txt": None,
    ".csv": None,
}


def _name(user):
    return user.full_name if user else ""


def _check_visible(serializer, meeting):
    request = serializer.context["request"]
    if not visible_meetings(request.user).filter(pk=meeting.pk).exists():
        raise serializers.ValidationError("Meeting not found.")
    return meeting


class MeetingAttendeeSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    job_title = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()

    class Meta:
        model = MeetingAttendee
        fields = [
            "id", "user", "user_name", "job_title", "department", "attendance_type",
            "invitation_status", "attendance_status", "responded_at",
        ]
        read_only_fields = ["invitation_status", "responded_at"]

    def get_user_name(self, obj):
        return _name(obj.user)

    def get_job_title(self, obj):
        profile = getattr(obj.user, "employee_profile", None)
        return profile.job_title if profile else ""

    def get_department(self, obj):
        profile = getattr(obj.user, "employee_profile", None)
        return profile.department.name if profile and profile.department else ""


class MeetingAgendaItemSerializer(serializers.ModelSerializer):
    presenter_name = serializers.SerializerMethodField()

    class Meta:
        model = MeetingAgendaItem
        fields = [
            "id", "meeting", "title", "description", "presenter", "presenter_name",
            "duration_minutes", "order", "is_completed",
        ]

    def get_presenter_name(self, obj):
        return _name(obj.presenter)

    def validate_meeting(self, meeting):
        return _check_visible(self, meeting)


class MeetingMinutesSerializer(serializers.ModelSerializer):
    updated_by_name = serializers.SerializerMethodField()

    class Meta:
        model = MeetingMinutes
        fields = [
            "summary", "topics_discussed", "decisions", "challenges", "recommendations",
            "next_steps", "updated_by_name", "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def get_updated_by_name(self, obj):
        return _name(obj.updated_by)


class MeetingAttachmentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)
    uploaded_by_name = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = MeetingAttachment
        fields = [
            "id", "meeting", "title", "kind", "file", "original_name", "size", "content_type",
            "uploaded_by_name", "uploaded_at", "download_url",
        ]
        read_only_fields = ["original_name", "size", "content_type", "uploaded_at"]

    def get_uploaded_by_name(self, obj):
        return _name(obj.uploaded_by)

    def get_download_url(self, obj):
        return f"/api/v1/meeting-attachments/{obj.pk}/download/"

    def validate_meeting(self, meeting):
        return _check_visible(self, meeting)

    def validate_file(self, f):
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in ALLOWED_UPLOADS:
            raise serializers.ValidationError("This file type is not allowed.")
        if f.size == 0:
            raise serializers.ValidationError("The file is empty.")
        if f.size > MAX_UPLOAD_BYTES:
            raise serializers.ValidationError("Files can be at most 10 MB.")
        head = f.read(2048)
        f.seek(0)
        signatures = ALLOWED_UPLOADS[ext]
        if signatures is None:
            if b"\x00" in head:
                raise serializers.ValidationError("The file contents don't match its type.")
        elif not any(head.startswith(sig) for sig in signatures):
            raise serializers.ValidationError("The file contents don't match its type.")
        return f


class MeetingActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()
    action_label = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = MeetingActivity
        fields = ["id", "action", "action_label", "summary", "details", "actor_name", "created_at"]

    def get_actor_name(self, obj):
        return _name(obj.actor)


class InviteeInputSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))
    attendance_type = serializers.ChoiceField(
        choices=MeetingAttendee.AttendanceType.choices, default="required"
    )


class AgendaInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    presenter = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), required=False, allow_null=True
    )
    duration_minutes = serializers.IntegerField(required=False, allow_null=True, min_value=1)


class ActionItemInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    assignee = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), required=False, allow_null=True
    )
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), required=False, allow_null=True
    )
    due_date = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Project.Priority.choices, default="medium")


class MeetingSerializer(serializers.ModelSerializer):
    organizer_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    project_list = serializers.SerializerMethodField()
    attendees = MeetingAttendeeSerializer(many=True, read_only=True)
    agenda_items = MeetingAgendaItemSerializer(many=True, read_only=True)
    action_item_count = serializers.IntegerField(read_only=True, default=0)
    my_invitation_status = serializers.SerializerMethodField()
    my_role = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    invitees = InviteeInputSerializer(many=True, write_only=True, required=False)
    agenda = AgendaInputSerializer(many=True, write_only=True, required=False)

    class Meta:
        model = Meeting
        fields = [
            "id", "title", "description", "meeting_type", "status", "priority",
            "start_at", "end_at", "timezone", "location", "online_url",
            "organizer", "organizer_name", "department", "department_name",
            "projects", "project_list", "attendees", "agenda_items", "action_item_count",
            "reschedule_count", "cancelled_reason", "cancelled_at", "completed_at",
            "my_invitation_status", "my_role", "can_edit", "can_cancel", "can_delete",
            "invitees", "agenda", "created_by", "created_at", "updated_at",
        ]
        read_only_fields = [
            "status", "reschedule_count", "cancelled_reason", "cancelled_at", "completed_at",
            "created_by", "created_at", "updated_at",
        ]
        extra_kwargs = {"organizer": {"required": False}}

    def _user(self):
        return self.context["request"].user

    def get_organizer_name(self, obj):
        return _name(obj.organizer)

    def get_project_list(self, obj):
        return [{"id": p.id, "name": p.name} for p in obj.projects.all()]

    def get_my_invitation_status(self, obj):
        uid = self._user().id
        return next((a.invitation_status for a in obj.attendees.all() if a.user_id == uid), "")

    def get_my_role(self, obj):
        user = self._user()
        if obj.organizer_id == user.id:
            return "organizer"
        invite = next((a for a in obj.attendees.all() if a.user_id == user.id), None)
        return invite.attendance_type if invite else ""

    def get_can_edit(self, obj):
        return can_edit_meeting(self._user(), obj)

    def get_can_cancel(self, obj):
        user = self._user()
        return (
            obj.status == Meeting.Status.SCHEDULED
            and has_code(user, "meetings.cancel_meeting")
            and can_edit_meeting(user, obj)
        )

    def get_can_delete(self, obj):
        return has_code(self._user(), "meetings.delete_meeting")

    def validate_timezone(self, value):
        try:
            zoneinfo.ZoneInfo(value)
        except Exception:
            raise serializers.ValidationError("Unknown time zone.")
        return value

    def validate(self, attrs):
        inst = self.instance
        user = self._user()
        start = attrs.get("start_at", inst.start_at if inst else None)
        end = attrs.get("end_at", inst.end_at if inst else None)
        if start and end and end <= start:
            raise serializers.ValidationError({"end_at": "End time must be after the start time."})

        organizer = attrs.get("organizer")
        if organizer and organizer != (inst.organizer if inst else user):
            if not has_code(user, "meetings.edit_all"):
                raise serializers.ValidationError(
                    {"organizer": "Only a meetings administrator can set another organizer."}
                )

        if inst:
            if "invitees" in attrs or "agenda" in attrs:
                raise serializers.ValidationError(
                    "Use the attendees and agenda endpoints to change these after creation."
                )
            if inst.status == Meeting.Status.CANCELLED:
                raise serializers.ValidationError("A cancelled meeting can't be edited.")
        else:
            ids = [i["user"].id for i in attrs.get("invitees", [])]
            if len(ids) != len(set(ids)):
                raise serializers.ValidationError({"invitees": "Each person can only be invited once."})
        return attrs

    @transaction.atomic
    def create(self, validated):
        request = self.context["request"]
        invitees = validated.pop("invitees", [])
        agenda = validated.pop("agenda", [])
        projects = validated.pop("projects", [])
        validated.setdefault("organizer", request.user)
        meeting = Meeting.objects.create(created_by=request.user, **validated)
        meeting.projects.set(projects)
        MeetingAttendee.objects.bulk_create([
            MeetingAttendee(meeting=meeting, user=i["user"], attendance_type=i["attendance_type"])
            for i in invitees
        ])
        MeetingAgendaItem.objects.bulk_create([
            MeetingAgendaItem(
                meeting=meeting, title=a["title"], description=a["description"],
                presenter=a.get("presenter"), duration_minutes=a.get("duration_minutes"), order=n,
            )
            for n, a in enumerate(agenda, 1)
        ])
        log_activity(meeting, MeetingActivity.Action.CREATED, f"Meeting created: {meeting.title}", request.user)
        if invitees:
            log_activity(
                meeting, MeetingActivity.Action.ATTENDEE_ADDED,
                f"{len(invitees)} attendee(s) invited", request.user,
            )
            notify(
                [i["user"] for i in invitees], "invitation",
                f"You are invited to {meeting.title} on {fmt_when(meeting.start_at)}",
                meeting=meeting, exclude=request.user,
            )
        return meeting

    @transaction.atomic
    def update(self, instance, validated):
        request = self.context["request"]
        projects = validated.pop("projects", None)
        old_start, old_end = instance.start_at, instance.end_at
        old_place = (instance.location, instance.online_url)
        instance = super().update(instance, validated)
        if projects is not None:
            instance.projects.set(projects)
        if instance.start_at != old_start or instance.end_at != old_end:
            instance.reschedule_count += 1
            instance.save(update_fields=["reschedule_count"])
            log_activity(
                instance, MeetingActivity.Action.RESCHEDULED, "Meeting rescheduled", request.user,
                {
                    "from": [old_start.isoformat(), old_end.isoformat()],
                    "to": [instance.start_at.isoformat(), instance.end_at.isoformat()],
                },
            )
        else:
            log_activity(instance, MeetingActivity.Action.UPDATED, "Meeting details updated", request.user)
        people = meeting_recipients(instance)
        if instance.start_at != old_start or instance.end_at != old_end:
            notify(
                people, "rescheduled",
                f"{instance.title} was rescheduled to {fmt_when(instance.start_at)}",
                meeting=instance, exclude=request.user,
            )
        elif (instance.location, instance.online_url) != old_place:
            notify(
                people, "location_changed", f"Location or link changed for {instance.title}",
                meeting=instance, exclude=request.user,
            )
        else:
            notify(
                people, "updated", f"{instance.title} was updated",
                meeting=instance, exclude=request.user,
            )
        return instance

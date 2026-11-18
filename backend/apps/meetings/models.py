from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.projects.models import Project


class Meeting(models.Model):
    class Type(models.TextChoices):
        INTERNAL = "internal", "Internal Meeting"
        TECHNICAL = "technical", "Technical Meeting"
        PROJECT_REVIEW = "project_review", "Project Review"
        CLIENT = "client", "Client Meeting"
        MANAGEMENT = "management", "Management Meeting"
        PLANNING = "planning", "Planning Meeting"
        TRAINING = "training", "Training"
        PERFORMANCE_REVIEW = "performance_review", "Performance Review"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    meeting_type = models.CharField(max_length=20, choices=Type.choices, default=Type.INTERNAL)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    priority = models.CharField(
        max_length=20, choices=Project.Priority.choices, default=Project.Priority.MEDIUM
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    timezone = models.CharField(max_length=64, default="Africa/Nairobi", help_text="IANA name, used for display.")
    location = models.CharField(max_length=255, blank=True)
    online_url = models.URLField(blank=True)
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="organized_meetings"
    )
    department = models.ForeignKey(
        "organization.Department", null=True, blank=True, on_delete=models.SET_NULL, related_name="meetings"
    )
    projects = models.ManyToManyField(Project, blank=True, related_name="meetings")
    attendees_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="MeetingAttendee", related_name="meetings"
    )
    reschedule_count = models.PositiveSmallIntegerField(default=0)
    cancelled_reason = models.CharField(max_length=255, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_at"]
        indexes = [models.Index(fields=["start_at"]), models.Index(fields=["status", "start_at"])]

    def clean(self):
        if self.start_at and self.end_at and self.end_at <= self.start_at:
            raise ValidationError({"end_at": "End time must be after the start time."})

    def __str__(self):
        return self.title


class MeetingAttendee(models.Model):
    class AttendanceType(models.TextChoices):
        REQUIRED = "required", "Required"
        OPTIONAL = "optional", "Optional"

    class Invitation(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    class Attendance(models.TextChoices):
        NOT_RECORDED = "not_recorded", "Not recorded"
        ATTENDED = "attended", "Attended"
        ABSENT = "absent", "Absent"
        EXCUSED = "excused", "Excused"

    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="attendees")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="meeting_invites")
    attendance_type = models.CharField(max_length=10, choices=AttendanceType.choices, default=AttendanceType.REQUIRED)
    invitation_status = models.CharField(max_length=10, choices=Invitation.choices, default=Invitation.PENDING)
    attendance_status = models.CharField(max_length=15, choices=Attendance.choices, default=Attendance.NOT_RECORDED)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ["meeting", "user"]
        ordering = ["attendance_type", "user__first_name"]


class MeetingAgendaItem(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="agenda_items")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    presenter = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    duration_minutes = models.PositiveSmallIntegerField(null=True, blank=True)
    order = models.PositiveSmallIntegerField(default=1)
    is_completed = models.BooleanField(default=False)

    class Meta:
        ordering = ["meeting_id", "order", "id"]


class MeetingMinutes(models.Model):
    meeting = models.OneToOneField(Meeting, on_delete=models.CASCADE, related_name="minutes")
    summary = models.TextField(blank=True)
    topics_discussed = models.TextField(blank=True)
    decisions = models.TextField(blank=True)
    challenges = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)
    next_steps = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)


class MeetingAttachment(models.Model):
    class Kind(models.TextChoices):
        AGENDA = "agenda", "Agenda"
        REPORT = "report", "Report"
        PRESENTATION = "presentation", "Presentation"
        SUPPORTING = "supporting", "Supporting document"

    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField(max_length=150)
    kind = models.CharField(max_length=15, choices=Kind.choices, default=Kind.SUPPORTING)
    file = models.FileField(upload_to="meeting_documents/%Y/%m/")
    original_name = models.CharField(max_length=255)
    size = models.PositiveIntegerField()
    content_type = models.CharField(max_length=100, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]


class MeetingActivity(models.Model):
    class Action(models.TextChoices):
        CREATED = "created", "Meeting created"
        UPDATED = "updated", "Meeting updated"
        RESCHEDULED = "rescheduled", "Meeting rescheduled"
        ATTENDEE_ADDED = "attendee_added", "Attendee added"
        ATTENDEE_REMOVED = "attendee_removed", "Attendee removed"
        CANCELLED = "cancelled", "Meeting cancelled"
        MINUTES_UPDATED = "minutes_updated", "Minutes updated"
        ACTION_CREATED = "action_created", "Action item created"
        COMPLETED = "completed", "Meeting completed"

    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="activities")
    action = models.CharField(max_length=20, choices=Action.choices)
    summary = models.CharField(max_length=255)
    details = models.JSONField(null=True, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Meeting activities"

class MeetingNotification(models.Model):
    class Kind(models.TextChoices):
        INVITATION = "invitation", "Meeting invitation"
        UPDATED = "updated", "Meeting updated"
        RESCHEDULED = "rescheduled", "Meeting rescheduled"
        CANCELLED = "cancelled", "Meeting cancelled"
        LOCATION_CHANGED = "location_changed", "Location or link changed"
        REMINDER = "reminder", "Meeting reminder"
        ACTION_ASSIGNED = "action_assigned", "Action item assigned"
        ACTION_DUE = "action_due", "Action item due soon"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="meeting_notifications"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    message = models.CharField(max_length=255)
    meeting = models.ForeignKey(
        Meeting, null=True, blank=True, on_delete=models.CASCADE, related_name="notifications"
    )
    task = models.ForeignKey(
        "projects.Task", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    dedupe_key = models.CharField(max_length=120, null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "dedupe_key"], name="uniq_meeting_notification_dedupe"
            )
        ]

    def __str__(self):
        return f"{self.get_kind_display()} for {self.user}"

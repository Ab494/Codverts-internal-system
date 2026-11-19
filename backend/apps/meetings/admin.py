from django.contrib import admin

from .models import (
    Meeting, MeetingActivity, MeetingAgendaItem, MeetingAttachment,
    MeetingAttendee, MeetingMinutes, MeetingNotification,
)


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ["title", "meeting_type", "status", "start_at", "organizer"]
    list_filter = ["status", "meeting_type"]
    search_fields = ["title", "organizer__email"]


for model in (
    MeetingAttendee, MeetingAgendaItem, MeetingMinutes, MeetingAttachment,
    MeetingActivity, MeetingNotification,
):
    admin.site.register(model)

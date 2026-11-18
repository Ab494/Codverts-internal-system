from django.db.models import Q

from apps.accounts.permissions import has_code

from .models import Meeting


def visible_meetings(user):
    """Meetings this user may see: all with meetings.view_all, otherwise own or invited."""
    qs = Meeting.objects.all()
    if has_code(user, "meetings.view_all"):
        return qs
    return qs.filter(Q(organizer=user) | Q(attendees__user=user)).distinct()


def can_edit_meeting(user, meeting):
    return has_code(user, "meetings.edit_all") or (
        has_code(user, "meetings.edit_own") and meeting.organizer_id == user.id
    )

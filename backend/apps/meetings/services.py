from django.db import transaction
from django.utils import timezone

from apps.projects.models import Task

from .models import MeetingActivity, MeetingNotification


def fmt_when(dt):
    return timezone.localtime(dt).strftime("%d %b %Y, %H:%M")


def fmt_delta(minutes):
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours = round(minutes / 60)
    return f"{hours} hour{'s' if hours != 1 else ''}"


def log_activity(meeting, action, summary, actor=None, details=None):
    return MeetingActivity.objects.create(
        meeting=meeting, action=action, summary=summary[:255], actor=actor, details=details
    )


def meeting_recipients(meeting):
    """Organizer plus everyone invited who has not declined."""
    users = [meeting.organizer]
    users += [a.user for a in meeting.attendees.all() if a.invitation_status != "declined"]
    return users


def notify(users, kind, message, *, meeting=None, task=None, dedupe_key=None, exclude=None):
    """In-app notifications. A dedupe_key makes repeat calls harmless. Returns the new rows."""
    created, seen = [], set()
    for user in users:
        if user is None or user.pk in seen or (exclude is not None and user.pk == exclude.pk):
            continue
        seen.add(user.pk)
        fields = {"kind": kind, "message": message[:255], "meeting": meeting, "task": task}
        if dedupe_key:
            obj, was_created = MeetingNotification.objects.get_or_create(
                user=user, dedupe_key=dedupe_key, defaults=fields
            )
            if was_created:
                created.append(obj)
        else:
            created.append(MeetingNotification.objects.create(user=user, **fields))
    return created


@transaction.atomic
def create_action_item(meeting, actor, *, title, description="", assignee=None,
                       project=None, due_date=None, priority="medium"):
    """Action items are ordinary Tasks that point back at their source meeting."""
    task = Task.objects.create(
        project=project, source_meeting=meeting, title=title, description=description,
        assignee=assignee, created_by=actor, priority=priority, due_date=due_date,
    )
    log_activity(
        meeting, MeetingActivity.Action.ACTION_CREATED,
        f"Action item created: {title}", actor, {"task": task.id},
    )
    notify(
        [assignee], "action_assigned", f"You were assigned an action item: {title}",
        meeting=meeting, task=task, exclude=actor,
    )
    return task

from django.db import transaction

from apps.projects.models import Task

from .models import MeetingActivity


def log_activity(meeting, action, summary, actor=None, details=None):
    return MeetingActivity.objects.create(
        meeting=meeting, action=action, summary=summary[:255], actor=actor, details=details
    )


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
    return task

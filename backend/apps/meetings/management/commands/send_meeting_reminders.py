from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.meetings.models import Meeting
from apps.meetings.services import fmt_delta, meeting_recipients, notify
from apps.projects.models import Task


class Command(BaseCommand):
    help = (
        "Create in-app reminders for upcoming meetings and due action items. "
        "Safe to run repeatedly: each reminder is created once."
    )

    def handle(self, *args, **options):
        intervals = sorted(getattr(settings, "MEETING_REMINDER_MINUTES", (1440, 60, 30)))
        now = timezone.now()
        sent = 0

        meetings = (
            Meeting.objects.filter(
                status=Meeting.Status.SCHEDULED,
                start_at__gt=now,
                start_at__lte=now + timedelta(minutes=max(intervals)),
            )
            .select_related("organizer")
            .prefetch_related("attendees__user")
        )
        for m in meetings:
            left = (m.start_at - now).total_seconds() / 60
            interval = min(i for i in intervals if left <= i)
            key = f"reminder:{m.pk}:{interval}:{int(m.start_at.timestamp())}"
            sent += len(notify(
                meeting_recipients(m), "reminder", f"{m.title} starts in {fmt_delta(left)}",
                meeting=m, dedupe_key=key,
            ))

        today = timezone.localdate()
        tasks = (
            Task.objects.filter(
                source_meeting__isnull=False, assignee__isnull=False,
                due_date__gte=today, due_date__lte=today + timedelta(days=1),
            )
            .exclude(status=Task.Status.DONE)
            .select_related("assignee", "source_meeting")
        )
        for t in tasks:
            key = f"action_due:{t.pk}:{t.due_date.isoformat()}"
            sent += len(notify(
                [t.assignee], "action_due", f"Action item due {t.due_date:%d %b}: {t.title}",
                meeting=t.source_meeting, task=t, dedupe_key=key,
            ))

        self.stdout.write(f"Created {sent} notification(s).")

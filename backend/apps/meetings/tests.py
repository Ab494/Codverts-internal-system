import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, RolePermission
from apps.clients.models import Client
from apps.projects.models import Project, Task

from .models import Meeting, MeetingActivity, MeetingAttendee

User = get_user_model()
H = {"HTTP_HOST": "127.0.0.1"}
MEETINGS = "/api/v1/meetings/"
AGENDA = "/api/v1/meeting-agenda/"
ATTACH = "/api/v1/meeting-attachments/"
TASKS = "/api/v1/tasks/"

ALL = [
    "meetings.access", "meetings.view_all", "meetings.add_meeting", "meetings.edit_own",
    "meetings.edit_all", "meetings.cancel_meeting", "meetings.delete_meeting",
    "meetings.manage_attendees", "meetings.record_minutes", "meetings.manage_actions",
    "meetings.upload_documents", "meetings.view_reports",
]


def rows(response):
    data = response.json()
    return data["results"] if isinstance(data, dict) else data


def make_user(email, role_name, codes):
    role = Role.objects.create(name=role_name)
    for code in codes:
        RolePermission.objects.create(role=role, code=code)
    user = User.objects.create_user(email=email, password="x")
    user.roles.add(role)
    return user


class MeetingTestBase(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.pm = make_user("pm@test.local", "Mtg PM", ALL)
        self.dev = make_user("dev@test.local", "Mtg Dev", ["meetings.access", "tasks.access"])
        self.dev2 = make_user("dev2@test.local", "Mtg Dev Two", ["meetings.access"])
        self.bystander = make_user("by@test.local", "Mtg Bystander", ["meetings.access"])
        self.outsider = make_user("out@test.local", "Mtg Outsider", [])
        self.project = Project.objects.create(name="POS", client=Client.objects.create(name="Acme"))

    def as_(self, user):
        self.api.force_authenticate(user=user)

    def payload(self, **extra):
        start = timezone.now() + timedelta(days=1)
        data = {
            "title": "Sprint planning",
            "meeting_type": "planning",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
            "invitees": [
                {"user": self.dev.id, "attendance_type": "required"},
                {"user": self.dev2.id, "attendance_type": "optional"},
            ],
            "agenda": [{"title": "Review backlog", "duration_minutes": 20}, {"title": "Assign work"}],
        }
        data.update(extra)
        return data

    def create(self, **extra):
        self.as_(self.pm)
        r = self.api.post(MEETINGS, self.payload(**extra), format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()


class MeetingCrudTests(MeetingTestBase):
    def test_create_with_attendees_and_agenda_without_project(self):
        m = self.create()
        self.assertEqual(len(m["attendees"]), 2)
        self.assertEqual([a["order"] for a in m["agenda_items"]], [1, 2])
        self.assertEqual(m["projects"], [])
        self.assertEqual(m["organizer"], self.pm.id)
        self.assertEqual(m["status"], "scheduled")
        self.assertTrue(MeetingActivity.objects.filter(meeting_id=m["id"], action="created").exists())

    def test_project_is_optional_but_linkable(self):
        m = self.create(projects=[self.project.id])
        self.assertEqual(m["projects"], [self.project.id])
        self.assertEqual(m["project_list"][0]["name"], "POS")

    def test_end_before_start_is_rejected(self):
        self.as_(self.pm)
        start = timezone.now() + timedelta(days=1)
        data = self.payload(end_at=(start - timedelta(hours=1)).isoformat(), start_at=start.isoformat())
        r = self.api.post(MEETINGS, data, format="json", **H)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Meeting.objects.count(), 0)

    def test_invalid_timezone_is_rejected(self):
        self.as_(self.pm)
        r = self.api.post(MEETINGS, self.payload(timezone="Mars/Olympus"), format="json", **H)
        self.assertEqual(r.status_code, 400)

    def test_duplicate_invitee_is_rejected(self):
        self.as_(self.pm)
        dup = [{"user": self.dev.id}, {"user": self.dev.id}]
        r = self.api.post(MEETINGS, self.payload(invitees=dup), format="json", **H)
        self.assertEqual(r.status_code, 400)

    def test_create_requires_permission(self):
        self.as_(self.dev)
        r = self.api.post(MEETINGS, self.payload(), format="json", **H)
        self.assertEqual(r.status_code, 403)

    def test_delete_requires_permission(self):
        m = self.create()
        self.as_(self.dev)
        self.assertEqual(self.api.delete(f"{MEETINGS}{m['id']}/", **H).status_code, 403)
        self.as_(self.pm)
        self.assertEqual(self.api.delete(f"{MEETINGS}{m['id']}/", **H).status_code, 204)

    def test_reschedule_counts_and_logs(self):
        m = self.create()
        start = timezone.now() + timedelta(days=2)
        r = self.api.patch(
            f"{MEETINGS}{m['id']}/",
            {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=2)).isoformat()},
            format="json", **H,
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["reschedule_count"], 1)
        self.assertTrue(MeetingActivity.objects.filter(meeting_id=m["id"], action="rescheduled").exists())

    def test_cancel_logs_and_locks_the_meeting(self):
        m = self.create()
        self.as_(self.dev)
        self.assertEqual(self.api.post(f"{MEETINGS}{m['id']}/cancel/", {}, format="json", **H).status_code, 403)
        self.as_(self.pm)
        r = self.api.post(f"{MEETINGS}{m['id']}/cancel/", {"reason": "Clash"}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "cancelled")
        self.assertTrue(MeetingActivity.objects.filter(meeting_id=m["id"], action="cancelled").exists())
        r = self.api.patch(f"{MEETINGS}{m['id']}/", {"title": "New"}, format="json", **H)
        self.assertEqual(r.status_code, 400)

    def test_stats_come_from_real_records_and_respect_visibility(self):
        self.create()
        self.create(title="Second")
        self.as_(self.pm)
        s = self.api.get(f"{MEETINGS}stats/", **H).json()
        self.assertEqual((s["total"], s["upcoming"], s["completed"]), (2, 2, 0))
        self.as_(self.dev)
        s = self.api.get(f"{MEETINGS}stats/", **H).json()
        self.assertEqual((s["total"], s["my_pending_invitations"]), (2, 2))
        self.as_(self.bystander)
        self.assertEqual(self.api.get(f"{MEETINGS}stats/", **H).json()["total"], 0)


class MeetingAccessTests(MeetingTestBase):
    def test_visibility_follows_invitation(self):
        m = self.create()
        url = f"{MEETINGS}{m['id']}/"
        self.as_(self.dev)
        self.assertEqual(self.api.get(url, **H).status_code, 200)
        self.as_(self.bystander)
        self.assertEqual(self.api.get(url, **H).status_code, 404)
        self.assertEqual(rows(self.api.get(MEETINGS, **H)), [])
        self.as_(self.outsider)
        self.assertEqual(self.api.get(MEETINGS, **H).status_code, 403)

    def test_attendee_can_respond_but_not_edit(self):
        m = self.create()
        url = f"{MEETINGS}{m['id']}/"
        self.as_(self.dev)
        self.assertEqual(self.api.patch(url, {"title": "Hijack"}, format="json", **H).status_code, 403)
        self.assertEqual(self.api.post(f"{url}respond/", {"response": "maybe"}, format="json", **H).status_code, 400)
        r = self.api.post(f"{url}respond/", {"response": "accepted"}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["my_invitation_status"], "accepted")
        self.assertEqual(MeetingAttendee.objects.get(user=self.dev).invitation_status, "accepted")
        self.as_(self.bystander)
        self.assertEqual(self.api.post(f"{url}respond/", {"response": "accepted"}, format="json", **H).status_code, 404)
        self.as_(self.pm)  # can see everything but was never invited
        self.assertEqual(self.api.post(f"{url}respond/", {"response": "accepted"}, format="json", **H).status_code, 403)

    def test_my_meetings_and_pending_invitations(self):
        m = self.create()
        self.as_(self.dev)
        self.assertEqual(len(rows(self.api.get(f"{MEETINGS}?mine=1&invited=pending", **H))), 1)
        self.api.post(f"{MEETINGS}{m['id']}/respond/", {"response": "declined"}, format="json", **H)
        self.assertEqual(len(rows(self.api.get(f"{MEETINGS}?mine=1&invited=pending", **H))), 0)

    def test_attendee_management_needs_permission(self):
        m = self.create()
        url = f"{MEETINGS}{m['id']}/attendees/"
        self.as_(self.dev)
        self.assertEqual(self.api.post(url, {"user": self.bystander.id}, format="json", **H).status_code, 403)
        self.as_(self.pm)
        r = self.api.post(url, {"user": self.bystander.id, "attendance_type": "optional"}, format="json", **H)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.api.post(url, {"user": self.bystander.id}, format="json", **H).status_code, 400)
        r = self.api.patch(f"{url}{self.bystander.id}/", {"attendance_status": "attended"}, format="json", **H)
        self.assertEqual(r.json()["attendance_status"], "attended")
        self.assertEqual(self.api.delete(f"{url}{self.bystander.id}/", **H).status_code, 204)
        self.assertTrue(MeetingActivity.objects.filter(meeting_id=m["id"], action="attendee_removed").exists())


class AgendaAndMinutesTests(MeetingTestBase):
    def test_agenda_edit_and_reorder(self):
        m = self.create()
        self.as_(self.dev)
        self.assertEqual(self.api.post(AGENDA, {"meeting": m["id"], "title": "x"}, format="json", **H).status_code, 403)
        self.as_(self.pm)
        r = self.api.post(AGENDA, {"meeting": m["id"], "title": "AOB"}, format="json", **H)
        self.assertEqual((r.status_code, r.json()["order"]), (201, 3))
        ids = [a["id"] for a in self.api.get(f"{MEETINGS}{m['id']}/", **H).json()["agenda_items"]]
        r = self.api.post(f"{AGENDA}reorder/", {"meeting": m["id"], "order": ids[::-1]}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)
        after = [a["id"] for a in self.api.get(f"{MEETINGS}{m['id']}/", **H).json()["agenda_items"]]
        self.assertEqual(after, ids[::-1])

    def test_minutes_persist_and_need_permission(self):
        m = self.create()
        url = f"{MEETINGS}{m['id']}/minutes/"
        self.as_(self.pm)
        self.api.post(f"{MEETINGS}{m['id']}/complete/", {}, format="json", **H)
        r = self.api.put(url, {"summary": "Talked", "decisions": "Ship it"}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)
        self.as_(self.dev)
        got = self.api.get(url, **H).json()
        self.assertEqual((got["summary"], got["decisions"]), ("Talked", "Ship it"))
        self.assertEqual(self.api.put(url, {"summary": "x"}, format="json", **H).status_code, 403)
        self.assertTrue(MeetingActivity.objects.filter(meeting_id=m["id"], action="minutes_updated").exists())


class ActionItemTests(MeetingTestBase):
    def test_action_item_is_a_real_task_linked_to_the_meeting(self):
        m = self.create()
        url = f"{MEETINGS}{m['id']}/action-items/"
        self.as_(self.dev)
        r = self.api.post(url, {"title": "Fix login"}, format="json", **H)
        self.assertEqual(r.status_code, 403)

        self.as_(self.pm)
        r = self.api.post(
            url,
            {"title": "Fix login", "assignee": self.dev.id, "due_date": "2030-01-01", "priority": "high"},
            format="json", **H,
        )
        self.assertEqual(r.status_code, 201, r.content)
        task = Task.objects.get()
        self.assertIsNone(task.project)
        self.assertEqual(task.source_meeting_id, m["id"])
        self.assertEqual(task.created_by, self.pm)
        self.assertTrue(MeetingActivity.objects.filter(meeting_id=m["id"], action="action_created").exists())

        # shows up in the existing Tasks module, for the assignee
        self.as_(self.dev)
        found = rows(self.api.get(f"{TASKS}?source_meeting={m['id']}", **H))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["source_meeting_title"], "Sprint planning")
        r = self.api.patch(f"{TASKS}{task.id}/", {"status": "done"}, format="json", **H)
        self.assertEqual(r.status_code, 200, r.content)

        # and the meeting reflects the task's latest status
        self.as_(self.pm)
        items = self.api.get(url, **H).json()
        self.assertEqual([i["status"] for i in items], ["done"])
        self.assertEqual(self.api.get(f"{MEETINGS}{m['id']}/", **H).json()["action_item_count"], 1)

    def test_action_item_can_be_linked_to_a_project(self):
        m = self.create()
        self.as_(self.pm)
        r = self.api.post(
            f"{MEETINGS}{m['id']}/action-items/",
            {"title": "Deploy", "project": self.project.id}, format="json", **H,
        )
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["project_name"], "POS")


class AttachmentTests(MeetingTestBase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=tmp)
        override.enable()
        self.addCleanup(override.disable)

    def upload(self, meeting_id, name="agenda.pdf", content=b"%PDF-1.4 test"):
        return self.api.post(
            ATTACH,
            {"meeting": meeting_id, "title": "Agenda", "kind": "agenda", "file": SimpleUploadedFile(name, content)},
            format="multipart", **H,
        )

    def test_valid_upload_is_stored_under_a_random_name_and_downloadable_by_invitees(self):
        m = self.create()
        self.as_(self.pm)
        r = self.upload(m["id"])
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(body["original_name"], "agenda.pdf")
        self.assertNotIn("file", body)
        from .models import MeetingAttachment
        self.assertNotIn("agenda", MeetingAttachment.objects.get().file.name)
        url = body["download_url"]
        self.as_(self.dev)
        resp = self.api.get(url, **H)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(b"".join(resp.streaming_content), b"%PDF-1.4 test")
        self.as_(self.bystander)
        self.assertEqual(self.api.get(url, **H).status_code, 404)

    def test_dangerous_or_mismatched_files_are_rejected(self):
        m = self.create()
        self.as_(self.pm)
        self.assertEqual(self.upload(m["id"], "run.exe", b"MZ\x90\x00").status_code, 400)
        self.assertEqual(self.upload(m["id"], "fake.pdf", b"MZ not a pdf").status_code, 400)
        self.assertEqual(self.upload(m["id"], "empty.txt", b"").status_code, 400)

    def test_upload_requires_permission(self):
        m = self.create()
        self.as_(self.dev)
        self.assertEqual(self.upload(m["id"]).status_code, 403)


# ---------------------------------------------------------------------------
# Notifications, reminders, reports
# ---------------------------------------------------------------------------
from io import StringIO  # noqa: E402

from django.core.management import call_command  # noqa: E402

from .models import MeetingNotification  # noqa: E402

NOTES = "/api/v1/meeting-notifications/"


class NotificationTests(MeetingTestBase):
    def kinds(self, user):
        return list(MeetingNotification.objects.filter(user=user).values_list("kind", flat=True))

    def test_invitation_notifies_invitees_but_not_the_organizer(self):
        self.create()
        self.assertEqual(self.kinds(self.dev), ["invitation"])
        self.assertEqual(self.kinds(self.pm), [])

    def test_reschedule_location_change_and_cancel_notify(self):
        m = self.create()
        url = f"{MEETINGS}{m['id']}/"
        start = timezone.now() + timedelta(days=3)
        r = self.api.patch(
            url, {"start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat()},
            format="json", **H,
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("rescheduled", self.kinds(self.dev))
        self.api.patch(url, {"online_url": "https://meet.example.com/x"}, format="json", **H)
        self.assertIn("location_changed", self.kinds(self.dev))
        self.api.post(f"{url}cancel/", {}, format="json", **H)
        self.assertIn("cancelled", self.kinds(self.dev2))

    def test_added_attendee_and_action_assignee_are_notified(self):
        m = self.create()
        self.api.post(f"{MEETINGS}{m['id']}/attendees/", {"user": self.bystander.id}, format="json", **H)
        self.assertEqual(self.kinds(self.bystander), ["invitation"])
        self.api.post(
            f"{MEETINGS}{m['id']}/action-items/", {"title": "Ship it", "assignee": self.dev.id},
            format="json", **H,
        )
        self.assertIn("action_assigned", self.kinds(self.dev))

    def test_notification_endpoints_are_private(self):
        self.create()
        self.as_(self.dev)
        r = self.api.get(NOTES, **H)
        self.assertEqual(len(rows(r)), 1)
        self.assertEqual(self.api.get(f"{NOTES}unread-count/", **H).json()["count"], 1)
        nid = rows(r)[0]["id"]
        self.as_(self.dev2)
        self.assertEqual(self.api.post(f"{NOTES}{nid}/read/", {}, format="json", **H).status_code, 404)
        self.as_(self.dev)
        self.assertEqual(self.api.post(f"{NOTES}{nid}/read/", {}, format="json", **H).status_code, 200)
        self.assertEqual(self.api.get(f"{NOTES}unread-count/", **H).json()["count"], 0)
        self.assertEqual(self.api.post(f"{NOTES}mark-all-read/", {}, format="json", **H).status_code, 200)


class ReminderTests(MeetingTestBase):
    def run_command(self):
        call_command("send_meeting_reminders", stdout=StringIO())

    def test_reminder_is_created_once_per_interval(self):
        start = timezone.now() + timedelta(minutes=50)
        self.create(start_at=start.isoformat(), end_at=(start + timedelta(hours=1)).isoformat())
        self.run_command()
        self.assertEqual(MeetingNotification.objects.filter(kind="reminder").count(), 3)
        self.run_command()
        self.assertEqual(MeetingNotification.objects.filter(kind="reminder").count(), 3)

    def test_far_future_cancelled_and_declined_are_skipped(self):
        far = timezone.now() + timedelta(days=10)
        self.create(start_at=far.isoformat(), end_at=(far + timedelta(hours=1)).isoformat())
        soon = timezone.now() + timedelta(minutes=20)
        m = self.create(start_at=soon.isoformat(), end_at=(soon + timedelta(hours=1)).isoformat())
        self.as_(self.dev)
        self.api.post(f"{MEETINGS}{m['id']}/respond/", {"response": "declined"}, format="json", **H)
        self.run_command()
        reminded = set(MeetingNotification.objects.filter(kind="reminder").values_list("user_id", flat=True))
        self.assertEqual(reminded, {self.pm.id, self.dev2.id})

    def test_action_item_deadline_reminder_is_created_once(self):
        m = self.create()
        self.api.post(
            f"{MEETINGS}{m['id']}/action-items/",
            {"title": "Due soon", "assignee": self.dev.id, "due_date": str(timezone.localdate())},
            format="json", **H,
        )
        self.run_command()
        self.run_command()
        self.assertEqual(MeetingNotification.objects.filter(kind="action_due", user=self.dev).count(), 1)


class ReportTests(MeetingTestBase):
    def test_reports_and_csv_export(self):
        a = self.create(title="Design review", meeting_type="technical")
        b = self.create(title="=HYPERLINK(1)")
        self.api.post(f"{MEETINGS}{a['id']}/complete/", {}, format="json", **H)
        self.api.post(f"{MEETINGS}{b['id']}/cancel/", {}, format="json", **H)
        self.api.post(
            f"{MEETINGS}{a['id']}/action-items/", {"title": "Follow up", "assignee": self.dev.id},
            format="json", **H,
        )
        r = self.api.get(f"{MEETINGS}reports/", **H)
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual((d["total"], d["completed"], d["cancelled"]), (2, 1, 1))
        self.assertEqual(d["missing_minutes_count"], 1)
        self.assertEqual(d["action_items"], {"outstanding": 1, "completed": 0})
        self.assertEqual(d["attendance"]["not_recorded"], 4)
        self.assertEqual(d["by_organizer"][0]["count"], 2)
        self.assertEqual({t["type"] for t in d["by_type"]}, {"technical", "planning"})

        r = self.api.get(f"{MEETINGS}reports/?status=cancelled", **H)
        self.assertEqual(r.json()["total"], 1)

        r = self.api.get(f"{MEETINGS}export/", **H)
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r["Content-Type"])
        text = r.content.decode()
        self.assertIn("Design review", text)
        self.assertIn("'=HYPERLINK(1)", text)

    def test_reports_need_permission(self):
        self.create()
        self.as_(self.dev)
        self.assertEqual(self.api.get(f"{MEETINGS}reports/", **H).status_code, 403)
        self.assertEqual(self.api.get(f"{MEETINGS}export/", **H).status_code, 403)

    def test_user_summary(self):
        m = self.create()
        self.as_(self.dev)
        d = self.api.get(f"{MEETINGS}user-summary/", **H).json()
        self.assertEqual((d["upcoming"], d["organized"]), (1, 0))
        self.assertEqual(self.api.get(f"{MEETINGS}user-summary/?user={self.pm.id}", **H).status_code, 403)
        self.as_(self.pm)
        d = self.api.get(f"{MEETINGS}user-summary/?user={self.pm.id}", **H).json()
        self.assertEqual((d["upcoming"], d["organized"]), (1, 1))


class LookupAndListTests(MeetingTestBase):
    def test_lookups_work_without_team_or_project_access(self):
        self.as_(self.dev2)
        r = self.api.get(f"{MEETINGS}lookups/", **H)
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        self.assertIn(self.pm.id, {u["id"] for u in body["users"]})
        self.assertEqual(body["projects"], [])
        self.as_(self.outsider)
        self.assertEqual(self.api.get(f"{MEETINGS}lookups/", **H).status_code, 403)

    def test_my_role_and_role_filter(self):
        self.create()
        self.as_(self.dev)
        m = rows(self.api.get(f"{MEETINGS}?mine=1", **H))[0]
        self.assertEqual(m["my_role"], "required")
        self.assertEqual(len(rows(self.api.get(f"{MEETINGS}?mine=1&role=optional", **H))), 0)
        self.as_(self.dev2)
        self.assertEqual(len(rows(self.api.get(f"{MEETINGS}?mine=1&role=optional", **H))), 1)
        self.as_(self.pm)
        self.assertEqual(rows(self.api.get(MEETINGS, **H))[0]["my_role"], "organizer")

    def test_all_action_items_respects_visibility_and_filters(self):
        m = self.create()
        url = f"{MEETINGS}{m['id']}/action-items/"
        self.api.post(url, {"title": "A", "assignee": self.dev.id}, format="json", **H)
        self.api.post(url, {"title": "B"}, format="json", **H)
        self.assertEqual(len(rows(self.api.get(f"{MEETINGS}action-items/", **H))), 2)
        self.as_(self.dev)
        mine = rows(self.api.get(f"{MEETINGS}action-items/?mine=1", **H))
        self.assertEqual([t["title"] for t in mine], ["A"])
        self.as_(self.bystander)
        self.assertEqual(rows(self.api.get(f"{MEETINGS}action-items/", **H)), [])

"""Position occupants. Resolve history in batches for only the requested page."""
from django.db.models import F
from rest_framework import serializers

from apps.organization.models import EmployeeProfile

from .models import EmploymentDecision, EmploymentRecord, EmploymentReviewHold, Position


class AssignmentRow(serializers.Serializer):
    employee = serializers.IntegerField()
    staff_number = serializers.CharField()
    name = serializers.CharField()
    department = serializers.CharField(allow_null=True)
    employment_type = serializers.CharField()
    status = serializers.CharField()
    assigned_since = serializers.DateField()
    next_move = serializers.CharField(required=False, allow_null=True)
    move_date = serializers.DateField(required=False, allow_null=True)


def approved_moves(ids, today):
    holds = EmploymentReviewHold.objects.filter(
        employee_id__in=ids,
        submission__decision__outcome=EmploymentDecision.Outcome.APPROVED,
        submission__attempts__isnull=True,
        submission__revision__request__employee_id=F("employee_id"),
        submission__revision__request__status="draft",
        submission__revision__effective_from__gt=today,
    ).values_list("employee_id", "submission__revision__effective_from",
                  "submission__revision__base_record_id", "submission__revision__comparison__after__position")
    pending = list(holds)
    titles = dict(Position.objects.filter(
        pk__in=[target for _, _, _, target in pending if target], is_active=True,
    ).values_list("pk", "title"))
    return {employee: (day, base, target, titles[target])
            for employee, day, base, target in pending if target in titles}


def assignment_details(page, position_id, today, include_moves):
    if not page:
        return []
    ids = [row.employee_id for row in page]
    records = EmploymentRecord.objects.filter(employee_id__in=ids)
    if not include_moves:
        records = records.filter(effective_from__lte=today)
    # Only the last correction on each date counts, including on future dates.
    timeline = {pk: {} for pk in ids}
    for employee, day, pk, job, title, status in records.order_by(
        "employee_id", "effective_from", "pk",
    ).values_list("employee_id", "effective_from", "pk", "position_id", "position__title", "status"):
        timeline[employee][day] = (pk, job, title, status)
    approvals = approved_moves(ids, today) if include_moves else {}
    data = []
    for record in page:
        employee = record.employee
        user = employee.user
        start = None
        move_date = move = None
        approval = approvals.get(employee.pk)
        base = record.pk
        for day, (pk, job, title, status) in timeline[employee.pk].items():
            ended = status == EmployeeProfile.EmploymentStatus.TERMINATED
            holds = job == position_id and not ended
            if day <= today:
                start = (start or day) if holds else None
            else:
                if approval and day <= approval[0]:
                    base = pk
                if not holds:
                    move_date = day
                    move = "Employment ends" if ended else (f"Move to {title}" if job else "Position cleared")
                    break
        # A later effective record on or before the approval date supersedes its base.
        if approval and (move_date is None or approval[0] < move_date):
            day, expected, target, title = approval
            if base == expected and target != position_id:
                move_date, move = day, f"Approved move to {title}"
        item = {
            "employee": employee.pk, "staff_number": employee.employee_id,
            "name": f"{user.first_name} {user.last_name}".strip() or employee.employee_id,
            "department": record.department.name if record.department_id else None,
            "employment_type": record.get_employment_type_display(),
            "status": record.get_status_display(), "assigned_since": (start or record.effective_from).isoformat(),
        }
        if include_moves:
            item.update(next_move=move, move_date=move_date.isoformat() if move_date else None)
        data.append(item)
    return data

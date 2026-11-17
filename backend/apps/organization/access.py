from apps.accounts.permissions import has_code


def is_hr_or_admin(user):
    if not user or not user.is_authenticated:
        return False
    return has_code(user, "organization.edit")


def is_supervisor_of(user, profile):
    return bool(
        user and user.is_authenticated and profile.supervisor_id == user.id
    )


def can_see_private(user, profile):
    """Assessments and recent activity: HR, admins and the direct supervisor."""
    return is_hr_or_admin(user) or is_supervisor_of(user, profile)
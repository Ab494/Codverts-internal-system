from apps.accounts.permissions import FULL_ACCESS_ROLES, user_role_slugs


def is_hr_or_admin(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return bool(user_role_slugs(user) & (FULL_ACCESS_ROLES | {"hr"}))


def is_supervisor_of(user, profile):
    return bool(
        user and user.is_authenticated and profile.supervisor_id == user.id
    )


def can_see_private(user, profile):
    """Assessments and recent activity: HR, admins and the direct supervisor."""
    return is_hr_or_admin(user) or is_supervisor_of(user, profile)
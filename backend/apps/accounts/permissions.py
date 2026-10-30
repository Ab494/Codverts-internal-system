from rest_framework.permissions import SAFE_METHODS, BasePermission

FULL_ACCESS_ROLES = {"super-admin", "administrator"}

# Role slugs come from Role.slug. Note "Technical/DevOps" slugifies to "technicaldevops".
MODULE_ACCESS = {
    "clients": {
        "read": {"sales", "project-manager", "finance", "support", "developer"},
        "write": {"sales", "project-manager"},
    },
    "sales": {
        "read": {"sales", "project-manager", "finance"},
        "write": {"sales"},
    },
    "projects": {
        "read": {"project-manager", "developer", "sales", "finance", "technicaldevops", "support"},
        "write": {"project-manager"},
    },
    "finance": {
        "read": {"finance", "project-manager"},
        "write": {"finance"},
    },
    "tasks": {
        "read": {"project-manager", "developer", "technicaldevops"},
        "write": {"project-manager", "technicaldevops"},
    },
    "technical": {
        "read": {"project-manager", "developer", "technicaldevops"},
        "write": {"project-manager", "technicaldevops"},
    },
    "systems": {
        "read": {"project-manager", "developer", "sales", "finance", "technicaldevops", "support"},
        "write": {"project-manager", "technicaldevops"},
    },
    "administration": {"read": set(), "write": set()},
    "organization": {"read": {"hr"}, "write": {"hr"}},
    "team": {
        "read": {
            "finance", "hr", "sales", "project-manager", "developer",
            "support", "technicaldevops", "employee",
        },
        "write": {"hr"},
    },
}


def user_role_slugs(user):
    if not user or not user.is_authenticated:
        return set()
    cached = getattr(user, "_role_slugs", None)
    if cached is None:
        cached = set(user.roles.values_list("slug", flat=True))
        user._role_slugs = cached
    return cached


def can_read_module(user, module):
    if user.is_superuser:
        return True
    roles = user_role_slugs(user)
    if roles & FULL_ACCESS_ROLES:
        return True
    rule = MODULE_ACCESS.get(module)
    if rule is None:
        return False
    return bool(roles & (rule["read"] | rule["write"]))


def modules_for(user):
    return [m for m in MODULE_ACCESS if can_read_module(user, m)]


class ModuleRolePermission(BasePermission):
    """
    Views declare `module = "<name>"`. Read methods need a read or write role,
    write methods need a write role. Undeclared modules are denied.
    """

    message = "Your role does not have access to this action."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True

        module = getattr(view, "module", None)
        rule = MODULE_ACCESS.get(module)
        if rule is None:
            return False

        roles = user_role_slugs(user)
        if roles & FULL_ACCESS_ROLES:
            return True

        if request.method in SAFE_METHODS:
            return bool(roles & (rule["read"] | rule["write"]))
        return bool(roles & rule["write"])
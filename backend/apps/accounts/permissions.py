from rest_framework.permissions import SAFE_METHODS, BasePermission

from .catalogue import SENSITIVE_CODES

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
    "meetings": {
        "read": {"sales", "project-manager", "finance", "support", "developer",
                 "technicaldevops", "hr", "employee"},
        "write": {"project-manager"},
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
    "people": {"read": {"hr"}, "write": {"hr"}},
    "payroll": {"read": set(), "write": set()},
}

# Full-access roles never skip the checks on these modules (salary data is assigned on purpose).
NO_BYPASS_MODULES = {"payroll"}


def user_role_slugs(user):
    if not user or not user.is_authenticated:
        return set()
    cached = getattr(user, "_role_slugs", None)
    if cached is None:
        cached = set(user.roles.values_list("slug", flat=True))
        user._role_slugs = cached
    return cached


def user_codes(user):
    """Permission codes granted to the user through their roles (cached per request)."""
    if not user or not user.is_authenticated:
        return set()
    cached = getattr(user, "_perm_codes", None)
    if cached is None:
        from .catalogue import LEGACY_CODES, all_codes, derive_legacy
        from .models import RolePermission

        if user.is_superuser:
            cached = set(all_codes()) | set(LEGACY_CODES)
        else:
            raw = set(RolePermission.objects.filter(role__users=user).values_list("code", flat=True))
            if user_role_slugs(user) & FULL_ACCESS_ROLES:
                # Full access, except salary and sensitive-ID codes: those only come from a role given them on purpose.
                cached = (set(all_codes()) | set(LEGACY_CODES)) - SENSITIVE_CODES
                cached |= raw | derive_legacy(raw)
            else:
                cached = raw | derive_legacy(raw)
        user._perm_codes = cached
    return cached


def has_code(user, code):
    return code in user_codes(user)


def write_action(method, module):
    from .catalogue import MODULE_ACTIONS

    wanted = {"POST": "create", "DELETE": "delete"}.get(method, "edit")
    return wanted if wanted in MODULE_ACTIONS.get(module, []) else "edit"


def can_read_module(user, module):
    if user.is_superuser:
        return True
    roles = user_role_slugs(user)
    if roles & FULL_ACCESS_ROLES and module not in NO_BYPASS_MODULES:
        return True
    return has_code(user, f"{module}.view") or has_code(user, f"{module}.edit")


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

        codes = getattr(view, "action_codes", None) or {}
        specific = codes.get(getattr(view, "action", None)) or codes.get(request.method)
        wanted = ()
        if specific:
            wanted = (specific,) if isinstance(specific, str) else tuple(specific)

        # A full-access role does not imply salary or sensitive-ID codes, nor any Payroll action.
        guarded = module in NO_BYPASS_MODULES or bool(set(wanted) & SENSITIVE_CODES)
        if roles & FULL_ACCESS_ROLES and not guarded:
            return True

        if wanted:
            return any(has_code(user, c) for c in wanted)

        if request.method in SAFE_METHODS:
            return can_read_module(user, module)
        return has_code(user, f"{module}.{write_action(request.method, module)}")
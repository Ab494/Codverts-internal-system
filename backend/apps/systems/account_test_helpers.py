from apps.accounts.models import Role, RolePermission


def grant_account_permissions(user, *actions):
    role, _ = Role.objects.get_or_create(
        name=f"Account Management Test {user.pk}",
        defaults={"slug": f"account-test-{user.pk}"},
    )

    codes = {"account_management.access"}
    codes.update(f"account_management.{action}" for action in actions)

    RolePermission.objects.bulk_create(
        [
            RolePermission(role=role, code=code)
            for code in codes
        ],
        ignore_conflicts=True,
    )

    user.roles.add(role)

    for attribute in ("_perm_codes", "_role_slugs"):
        user.__dict__.pop(attribute, None)

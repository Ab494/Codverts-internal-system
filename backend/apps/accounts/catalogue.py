"""The permission catalogue: every code a role can be granted, grouped by module."""

_CRUD = [("view", "View"), ("create", "Create"), ("edit", "Edit"), ("delete", "Delete")]
_VIEW_EDIT = [("view", "View"), ("edit", "Edit")]

CATALOGUE = [
    ("clients", "Clients", _CRUD),
    ("sales", "Sales", _CRUD),
    ("projects", "Systems and projects", _CRUD),
    ("systems", "System modules and deployments", _CRUD),
    ("finance", "Finance", _CRUD),
    ("tasks", "Tasks", _CRUD),
    (
        "technical",
        "Technical details and access",
        [("view", "View"), ("edit", "Edit"), ("reveal", "Reveal passwords"), ("handover", "Hand over")],
    ),
    ("team", "Team", _VIEW_EDIT),
    ("organization", "Organization", _VIEW_EDIT),
    ("administration", "Administration", _VIEW_EDIT),
]

MODULE_ACTIONS = {module: [a for a, _ in actions] for module, _, actions in CATALOGUE}


def all_codes():
    return [f"{module}.{action}" for module, actions in MODULE_ACTIONS.items() for action in actions]

from django.db import migrations
from django.utils.text import slugify

STATUS_MAP = {"in_development": "active", "active": "active", "retired": "completed"}


def _unique_slug(Project, name):
    base = slugify(name)[:150] or "system"
    slug, n = base, 1
    while Project.objects.filter(slug=slug).exists():
        n += 1
        slug = f"{base}-{n}"
    return slug


def fold_systems_into_projects(System, Project, Module, Deployment):
    """Copy each system's modules, deployments and kind onto its project. Returns report lines."""
    report = []
    for system in System.objects.order_by("id"):
        projects = list(Project.objects.filter(system_id=system.id).order_by("id"))
        modules = Module.objects.filter(system_id=system.id, project__isnull=True)
        deployments = Deployment.objects.filter(system_id=system.id, project__isnull=True)

        if not projects:
            first = Deployment.objects.filter(system_id=system.id).order_by("id").first()
            client_id = first.client_id if first else None
            if client_id is None:
                report.append(f"SKIPPED '{system.name}': no project and no client to create one. Needs manual review.")
                continue
            main = Project.objects.create(
                name=system.name[:150],
                slug=_unique_slug(Project, system.name),
                client_id=client_id,
                system_id=system.id,
                kind=system.kind,
                status=STATUS_MAP.get(system.status, "active"),
                description=system.description,
                project_manager_id=system.owner_id,
                repository_url=system.repository_url,
            )
            report.append(f"'{system.name}': created project #{main.id} from the system.")
        else:
            main = projects[0]
            changed = False
            if main.kind != system.kind:
                main.kind = system.kind
                changed = True
            if not main.repository_url and system.repository_url:
                main.repository_url = system.repository_url
                changed = True
            if not main.description and system.description:
                main.description = system.description
                changed = True
            if main.project_manager_id is None and system.owner_id:
                main.project_manager_id = system.owner_id
                changed = True
            if changed:
                main.save()
            for other in projects[1:]:
                if other.based_on_id is None:
                    other.based_on_id = main.id
                    other.save()
                    report.append(f"'{system.name}': project #{other.id} is now based on #{main.id}.")

        n_mod = modules.update(project_id=main.id)
        n_dep = deployments.update(project_id=main.id)
        if n_mod or n_dep:
            report.append(f"'{system.name}': moved {n_mod} module(s) and {n_dep} deployment(s) to project #{main.id}.")
    return report


def forwards(apps, schema_editor):
    report = fold_systems_into_projects(
        apps.get_model("systems", "System"),
        apps.get_model("projects", "Project"),
        apps.get_model("systems", "Module"),
        apps.get_model("systems", "Deployment"),
    )
    for line in report:
        print("  [fold]", line)


class Migration(migrations.Migration):
    dependencies = [
        ("systems", "0002_module_deployment_project"),
        ("projects", "0009_project_kind_based_on"),
    ]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]

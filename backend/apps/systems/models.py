from django.conf import settings
from django.db import models

from apps.clients.models import Client


class System(models.Model):
    class Kind(models.TextChoices):
        CUSTOM = "custom", "Custom (built for one client)"
        SAAS = "saas", "SaaS (monthly subscription)"

    class Status(models.TextChoices):
        IN_DEVELOPMENT = "in_development", "In development"
        ACTIVE = "active", "Active"
        RETIRED = "retired", "Retired"

    name = models.CharField(max_length=150, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CUSTOM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="owned_systems", help_text="Usually the tech lead.",
    )
    repository_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Module(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        LIVE = "live", "Live"

    system = models.ForeignKey(
        System, null=True, blank=True, on_delete=models.CASCADE, related_name="modules"
    )
    project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.CASCADE, related_name="modules"
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_modules"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["project__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["system", "name"], name="unique_module_name_per_system"),
            models.UniqueConstraint(fields=["project", "name"], name="unique_module_name_per_project"),
        ]

    def __str__(self):
        owner = self.project or self.system
        return f"{owner.name} / {self.name}" if owner else self.name


class Deployment(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        DECOMMISSIONED = "decommissioned", "Decommissioned"

    system = models.ForeignKey(
        System, null=True, blank=True, on_delete=models.CASCADE, related_name="deployments"
    )
    project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.CASCADE, related_name="deployments"
    )
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="deployments")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    class Environment(models.TextChoices):
        UNSPECIFIED = "", "Unspecified"
        PRODUCTION = "production", "Production"
        STAGING = "staging", "Staging"
        DEMO = "demo", "Demo"

    environment = models.CharField(max_length=10, choices=Environment.choices, blank=True, default="", db_default="")
    environment_url = models.URLField(blank=True, help_text="Where this client reaches the system.")
    host = models.CharField(max_length=200, blank=True, help_text="Server or hosting, e.g. VPS or cPanel account.")
    started_on = models.DateField(null=True, blank=True)
    plan = models.CharField(max_length=100, blank=True, help_text="SaaS only.")
    monthly_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, help_text="SaaS only.")
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["project__name", "client__name"]

    def __str__(self):
        owner = self.project or self.system
        return f"{owner.name if owner else 'No system'} @ {self.client.name}"


# Register account management records with Django while keeping deployment models focused.
from . import account_management_models  # noqa: E402, F401

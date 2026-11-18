from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

from apps.clients.models import Client
from apps.sales.models import SalesOrder


class Project(models.Model):
    class Status(models.TextChoices):
        PLANNING = "planning", "Planning"
        ACTIVE = "active", "Active"
        ON_HOLD = "on_hold", "On hold"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"
        CRITICAL = "critical", "Critical"

    class Kind(models.TextChoices):
        CUSTOM = "custom", "Custom (built for one client)"
        SAAS = "saas", "SaaS platform (monthly subscription)"

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    client = models.ForeignKey(
        Client, null=True, blank=True, on_delete=models.CASCADE, related_name="projects",
        help_text="Required for custom systems. SaaS platforms have subscribers instead.",
    )
    system = models.ForeignKey(
        "systems.System", null=True, blank=True, on_delete=models.SET_NULL, related_name="projects",
        help_text="The system this project builds or changes.",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CUSTOM)
    based_on = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="derived",
        help_text="The system this one customises or extends.",
    )
    sales_order = models.OneToOneField(
        SalesOrder,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project",
        help_text="The sales order this project was created from, if any.",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNING)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.MEDIUM)
    description = models.TextField(blank=True)
    project_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="managed_projects",
    )
    start_date = models.DateField(null=True, blank=True)
    deadline = models.DateField(null=True, blank=True)
    completed_at = models.DateField(null=True, blank=True)
    repository_url = models.URLField(blank=True)
    linear_project_url = models.URLField(
        blank=True, help_text="Link to this project's board in Linear."
    )
    production_url = models.URLField(blank=True)
    requirements = models.TextField(blank=True)
    technologies = models.ManyToManyField(
        "organization.Skill", blank=True, related_name="projects"
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="ProjectMember", related_name="projects"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            while Project.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base_slug}-{counter}"
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class ProjectMember(models.Model):
    class Role(models.TextChoices):
        PROJECT_MANAGER = "project_manager", "Project Manager"
        DEVELOPER = "developer", "Developer"
        DESIGNER = "designer", "Designer"
        QA = "qa", "QA"
        OTHER = "other", "Other"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="project_members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.DEVELOPER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ["project", "user"]
        ordering = ["role", "user__first_name"]

    def __str__(self):
        return f"{self.user} on {self.project.name} ({self.get_role_display()})"


class ProjectDocument(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=150)
    file = models.FileField(upload_to="project_documents/%Y/%m/")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.title} - {self.project.name}"


class ProjectActivity(models.Model):
    class ActivityType(models.TextChoices):
        UPDATE = "update", "Update"
        MILESTONE = "milestone", "Milestone"
        ISSUE = "issue", "Issue"
        DEPLOYMENT = "deployment", "Deployment"
        NOTE = "note", "Note"
        SYSTEM = "system", "System"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="activities")
    activity_type = models.CharField(max_length=20, choices=ActivityType.choices)
    summary = models.CharField(max_length=255)
    details = models.TextField(blank=True)
    logged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]
        verbose_name_plural = "Project activities"

    def __str__(self):
        return f"{self.get_activity_type_display()}: {self.summary}"


class ProjectTechnicalRecord(models.Model):
    class DeploymentMethod(models.TextChoices):
        GIT_PULL = "git_pull", "Git pull on server"
        RSYNC = "rsync", "Rsync"
        CI_CD = "ci_cd", "CI/CD pipeline"
        DOCKER = "docker", "Docker"
        MANUAL = "manual", "Manual upload"
        OTHER = "other", "Other"

    project = models.OneToOneField(
        Project, on_delete=models.CASCADE, related_name="technical_record"
    )
    domain_name = models.CharField(max_length=253, blank=True)
    application_url = models.URLField(blank=True)
    staging_url = models.URLField(blank=True)
    hosting_provider = models.CharField(max_length=100, blank=True)
    hosting_panel = models.CharField(max_length=100, blank=True, help_text="e.g. CyberPanel, cPanel.")
    server_name = models.CharField(max_length=100, blank=True)
    server_ip = models.GenericIPAddressField(null=True, blank=True)
    technology_stack = models.CharField(max_length=255, blank=True)
    database = models.CharField(max_length=100, blank=True)
    deployment_method = models.CharField(
        max_length=20, choices=DeploymentMethod.choices, blank=True
    )
    documentation = models.TextField(blank=True)
    documentation_url = models.URLField(blank=True)
    handed_over_fields = models.JSONField(
        default=list, blank=True, editable=False,
        help_text="Technical fields ticked to be handed over.",
    )
    credentials_reference = models.CharField(
        max_length=200,
        blank=True,
        help_text="Where the credentials are kept (e.g. a password-manager entry name). Never the password itself.",
    )
    credentials_holder = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["project__name"]

    def __str__(self):
        return f"Technical record: {self.project.name}"


class ProjectAccess(models.Model):
    class AccessType(models.TextChoices):
        HOSTING_PANEL = "hosting_panel", "Hosting panel"
        SSH = "ssh", "Server / SSH"
        DATABASE = "database", "Database"
        REPOSITORY = "repository", "Code repository"
        DOMAIN = "domain", "Domain / DNS"
        THIRD_PARTY = "third_party", "Third-party service"
        APPLICATION = "application", "Production site"
        STAGING = "staging", "Staging site"
        EMAIL_GATEWAY = "email_gateway", "Email gateway"
        SMS_GATEWAY = "sms_gateway", "SMS gateway"
        DEPLOYMENT = "deployment", "Deployment & docs"
        OTHER = "other", "Other"

    class ReceivedVia(models.TextChoices):
        EMAIL = "email", "Email"
        CHAT = "chat", "Chat"
        IN_PERSON = "in_person", "In person"
        PASSWORD_MANAGER = "password_manager", "Password manager"
        OTHER = "other", "Other"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="accesses")
    access_type = models.CharField(max_length=20, choices=AccessType.choices, default=AccessType.OTHER)
    label = models.CharField(max_length=100, help_text="e.g. CyberPanel, Production SSH.")
    url = models.URLField(blank=True)
    host = models.CharField(max_length=253, blank=True, help_text="Server name, IP or hostname.")
    username = models.CharField(max_length=150, blank=True)
    credentials_reference = models.CharField(
        max_length=200,
        blank=True,
        help_text="Where the password is kept (e.g. a password-manager entry). Never the password itself.",
    )
    received_from = models.CharField(max_length=150, blank=True)
    received_on = models.DateField(null=True, blank=True)
    received_via = models.CharField(max_length=20, choices=ReceivedVia.choices, blank=True)
    verified_on = models.DateField(null=True, blank=True, help_text="Last date this access was tested.")
    in_handover = models.BooleanField(default=False, help_text="Ticked to be handed over.")
    handed_over_at = models.DateTimeField(null=True, blank=True, editable=False)
    handed_over_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", editable=False,
    )
    secret_encrypted = models.TextField(blank=True, editable=False)
    secret_updated_at = models.DateTimeField(null=True, blank=True, editable=False)
    secret_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", editable=False,
    )
    notes = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["project", "access_type", "label"]
        verbose_name_plural = "Project accesses"

    def __str__(self):
        return f"{self.label} ({self.project.name})"


class ProjectHandover(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        HANDED_OVER = "handed_over", "Handed over"
        ACCEPTED = "accepted", "Accepted"
        RETURNED = "returned", "Returned"

    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name="handover")
    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    handover_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    access_received = models.BooleanField(default=False)
    source_code_received = models.BooleanField(default=False)
    database_received = models.BooleanField(default=False)
    documentation_received = models.BooleanField(default=False)
    verified_working = models.BooleanField(default=False)
    handed_over_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    return_note = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Handover: {self.project.name}"


class ProjectSecretLog(models.Model):
    class Action(models.TextChoices):
        SET = "set", "Password saved"
        CLEARED = "cleared", "Password removed"
        REVEALED = "revealed", "Password viewed"

    access = models.ForeignKey(ProjectAccess, on_delete=models.CASCADE, related_name="secret_logs")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    action = models.CharField(max_length=10, choices=Action.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_action_display()} - {self.access}"


class Task(models.Model):
    class Status(models.TextChoices):
        TODO = "todo", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        BLOCKED = "blocked", "Blocked"
        IN_REVIEW = "in_review", "In review"
        DONE = "done", "Done"

    project = models.ForeignKey(
        Project, null=True, blank=True, on_delete=models.CASCADE, related_name="tasks"
    )
    source_meeting = models.ForeignKey(
        "meetings.Meeting", null=True, blank=True, on_delete=models.SET_NULL, related_name="action_items"
    )
    phase = models.ForeignKey("Phase", null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    module = models.ForeignKey(
        "systems.Module", null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_tasks"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TODO)
    priority = models.CharField(max_length=20, choices=Project.Priority.choices, default=Project.Priority.MEDIUM)
    due_date = models.DateField(null=True, blank=True)
    progress = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "-created_at"]

    def save(self, *args, **kwargs):
        if self.status == self.Status.DONE:
            self.progress = 100
            if not self.completed_at:
                self.completed_at = timezone.now()
        else:
            self.completed_at = None
        super().save(*args, **kwargs)

    @property
    def is_overdue(self):
        return bool(self.due_date and self.status != self.Status.DONE and self.due_date < timezone.localdate())

    def __str__(self):
        return f"{self.title} ({self.project.name if self.project else 'No project'})"


class TaskComment(models.Model):
    class Kind(models.TextChoices):
        COMMENT = "comment", "Comment"
        BLOCKER = "blocker", "Blocker"
        SOLUTION = "solution", "Solution"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.COMMENT)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.get_kind_display()} on {self.task.title}"


class Phase(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="phases")
    name = models.CharField(max_length=150)
    order = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNED)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    payment_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Share of the project price due when this phase completes.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["project_id", "order", "id"]

    def __str__(self):
        return f"{self.project.name} / {self.name}"
project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.CASCADE, related_name="tasks")
source_meeting = models.ForeignKey(
    "meetings.Meeting", null=True, blank=True, on_delete=models.SET_NULL, related_name="action_items"
)

def __str__(self):
    return f"{self.title} ({self.project.name if self.project else 'No project'})"
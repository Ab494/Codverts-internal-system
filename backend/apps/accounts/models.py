from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    Permission,
    PermissionsMixin,
)
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class Role(models.Model):
    """
    A role is a named bundle of permissions stored in the database,
    so access can change without a deploy.
    """

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    description = models.TextField(blank=True)
    permissions = models.ManyToManyField(Permission, blank=True, related_name="roles")
    is_system = models.BooleanField(
        default=False,
        help_text="System roles are seeded by the platform and cannot be deleted.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=30, blank=True)
    roles = models.ManyToManyField(Role, blank=True, related_name="users")

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(
        default=False,
        help_text="Can sign in to the Django admin site.",
    )
    date_joined = models.DateTimeField(default=timezone.now)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.email

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def has_role(self, slug):
        return self.roles.filter(slug=slug).exists()

    def get_role_permissions(self):
        """Set of 'app_label.codename' strings granted through this user's roles."""
        perms = Permission.objects.filter(roles__users=self).values_list(
            "content_type__app_label", "codename"
        )
        return {f"{app}.{code}" for app, code in perms}

    def has_perm(self, perm, obj=None):
        if self.is_active and self.is_superuser:
            return True
        if super().has_perm(perm, obj):
            return True
        return self.is_active and perm in self.get_role_permissions()


class RolePermission(models.Model):
    """One permission code (for example technical.reveal) granted to a role."""

    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="grants")
    code = models.CharField(max_length=60)

    class Meta:
        ordering = ["role", "code"]
        constraints = [
            models.UniqueConstraint(fields=["role", "code"], name="unique_role_permission_code"),
        ]

    def __str__(self):
        return f"{self.role.name}: {self.code}"

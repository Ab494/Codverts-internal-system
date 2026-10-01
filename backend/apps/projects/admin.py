from django.contrib import admin

from .models import Project, ProjectActivity, ProjectDocument, ProjectMember


class ProjectMemberInline(admin.TabularInline):
    model = ProjectMember
    extra = 1
    autocomplete_fields = ("user",)


class ProjectActivityInline(admin.TabularInline):
    model = ProjectActivity
    extra = 0
    readonly_fields = ("created_at",)
    fields = ("activity_type", "summary", "occurred_at", "logged_by", "created_at")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "client",
        "status",
        "priority",
        "project_manager",
        "deadline",
        "updated_at",
    )
    list_filter = ("status", "priority")
    search_fields = ("name", "client__name")
    prepopulated_fields = {"slug": ("name",)}
    autocomplete_fields = ("client", "sales_order", "project_manager", "created_by")
    inlines = [ProjectMemberInline, ProjectActivityInline]


@admin.register(ProjectDocument)
class ProjectDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "uploaded_by", "uploaded_at")
    search_fields = ("title", "project__name")
    autocomplete_fields = ("project",)


@admin.register(ProjectActivity)
class ProjectActivityAdmin(admin.ModelAdmin):
    list_display = ("project", "activity_type", "summary", "occurred_at", "logged_by")
    list_filter = ("activity_type",)
    search_fields = ("summary", "project__name")
    autocomplete_fields = ("project",)
    date_hierarchy = "occurred_at"
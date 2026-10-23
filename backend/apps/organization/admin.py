from django.contrib import admin

from .models import Assessment, Department, EmployeeProfile, Skill


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "head", "updated_at")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    autocomplete_fields = ("head",)


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = (
        "employee_id",
        "user",
        "department",
        "job_title",
        "employment_type",
        "employment_status",
    )
    list_filter = ("employment_type", "employment_status", "department")
    search_fields = ("employee_id", "user__email", "user__first_name", "user__last_name")
    autocomplete_fields = ("user", "department", "supervisor")
    filter_horizontal = ("skills",)


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ("title", "employee", "assessment_type", "score", "assessed_on")
    list_filter = ("assessment_type",)
    search_fields = ("title", "employee__employee_id", "employee__user__email")
    autocomplete_fields = ("employee", "assessed_by")

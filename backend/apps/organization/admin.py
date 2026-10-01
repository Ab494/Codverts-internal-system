from django.contrib import admin

from .models import Department, EmployeeProfile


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
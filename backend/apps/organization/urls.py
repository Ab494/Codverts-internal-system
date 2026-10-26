from rest_framework.routers import DefaultRouter

from .views import (
    AssessmentViewSet,
    DepartmentViewSet,
    EmployeeProfileViewSet,
    SkillViewSet,
    TeamViewSet,
)

router = DefaultRouter()
router.register("departments", DepartmentViewSet, basename="department")
router.register("team", TeamViewSet, basename="team")
router.register("employee-profiles", EmployeeProfileViewSet, basename="employee-profile")
router.register("skills", SkillViewSet, basename="skill")
router.register("assessments", AssessmentViewSet, basename="assessment")

urlpatterns = router.urls
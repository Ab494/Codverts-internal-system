from rest_framework.routers import DefaultRouter

from .views import (
    ProjectActivityViewSet,
    ProjectDocumentViewSet,
    ProjectMemberViewSet,
    ProjectViewSet,
)
from .technical import ProjectTechnicalRecordViewSet

router = DefaultRouter()
router.register("projects", ProjectViewSet, basename="project")
router.register("project-members", ProjectMemberViewSet, basename="project-member")
router.register("project-documents", ProjectDocumentViewSet, basename="project-document")
router.register("project-activities", ProjectActivityViewSet, basename="project-activity")
router.register("project-technical", ProjectTechnicalRecordViewSet, basename="project-technical")

urlpatterns = router.urls
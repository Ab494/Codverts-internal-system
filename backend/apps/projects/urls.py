from rest_framework.routers import DefaultRouter

from .views import (
    ProjectActivityViewSet,
    ProjectDocumentViewSet,
    ProjectMemberViewSet,
    ProjectViewSet,
)

router = DefaultRouter()
router.register("projects", ProjectViewSet, basename="project")
router.register("project-members", ProjectMemberViewSet, basename="project-member")
router.register("project-documents", ProjectDocumentViewSet, basename="project-document")
router.register("project-activities", ProjectActivityViewSet, basename="project-activity")

urlpatterns = router.urls
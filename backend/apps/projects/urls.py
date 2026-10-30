from rest_framework.routers import DefaultRouter

from .views import (
    ProjectActivityViewSet,
    ProjectDocumentViewSet,
    ProjectMemberViewSet,
    ProjectViewSet,
)
from .technical import ProjectTechnicalRecordViewSet
from .handover import ProjectAccessViewSet, ProjectHandoverViewSet
from .tasks import TaskCommentViewSet, TaskViewSet
from .phases import PhaseViewSet

router = DefaultRouter()
router.register("projects", ProjectViewSet, basename="project")
router.register("project-members", ProjectMemberViewSet, basename="project-member")
router.register("project-documents", ProjectDocumentViewSet, basename="project-document")
router.register("project-activities", ProjectActivityViewSet, basename="project-activity")
router.register("project-technical", ProjectTechnicalRecordViewSet, basename="project-technical")
router.register("project-access", ProjectAccessViewSet, basename="project-access")
router.register("project-handovers", ProjectHandoverViewSet, basename="project-handover")
router.register("tasks", TaskViewSet, basename="task")
router.register("task-comments", TaskCommentViewSet, basename="task-comment")
router.register("phases", PhaseViewSet, basename="phase")

urlpatterns = router.urls
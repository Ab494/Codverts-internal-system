from rest_framework.routers import SimpleRouter

from .views import AgendaItemViewSet, AttachmentViewSet, MeetingViewSet

router = SimpleRouter()
router.register("meetings", MeetingViewSet, basename="meeting")
router.register("meeting-agenda", AgendaItemViewSet, basename="meeting-agenda")
router.register("meeting-attachments", AttachmentViewSet, basename="meeting-attachment")

urlpatterns = router.urls

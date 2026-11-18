from rest_framework.routers import SimpleRouter

from .notification_views import NotificationViewSet
from .views import AgendaItemViewSet, AttachmentViewSet, MeetingViewSet

router = SimpleRouter()
router.register("meetings", MeetingViewSet, basename="meeting")
router.register("meeting-agenda", AgendaItemViewSet, basename="meeting-agenda")
router.register("meeting-attachments", AttachmentViewSet, basename="meeting-attachment")
router.register("meeting-notifications", NotificationViewSet, basename="meeting-notification")

urlpatterns = router.urls

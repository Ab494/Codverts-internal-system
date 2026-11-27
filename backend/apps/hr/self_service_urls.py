from django.urls import path

from .documents import MyDocumentDownloadView, MyDocumentsView
from .leave_balances import MyLeaveBalancesView
from .leave_notifications import LeaveNotificationCountView, LeaveNotificationReadView, LeaveNotificationsView
from .leave_policies import AvailableLeaveTypesView
from .self_service import MyContextView, MyProfileView, MyTeamView
from .time_off import MyTimeOffView, TimeOffDecisionView, TimeOffReviewView

urlpatterns = [
    path("context/", MyContextView.as_view(), name="self-service-context"),
    path("profile/", MyProfileView.as_view(), name="self-service-profile"),
    path("documents/", MyDocumentsView.as_view(), name="my-documents"),
    path("documents/<int:pk>/download/", MyDocumentDownloadView.as_view(), name="my-document-download"),
    path("team/", MyTeamView.as_view(), name="self-service-team"),
    path("notifications/", LeaveNotificationsView.as_view(), name="leave-notifications"),
    path("notifications/unread-count/", LeaveNotificationCountView.as_view(), name="leave-notifications-count"),
    path("notifications/read-all/", LeaveNotificationReadView.as_view(), name="leave-notifications-read-all"),
    path("notifications/<int:pk>/read/", LeaveNotificationReadView.as_view(), name="leave-notifications-read"),
    path("time-off/", MyTimeOffView.as_view(), name="time-off-mine"),
    path("time-off/types/", AvailableLeaveTypesView.as_view(), name="time-off-types"),
    path("time-off/balances/", MyLeaveBalancesView.as_view(), name="time-off-balances"),
    path("time-off/review/<str:scope>/", TimeOffReviewView.as_view(), name="time-off-review"),
    path("time-off/review/<str:scope>/<int:pk>/", TimeOffDecisionView.as_view(), name="time-off-decision"),
]

from django.urls import path

from .leave_balances import MyLeaveBalancesView
from .leave_policies import AvailableLeaveTypesView
from .self_service import MyContextView, MyProfileView, MyTeamView
from .time_off import MyTimeOffView, TimeOffDecisionView, TimeOffReviewView

urlpatterns = [
    path("context/", MyContextView.as_view(), name="self-service-context"),
    path("profile/", MyProfileView.as_view(), name="self-service-profile"),
    path("team/", MyTeamView.as_view(), name="self-service-team"),
    path("time-off/", MyTimeOffView.as_view(), name="time-off-mine"),
    path("time-off/types/", AvailableLeaveTypesView.as_view(), name="time-off-types"),
    path("time-off/balances/", MyLeaveBalancesView.as_view(), name="time-off-balances"),
    path("time-off/review/<str:scope>/", TimeOffReviewView.as_view(), name="time-off-review"),
    path("time-off/review/<str:scope>/<int:pk>/", TimeOffDecisionView.as_view(), name="time-off-decision"),
]

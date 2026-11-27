from django.urls import path

from .self_service import MyContextView, MyProfileView, MyTeamView

urlpatterns = [
    path("context/", MyContextView.as_view(), name="self-service-context"),
    path("profile/", MyProfileView.as_view(), name="self-service-profile"),
    path("team/", MyTeamView.as_view(), name="self-service-team"),
]

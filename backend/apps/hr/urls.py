from django.urls import path
from rest_framework.routers import SimpleRouter

from .attendance import AttendanceViewSet
from .documents import EmployeeDocumentViewSet
from .leave_policies import LeaveTypeListView, LeaveTypeUpdateView
from .views import PeopleEmployeeViewSet

router = SimpleRouter()
router.register("employees", PeopleEmployeeViewSet, basename="people-employee")
router.register("attendance", AttendanceViewSet, basename="attendance")
router.register("documents", EmployeeDocumentViewSet, basename="employee-documents")

urlpatterns = router.urls + [
    path("leave-types/", LeaveTypeListView.as_view(), name="leave-types"),
    path("leave-types/<slug:code>/", LeaveTypeUpdateView.as_view(), name="leave-type-update"),
]

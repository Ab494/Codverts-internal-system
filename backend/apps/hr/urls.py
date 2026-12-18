from django.urls import path
from rest_framework.routers import SimpleRouter

from .attendance import AttendanceViewSet
from .contracts import EmploymentContractViewSet
from .documents import EmployeeDocumentViewSet
from .employment_drafts import EmploymentDraftViewSet
from .leave_policies import LeaveTypeListView, LeaveTypeUpdateView
from .next_of_kin import KinViewSet
from .offboarding import OffboardingViewSet
from .onboarding import OnboardingViewSet
from .personal_details import PersonalDetailsView
from .recruitment import ApplicantViewSet, VacancyViewSet
from .views import PeopleEmployeeViewSet

router = SimpleRouter()
router.register(
    r"employees/(?P<employee_id>[0-9]+)/employment-drafts", EmploymentDraftViewSet, basename="employment-draft",
)
router.register(r"employees/(?P<employee_id>[0-9]+)/next-of-kin", KinViewSet, basename="people-kin")
router.register("employees", PeopleEmployeeViewSet, basename="people-employee")
router.register("attendance", AttendanceViewSet, basename="attendance")
router.register("documents", EmployeeDocumentViewSet, basename="employee-documents")
router.register("contracts", EmploymentContractViewSet, basename="employment-contracts")
router.register("vacancies", VacancyViewSet, basename="vacancies")
router.register("applicants", ApplicantViewSet, basename="applicants")

router.register("onboarding", OnboardingViewSet, basename="onboarding")
router.register("offboarding", OffboardingViewSet, basename="offboarding")

urlpatterns = router.urls + [
    path("employees/<int:pk>/personal-details/", PersonalDetailsView.as_view(), name="people-employee-personal-details"),
    path("leave-types/", LeaveTypeListView.as_view(), name="leave-types"),
    path("leave-types/<slug:code>/", LeaveTypeUpdateView.as_view(), name="leave-type-update"),
]

from django.urls import path
from rest_framework.routers import SimpleRouter

from .attendance import AttendanceViewSet
from .contracts import EmploymentContractViewSet
from .documents import EmployeeDocumentViewSet
from .employment_approvals import EmploymentReviewViewSet, EmploymentRouteView, SubmitEmploymentView
from .employment_drafts import EmploymentDraftViewSet
from .employment_register import EmploymentRegisterView
from .leave_policies import LeaveTypeListView, LeaveTypeUpdateView
from .next_of_kin import KinViewSet
from .offboarding import OffboardingViewSet
from .onboarding import OnboardingViewSet
from .personal_details import PersonalDetailsView
from .positions import PositionViewSet
from .recruitment import ApplicantViewSet, VacancyViewSet
from .views import PeopleEmployeeViewSet

router = SimpleRouter()
router.register("positions", PositionViewSet, basename="people-position")
router.register("employment-reviews", EmploymentReviewViewSet, basename="employment-review")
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
    path("employment-changes/", EmploymentRegisterView.as_view(), name="employment-register"),
    path("employment-approval-route/", EmploymentRouteView.as_view(), name="employment-approval-route"),
    path("employees/<int:employee_id>/employment-drafts/<int:pk>/submit/",
         SubmitEmploymentView.as_view(), name="employment-draft-submit"),
    path("employees/<int:pk>/personal-details/", PersonalDetailsView.as_view(), name="people-employee-personal-details"),
    path("leave-types/", LeaveTypeListView.as_view(), name="leave-types"),
    path("leave-types/<slug:code>/", LeaveTypeUpdateView.as_view(), name="leave-type-update"),
]

from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import filters, generics, serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import has_code
from apps.organization.models import EmployeeProfile


def direct_reports(user):
    if not user.is_authenticated:
        return EmployeeProfile.objects.none()
    return EmployeeProfile.objects.filter(supervisor=user).exclude(
        employment_status=EmployeeProfile.EmploymentStatus.TERMINATED
    )


class MyContextSerializer(serializers.Serializer):
    has_profile = serializers.BooleanField()
    is_manager = serializers.BooleanField()
    can_hr = serializers.BooleanField()
    can_payroll = serializers.BooleanField()


class MyProfileSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name")
    email = serializers.EmailField(source="user.email")
    department_name = serializers.CharField(source="department.name", default="")
    supervisor_name = serializers.CharField(source="supervisor.full_name", default="")

    class Meta:
        model = EmployeeProfile
        fields = [
            "full_name", "email", "employee_id", "job_title", "department_name", "supervisor_name",
            "employment_type", "employment_status", "date_hired", "date_ended",
        ]


@method_decorator(never_cache, name="dispatch")
class MyContextView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MyContextSerializer

    def get(self, request):
        user = request.user
        context = {
            "has_profile": EmployeeProfile.objects.filter(user=user).exists(),
            "is_manager": direct_reports(user).exists(),
            "can_hr": has_code(user, "people.view_records") or has_code(user, "people.hire"),
            "can_payroll": has_code(user, "payroll.access"),
        }
        return Response(self.get_serializer(context).data)


@method_decorator(never_cache, name="dispatch")
class MyProfileView(generics.RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MyProfileSerializer
    queryset = EmployeeProfile.objects.select_related("user", "department", "supervisor")

    def get_object(self):
        return get_object_or_404(self.get_queryset(), user=self.request.user)


class DirectReportSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name")
    department_name = serializers.CharField(source="department.name", default="")

    class Meta:
        model = EmployeeProfile
        fields = ["id", "full_name", "job_title", "department_name", "employment_status"]


@method_decorator(never_cache, name="dispatch")
class MyTeamView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = DirectReportSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ["user__first_name", "user__last_name", "job_title", "department__name"]

    def get_queryset(self):
        return direct_reports(self.request.user).select_related("user", "department").order_by(
            "user__first_name", "user__last_name", "pk"
        )

    def list(self, request, *args, **kwargs):
        if not self.get_queryset().exists():
            raise PermissionDenied("You don't have any current direct reports.")
        return super().list(request, *args, **kwargs)

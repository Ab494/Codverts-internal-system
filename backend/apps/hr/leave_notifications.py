from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User

from .models import LeaveNotification, TimeOffRequest


def notify_leave_reviewer(item, employee):
    supervisor = employee.supervisor
    if supervisor is not None and supervisor.is_active and supervisor.pk != employee.user_id:
        LeaveNotification.objects.get_or_create(
            request=item, recipient=supervisor, kind=LeaveNotification.Kind.REVIEW_TEAM,
        )
        return

    hr_users = User.objects.filter(
        is_active=True, roles__grants__code="people.approve_time_off"
    ).exclude(pk=employee.user_id).distinct()
    LeaveNotification.objects.bulk_create([
        LeaveNotification(request=item, recipient=user, kind=LeaveNotification.Kind.REVIEW_HR)
        for user in hr_users
    ], ignore_conflicts=True)


def notify_leave_decision(item):
    item.notifications.filter(
        kind__in=[LeaveNotification.Kind.REVIEW_TEAM, LeaveNotification.Kind.REVIEW_HR],
        read_at__isnull=True,
    ).update(read_at=item.decided_at)
    kind = LeaveNotification.Kind.APPROVED if item.status == TimeOffRequest.Status.APPROVED else LeaveNotification.Kind.DECLINED
    LeaveNotification.objects.get_or_create(request=item, recipient_id=item.employee.user_id, kind=kind)


def my_notifications(request):
    if not request.user.is_authenticated:
        return LeaveNotification.objects.none()
    return LeaveNotification.objects.filter(recipient=request.user)


class LeaveNotificationSerializer(serializers.ModelSerializer):
    message = serializers.SerializerMethodField()
    href = serializers.SerializerMethodField()
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = LeaveNotification
        fields = ["id", "message", "href", "created_at", "is_read"]

    def get_is_read(self, item) -> bool:
        return item.read_at is not None

    def get_message(self, item) -> str:
        if item.kind == LeaveNotification.Kind.APPROVED:
            return "Your leave request was approved."
        if item.kind == LeaveNotification.Kind.DECLINED:
            return "Your leave request was declined."
        if item.request.status != TimeOffRequest.Status.WAITING:
            return "A leave request sent to you has been reviewed."
        return "A leave request is waiting for your review."

    def get_href(self, item) -> str:
        if item.kind == LeaveNotification.Kind.REVIEW_TEAM:
            return "/dashboard/my-team/time-off"
        if item.kind == LeaveNotification.Kind.REVIEW_HR:
            suffix = "?view=reviewed" if item.request.status != TimeOffRequest.Status.WAITING else ""
            return "/dashboard/hr/time-off" + suffix
        return "/dashboard/my-space/time-off"


@method_decorator(never_cache, name="dispatch")
class LeaveNotificationsView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LeaveNotificationSerializer
    pagination_class = None

    def get_queryset(self):
        return my_notifications(self.request).select_related("request")[:25]


class LeaveNotificationCountSerializer(serializers.Serializer):
    count = serializers.IntegerField()


@method_decorator(never_cache, name="dispatch")
class LeaveNotificationCountView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=LeaveNotificationCountSerializer)
    def get(self, request):
        return Response({"count": my_notifications(request).filter(read_at__isnull=True).count()})


class LeaveNotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def post(self, request, pk=None):
        items = my_notifications(request)
        if pk is not None:
            get_object_or_404(items, pk=pk)
            items = items.filter(pk=pk)
        items.filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)

from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import MeetingNotification


class NotificationSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    meeting_title = serializers.CharField(source="meeting.title", read_only=True, default="")
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = MeetingNotification
        fields = [
            "id", "kind", "kind_label", "message", "meeting", "meeting_title", "task",
            "is_read", "read_at", "created_at",
        ]

    def get_is_read(self, obj):
        return obj.read_at is not None


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = MeetingNotification.objects.filter(user=self.request.user).select_related("meeting")
        if self.request.query_params.get("unread") in ("1", "true", "True"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        n = MeetingNotification.objects.filter(user=request.user, read_at__isnull=True).count()
        return Response({"count": n})

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        n = MeetingNotification.objects.filter(user=request.user, read_at__isnull=True).update(
            read_at=timezone.now()
        )
        return Response({"marked": n})

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        obj = self.get_object()
        if obj.read_at is None:
            obj.read_at = timezone.now()
            obj.save(update_fields=["read_at"])
        return Response(self.get_serializer(obj).data)

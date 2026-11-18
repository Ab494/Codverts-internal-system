from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import (
    ModuleRolePermission,
    can_read_module,
    has_code,
    user_role_slugs,
)

from .models import ProjectAccess, ProjectHandover, ProjectMember, ProjectSecretLog
from .vault import decrypt, encrypt
from .technical import (
    SECRET_PATTERN,
    TechnicalOrReceiverPermission,
    deny_if_pending_receiver,
    is_receiver,
    received_project_ids,
)

from .models import ProjectTechnicalRecord
from .technical import TECH_FIELDS

NO_SECRETS = "Never store passwords or tokens here. Keep them in your password manager and note where."
S = ProjectHandover.Status
LOCKED = (S.HANDED_OVER, S.ACCEPTED)


def _reject_secrets(value):
    if SECRET_PATTERN.search(value or ""):
        raise serializers.ValidationError(NO_SECRETS)
    return value


class ProjectAccessSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, trim_whitespace=False, max_length=500
    )
    clear_password = serializers.BooleanField(write_only=True, required=False)
    has_secret = serializers.SerializerMethodField()
    handed_over_to_name = serializers.SerializerMethodField()

    class Meta:
        model = ProjectAccess
        fields = [
            "id", "project", "project_name", "access_type", "label", "url", "host", "username",
            "credentials_reference", "received_from", "received_on", "received_via",
            "verified_on", "notes", "password", "clear_password", "has_secret", "secret_updated_at",
            "in_handover", "handed_over_at", "handed_over_to", "handed_over_to_name",
            "updated_by", "created_at", "updated_at",
        ]
        read_only_fields = [
            "secret_updated_at", "handed_over_at", "handed_over_to",
            "updated_by", "created_at", "updated_at",
        ]

    def validate_credentials_reference(self, value):
        return _reject_secrets(value)

    def validate_notes(self, value):
        return _reject_secrets(value)

    def get_has_secret(self, obj):
        return bool(obj.secret_encrypted)

    def get_handed_over_to_name(self, obj):
        return obj.handed_over_to.full_name if obj.handed_over_to else ""

    def _secret_changes(self, validated_data):
        password = validated_data.pop("password", "")
        clear = validated_data.pop("clear_password", False)
        action = None
        if clear:
            validated_data["secret_encrypted"] = ""
            action = ProjectSecretLog.Action.CLEARED
        elif password:
            validated_data["secret_encrypted"] = encrypt(password)
            action = ProjectSecretLog.Action.SET
        if action:
            validated_data["secret_updated_at"] = timezone.now()
            validated_data["secret_updated_by"] = self.context["request"].user
        return action

    def _log(self, instance, action):
        if action:
            ProjectSecretLog.objects.create(
                access=instance, user=self.context["request"].user, action=action
            )

    @transaction.atomic
    def create(self, validated_data):
        action = self._secret_changes(validated_data)
        instance = super().create(validated_data)
        self._log(instance, action)
        return instance

    @transaction.atomic
    def update(self, instance, validated_data):
        action = self._secret_changes(validated_data)
        instance = super().update(instance, validated_data)
        self._log(instance, action)
        return instance


class ProjectHandoverSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    from_user_name = serializers.SerializerMethodField()
    received_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ProjectHandover
        fields = [
            "id", "project", "project_name", "from_user", "from_user_name",
            "received_by", "received_by_name", "handover_date", "status",
            "handed_over_at", "accepted_at", "return_note",
            "access_received", "source_code_received", "database_received",
            "documentation_received", "verified_working", "notes",
            "updated_by", "created_at", "updated_at",
        ]
        read_only_fields = [
            "from_user", "status", "handed_over_at", "accepted_at", "return_note",
            "verified_working", "updated_by", "created_at", "updated_at",
        ]

    def get_from_user_name(self, obj):
        return obj.from_user.full_name if obj.from_user else ""

    def get_received_by_name(self, obj):
        return obj.received_by.full_name if obj.received_by else ""

    def validate_notes(self, value):
        return _reject_secrets(value)


class _TechnicalBase(viewsets.ModelViewSet):
    permission_classes = [ModuleRolePermission]
    module = "technical"

    def perform_create(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class ProjectAccessViewSet(_TechnicalBase):
    queryset = ProjectAccess.objects.select_related("project")
    serializer_class = ProjectAccessSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ["project", "access_type"]
    search_fields = ["label", "url", "username", "project__name"]
    permission_classes = [TechnicalOrReceiverPermission]
    action_codes = {
        "create": "technical.add_access",
        "update": "technical.edit_access",
        "partial_update": "technical.edit_access",
        "destroy": "technical.delete_access",
        "hand_over": "technical.hand_over_access",
    }

    def get_permissions(self):
        if self.action == "reveal":
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action in ("list", "retrieve") and not can_read_module(self.request.user, "technical"):
            return qs.filter(in_handover=True, project_id__in=received_project_ids(self.request.user))
        return qs

    def perform_create(self, serializer):
        deny_if_pending_receiver(self.request.user, serializer.validated_data["project"].id)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        deny_if_pending_receiver(self.request.user, serializer.instance.project_id)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        deny_if_pending_receiver(self.request.user, instance.project_id)
        super().perform_destroy(instance)

    def _can_reveal(self, user, access):
        if access.in_handover and is_receiver(user, access.project_id):
            return True
        if not can_read_module(user, "technical"):
            return False
        if has_code(user, "technical.reveal_passwords"):
            return True
        if ProjectMember.objects.filter(project=access.project, user=user).exists():
            return True
        handover = getattr(access.project, "handover", None)
        return bool(handover and user.id in (handover.received_by_id, handover.from_user_id))

    @action(detail=False, methods=["post"], url_path="hand-over")
    @transaction.atomic
    def hand_over(self, request):
        try:
            project_id = int(request.data.get("project"))
            ids = {int(i) for i in (request.data.get("ids") or [])}
        except (TypeError, ValueError):
            raise ValidationError("Send the system and the ticked access ids.")
        technical = request.data.get("technical") or []
        if not isinstance(technical, list) or any(t not in TECH_FIELDS for t in technical):
            raise ValidationError("Unknown technical detail ticked.")
        technical = list(dict.fromkeys(technical))
        if not ids and not technical:
            raise ValidationError("Tick at least one access or technical detail to hand over.")
        if not has_code(request.user, "technical.hand_over_access"):
            raise PermissionDenied("Your role cannot hand over access.")
        deny_if_pending_receiver(request.user, project_id)
        rows = ProjectAccess.objects.filter(project_id=project_id, id__in=ids)
        if rows.count() != len(ids):
            raise ValidationError("Some ticked accesses do not belong to this system.")
        to_id = request.data.get("to")
        if to_id in (None, ""):
            handover = ProjectHandover.objects.filter(project_id=project_id).first()
            to_id = handover.received_by_id if handover else None
        elif not get_user_model().objects.filter(pk=to_id).exists():
            raise ValidationError("That person does not exist.")
        count = rows.update(
            in_handover=True,
            handed_over_at=timezone.now(),
            handed_over_to_id=to_id,
            updated_by=request.user,
        )
        handover = ProjectHandover.objects.filter(project_id=project_id).first()
        if not (handover and handover.status == S.ACCEPTED):
            ProjectAccess.objects.filter(project_id=project_id).exclude(id__in=ids).update(
                in_handover=False, handed_over_at=None, handed_over_to=None
            )
        if handover and handover.status in (S.DRAFT, S.RETURNED) and not handover.access_received:
            handover.access_received = True
            handover.save(update_fields=["access_received", "updated_at"])
        record = ProjectTechnicalRecord.objects.filter(project_id=project_id).first()
        if technical and record is None:
            raise ValidationError("No technical details are recorded for this system.")
        empty = [t for t in technical if not getattr(record, t)]
        if empty:
            raise ValidationError(
                "These technical details are empty and cannot be handed over: " + ", ".join(empty) + "."
            )
        if record is not None:
            current = record.handed_over_fields or []
            if handover and handover.status == S.ACCEPTED:
                new = sorted(set(current) | set(technical))
            else:
                new = technical
            if new != current:
                record.handed_over_fields = new
                record.updated_by = request.user
                record.save(update_fields=["handed_over_fields", "updated_by", "updated_at"])
        return Response({"handed_over": count, "technical": len(technical)})

    @action(detail=True, methods=["post"])
    def reveal(self, request, pk=None):
        access = self.get_object()
        if not self._can_reveal(request.user, access):
            raise PermissionDenied("You do not have access to this password.")
        if not access.secret_encrypted:
            raise ValidationError("No password is stored for this entry.")
        value = decrypt(access.secret_encrypted)
        ProjectSecretLog.objects.create(
            access=access, user=request.user, action=ProjectSecretLog.Action.REVEALED
        )
        return Response({"password": value}, headers={"Cache-Control": "no-store"})


class ProjectHandoverViewSet(_TechnicalBase):
    queryset = ProjectHandover.objects.select_related("project", "from_user", "received_by")
    serializer_class = ProjectHandoverSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["project", "status", "received_by", "from_user"]
    permission_classes = [TechnicalOrReceiverPermission]
    action_codes = {
        "create": "handover.start",
        "update": "handover.start",
        "partial_update": "handover.start",
        "destroy": "handover.start",
        "submit": "handover.start",
    }

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action in ("list", "retrieve") and not can_read_module(self.request.user, "technical"):
            return qs.filter(received_by=self.request.user, status__in=(S.HANDED_OVER, S.ACCEPTED))
        return qs

    def get_permissions(self):
        if self.action in ("accept", "send_back"):
            return [IsAuthenticated()]
        return super().get_permissions()

    def perform_create(self, serializer):
        serializer.save(updated_by=self.request.user, from_user=self.request.user)

    def perform_update(self, serializer):
        if serializer.instance.status in LOCKED:
            raise ValidationError("This handover has been sent and can no longer be edited.")
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        if instance.status in LOCKED:
            raise ValidationError("A sent handover cannot be deleted.")
        super().perform_destroy(instance)

    def _receiver_only(self, request, handover):
        if not (request.user.is_superuser or request.user == handover.received_by):
            raise PermissionDenied("Only the person receiving this handover can do that.")
        if handover.status != S.HANDED_OVER:
            raise ValidationError("This handover is not waiting for a response.")

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        h = self.get_object()
        if h.status not in (S.DRAFT, S.RETURNED):
            raise ValidationError("This handover has already been sent.")
        if not h.received_by_id:
            raise ValidationError("Choose who is receiving this handover first.")
        h.status = S.HANDED_OVER
        h.handed_over_at = timezone.now()
        h.handover_date = h.handover_date or timezone.localdate()
        h.return_note = ""
        h.updated_by = request.user
        h.save()
        return Response(self.get_serializer(h).data)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        h = self.get_object()
        self._receiver_only(request, h)
        if request.data.get("verified") is not True:
            raise ValidationError("Confirm that you tested the access before accepting.")
        checklist = (h.access_received, h.source_code_received, h.database_received, h.documentation_received)
        if not (h.project.accesses.filter(in_handover=True).exists() or any(checklist)):
            raise ValidationError("Nothing was handed over: no ticked logins and no checklist items.")
        h.status = S.ACCEPTED
        h.verified_working = True
        h.accepted_at = timezone.now()
        h.updated_by = request.user
        h.save()
        h.project.accesses.filter(verified_on__isnull=True).update(verified_on=timezone.localdate())
        ProjectMember.objects.get_or_create(
            project=h.project,
            user_id=h.received_by_id,
            defaults={"role": ProjectMember.Role.DEVELOPER},
        )
        return Response(self.get_serializer(h).data)

    @action(detail=True, methods=["post"], url_path="return")
    def send_back(self, request, pk=None):
        h = self.get_object()
        self._receiver_only(request, h)
        note = str(request.data.get("note", "")).strip()
        if not note:
            raise ValidationError("Say what is missing or wrong so it can be fixed.")
        h.status = S.RETURNED
        h.return_note = note
        h.updated_by = request.user
        h.save()
        return Response(self.get_serializer(h).data)

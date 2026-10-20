from django.contrib.auth.signals import user_logged_in
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView


class AuditedTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Sends Django's user_logged_in signal after a successful token request,
    so the audit app records the login. simpleJWT does not do this itself."""

    def validate(self, attrs):
        data = super().validate(attrs)
        user_logged_in.send(
            sender=self.user.__class__,
            request=self.context.get("request"),
            user=self.user,
        )
        return data


class AuditedTokenObtainPairView(TokenObtainPairView):
    serializer_class = AuditedTokenObtainPairSerializer
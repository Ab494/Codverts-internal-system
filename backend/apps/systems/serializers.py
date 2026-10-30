from rest_framework import serializers

from .models import Deployment, Module, System


def _full_name(user):
    return user.full_name if user else ""


class SystemSerializer(serializers.ModelSerializer):
    owner_name = serializers.SerializerMethodField()
    module_count = serializers.IntegerField(read_only=True, default=0)
    deployment_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = System
        fields = [
            "id", "name", "kind", "status", "description", "owner", "owner_name",
            "repository_url", "module_count", "deployment_count", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_owner_name(self, obj):
        return _full_name(obj.owner)


class ModuleSerializer(serializers.ModelSerializer):
    system_name = serializers.CharField(source="system.name", read_only=True)
    owner_name = serializers.SerializerMethodField()

    class Meta:
        model = Module
        fields = [
            "id", "system", "system_name", "name", "description", "status", "owner", "owner_name",
            "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_owner_name(self, obj):
        return _full_name(obj.owner)


class DeploymentSerializer(serializers.ModelSerializer):
    system_name = serializers.CharField(source="system.name", read_only=True)
    client_name = serializers.CharField(source="client.name", read_only=True)

    class Meta:
        model = Deployment
        fields = [
            "id", "system", "system_name", "client", "client_name", "status", "environment_url",
            "host", "started_on", "plan", "monthly_price", "notes", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, attrs):
        inst = self.instance
        system = attrs.get("system") or (inst.system if inst else None)
        plan = attrs.get("plan", inst.plan if inst else "")
        price = attrs.get("monthly_price", inst.monthly_price if inst else None)
        if system and system.kind != System.Kind.SAAS and (plan or price is not None):
            raise serializers.ValidationError({"plan": "Plan and monthly price apply to SaaS systems only."})
        return attrs

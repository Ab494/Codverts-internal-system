from rest_framework import serializers

from .models import Deployment, Module, System


def _full_name(user):
    return user.full_name if user else ""


def _project_for(attrs, inst):
    """The project a module or deployment belongs to. Old callers send only a system: use its first project."""
    project = attrs.get("project") or (inst.project if inst else None)
    if project is None:
        system = attrs.get("system") or (inst.system if inst else None)
        if system is not None:
            project = system.projects.order_by("id").first()
            if project is None:
                raise serializers.ValidationError({"system": "This system has no project yet."})
            attrs["project"] = project
    if project is None:
        raise serializers.ValidationError({"project": "Choose the system this belongs to."})
    return project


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
    project_name = serializers.CharField(source="project.name", read_only=True, default="")
    system_name = serializers.CharField(source="system.name", read_only=True, default="")
    owner_name = serializers.SerializerMethodField()

    class Meta:
        model = Module
        fields = [
            "id", "project", "project_name", "system", "system_name", "name", "description", "status",
            "owner", "owner_name", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_owner_name(self, obj):
        return _full_name(obj.owner)

    def validate(self, attrs):
        inst = self.instance
        project = _project_for(attrs, inst)
        name = attrs.get("name", inst.name if inst else "")
        clash = Module.objects.filter(project=project, name__iexact=name)
        if inst:
            clash = clash.exclude(pk=inst.pk)
        if clash.exists():
            raise serializers.ValidationError({"name": "This system already has a module with that name."})
        return attrs


class DeploymentSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True, default="")
    system_name = serializers.CharField(source="system.name", read_only=True, default="")
    client_name = serializers.CharField(source="client.name", read_only=True)

    class Meta:
        model = Deployment
        fields = [
            "id", "project", "project_name", "system", "system_name", "client", "client_name", "status",
            "environment", "environment_url", "host", "started_on", "plan", "monthly_price", "notes", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, attrs):
        inst = self.instance
        project = _project_for(attrs, inst)
        plan = attrs.get("plan", inst.plan if inst else "")
        price = attrs.get("monthly_price", inst.monthly_price if inst else None)
        if project.kind != "saas" and (plan or price is not None):
            raise serializers.ValidationError({"plan": "Plan and monthly price apply to SaaS systems only."})
        return attrs

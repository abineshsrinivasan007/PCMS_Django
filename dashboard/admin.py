from django.contrib import admin
from django.contrib.auth.models import User
from .models import (
    Project, Version, Config, ApiKey, ProjectMember,
    AuditLog, SiteCredential, ProviderSubscription, ConfigTemplate
)

class VersionAdmin(admin.ModelAdmin):
    """Custom admin for Version that pre-nulls AuditLog FK references before deletion."""
    def delete_queryset(self, request, queryset):
        for version in queryset:
            AuditLog.objects.filter(version=version).update(version=None)
            version.api_keys.all().delete()
            version.configs.all().delete()
        queryset.delete()

    def delete_model(self, request, obj):
        AuditLog.objects.filter(version=obj).update(version=None)
        obj.api_keys.all().delete()
        obj.configs.all().delete()
        obj.delete()

class ProjectAdmin(admin.ModelAdmin):
    """Custom admin for Project that pre-nulls AuditLog FK references before deletion."""
    def delete_queryset(self, request, queryset):
        for project in queryset:
            AuditLog.objects.filter(project=project).update(project=None, version=None)
            for version in project.versions.all():
                AuditLog.objects.filter(version=version).update(version=None)
                version.api_keys.all().delete()
                version.configs.all().delete()
                version.delete()
        queryset.delete()

    def delete_model(self, request, obj):
        AuditLog.objects.filter(project=obj).update(project=None, version=None)
        for version in obj.versions.all():
            AuditLog.objects.filter(version=version).update(version=None)
            version.api_keys.all().delete()
            version.configs.all().delete()
            version.delete()
        obj.delete()

admin.site.register(Project, ProjectAdmin)
admin.site.register(Version, VersionAdmin)
admin.site.register(Config)
admin.site.register(ApiKey)
admin.site.register(ProjectMember)
admin.site.register(AuditLog)
admin.site.register(SiteCredential)
admin.site.register(ProviderSubscription)
admin.site.register(ConfigTemplate)
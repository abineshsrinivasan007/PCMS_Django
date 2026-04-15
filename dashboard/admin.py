from django.contrib import admin
from .models import Project, Version, Config, ApiKey
# Register your models here.

admin.site.register(Project)
admin.site.register(Version)
admin.site.register(Config)
admin.site.register(ApiKey)

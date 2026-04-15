import os
import django
import secrets

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import Project

def populate_tokens():
    projects = Project.objects.filter(api_token__isnull=True)
    count = 0
    for p in projects:
        p.api_token = f"proj_{secrets.token_urlsafe(24)}"
        p.save()
        count += 1
    print(f"Updated {count} projects with new API tokens.")

if __name__ == "__main__":
    populate_tokens()

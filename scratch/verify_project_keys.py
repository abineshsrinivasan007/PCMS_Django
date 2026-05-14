
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import Project, ApiKey

token = 'proj_UyQibGOTAfYEG5bwzUCamCiSfxjJ8j6t'
p = Project.objects.filter(api_token=token).first()

if p:
    print(f"Project Found: {p.name}")
    keys = p.api_keys.all()
    if keys.exists():
        print("Associated Keys:")
        for k in keys:
            print(f" - {k.key_name} ({k.service})")
    else:
        print("No keys associated with this project.")
else:
    print(f"Project with token {token} NOT FOUND in database.")

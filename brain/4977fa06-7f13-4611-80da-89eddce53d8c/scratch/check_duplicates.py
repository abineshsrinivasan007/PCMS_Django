import os
import django
import sys

# Add the current directory to the python path
sys.path.append(os.getcwd())

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import SiteCredential
from django.db.models import Count

print("--- Checking for SiteCredential Duplicates ---")
duplicates = SiteCredential.objects.values('name', 'credential_value').annotate(count=Count('id')).filter(count__gt=1)

if not duplicates:
    print("No exact duplicates found by (name + value).")
else:
    for dup in duplicates:
        print(f"Found {dup['count']} records for name='{dup['name']}' with the same key.")

print("\n--- List of all SiteCredentials ---")
all_creds = SiteCredential.objects.all().order_by('name')
for c in all_creds:
    print(f"ID: {c.id} | Name: {c.name} | Service: {c.service_name} | Key: {c.credential_value[:10]}...")

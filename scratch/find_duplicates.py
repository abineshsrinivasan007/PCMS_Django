
import os
import django
from django.db.models import Count

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import ApiKey

# Find duplicate names
dups = ApiKey.objects.values('key_name').annotate(name_count=Count('id')).filter(name_count__gt=1)

if dups.exists():
    print("--- Duplicate Key Names Found ---")
    for d in dups:
        name = d['key_name']
        count = d['name_count']
        print(f"Key: {name} (x{count})")
        # List the actual IDs and their services
        keys = ApiKey.objects.filter(key_name=name)
        for k in keys:
            print(f"  - ID: {k.id} | Service: {k.service} | Projects: {[p.name for p in k.projects.all()]}")
else:
    print("No duplicate key names found in the database.")

# Also check for duplicate values (just in case)
val_dups = ApiKey.objects.values('key_value').annotate(val_count=Count('id')).filter(val_count__gt=1)
if val_dups.exists():
    print("\n--- Duplicate Key Values Found ---")
    for v in val_dups:
        # Don't print the actual key for security, just the count
        print(f"Value Hash Duplicate (x{v['val_count']})")

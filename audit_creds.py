from dashboard.models import SiteCredential
from django.db.models import Count

print("--- SiteCredential Audit ---")
creds = SiteCredential.objects.all()
print(f"Total Records: {creds.count()}")

for c in creds:
    # Use the actual field names from your model (name, value, etc)
    print(f"ID: {c.id} | Name: {c.site_name} | Key: {c.credential_value[:10]}...")

# Find duplicates by value
duplicates = SiteCredential.objects.values('credential_value').annotate(count=Count('id')).filter(count__gt=1)
print("\n--- Duplicate Values Found ---")
for d in duplicates:
    print(f"Value Snippet: {d['credential_value'][:10]}... | Count: {d['count']}")

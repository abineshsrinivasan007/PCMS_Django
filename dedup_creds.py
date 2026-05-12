from dashboard.models import SiteCredential
from django.db import transaction

print("--- Professional Credential Deduplication ---")

# We deduplicate based on the actual secret key (credential_value)
all_values = SiteCredential.objects.values_list('credential_value', flat=True).distinct()

for val in all_values:
    # Get all records with this value
    matches = SiteCredential.objects.filter(credential_value=val).order_by('id')
    if matches.count() > 1:
        primary = matches[0]
        duplicates = matches[1:]
        
        print(f"Cleaning up {matches.count()} records for key snippet: {val[:10]}...")
        print(f"  Keeping Primary: ID {primary.id} ({primary.name})")
        
        for dup in duplicates:
            # If the duplicate has an email and the primary doesn't, copy it over
            if dup.account_email and not primary.account_email:
                primary.account_email = dup.account_email
                primary.save()
                print(f"  Merged Email: {dup.account_email}")
            
            print(f"  Deleting Duplicate: ID {dup.id} ({dup.name})")
            dup.delete()

print("\nCleanup Complete. Refresh your page.")

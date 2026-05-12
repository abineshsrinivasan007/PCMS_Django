from dashboard.models import SiteCredential
import collections

print("--- Deep Fingerprint Deduplication ---")

creds = SiteCredential.objects.all()
fingerprints = collections.defaultdict(list)

for c in creds:
    # Use the masked display or the last 4 characters as a fingerprint
    # Assuming masked_display ends with the last 4 chars
    fingerprint = c.masked_display
    fingerprints[fingerprint].append(c)

for fp, matches in fingerprints.items():
    if len(matches) > 1:
        primary = matches[0]
        duplicates = matches[1:]
        
        print(f"Found {len(matches)} matches for fingerprint: {fp}")
        print(f"  Keeping: ID {primary.id} ({primary.name})")
        
        for dup in duplicates:
            print(f"  Deleting: ID {dup.id} ({dup.name})")
            dup.delete()

print("\nDeep Cleanup Complete.")

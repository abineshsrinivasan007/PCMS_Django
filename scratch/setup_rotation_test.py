
import os
import django
from django.utils import timezone
from datetime import timedelta

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import ApiKey

# 1. Find or create a test key
key = ApiKey.objects.filter(key_name='Rotation Test Key').first()
if not key:
    # Try to find any key if test key doesn't exist
    key = ApiKey.objects.first()

if key:
    print(f"Setting up Rotation Alert test for key: {key.key_name}")
    
    # 2. Make it overdue
    key.rotation_duration_days = 30
    # Set last_rotated_at to 40 days ago (so it's overdue by 10 days)
    key.last_rotated_at = timezone.now() - timedelta(days=40)
    
    # 3. Set alert email
    key.alert_email = 'abinesh.srinivasan@luminad.com'
    
    # 4. Clear last alert timestamp so it fires NOW
    key.last_rotation_alert_sent_at = None
    
    key.save()
    print("Key is now in OVERDUE status. Ready for test.")
else:
    print("No API keys found to test with.")

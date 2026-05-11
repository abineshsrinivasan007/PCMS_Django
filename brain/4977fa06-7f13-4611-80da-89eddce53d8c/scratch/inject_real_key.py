import os
import django
import sys

sys.path.append(os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import SiteCredential

# The real key from test_openai.py
real_key = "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"

# Update or create the OpenAI Admin credential
cred, created = SiteCredential.objects.update_or_create(
    service_name="OpenAI",
    name="OpenAI Admin Key",
    defaults={
        'credential_value': real_key
    }
)

print(f"Successfully {'created' if created else 'updated'} OpenAI Admin Key in the database!")

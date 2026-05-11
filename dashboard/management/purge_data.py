import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import AnthropicCostReport, DailyCostSummary, AnthropicUsageAnalytics

print("[*] Purging old incorrect data...")
AnthropicCostReport.objects.all().delete()
DailyCostSummary.objects.all().delete()
AnthropicUsageAnalytics.objects.all().delete()
print("[+] Data purged. You can now run the sync command.")


import os
import django
from decimal import Decimal
from django.utils import timezone

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import ProviderSubscription, AnthropicCostReport, UsageAlert

# 1. Clean up old alerts so we can fire again
UsageAlert.objects.filter(alert_type='budget_exceeded').delete()

# 2. Update Subscription for test
sub = ProviderSubscription.objects.filter(provider_name='anthropic').first()
if sub:
    sub.monthly_budget = Decimal('0.01') # Very low budget
    sub.warning_threshold_percent = 50
    sub.critical_threshold_percent = 80
    sub.alert_email = 'abinesh.srinivasan@luminad.com'
    sub.is_active = True
    sub.save()
    print(f"Updated subscription {sub.id} with $0.01 budget and alert email.")

# 3. Ensure we have at least some cost
cost_exists = AnthropicCostReport.objects.filter(actual_cost__gt=0).exists()
if not cost_exists:
    # Create a dummy cost for today if none exists
    AnthropicCostReport.objects.create(
        period_start=timezone.now().date(),
        period_end=timezone.now().date(),
        model='claude-3-opus-20240229',
        input_tokens=1000,
        output_tokens=500,
        actual_cost=Decimal('0.10')
    )
    print("Created dummy cost of $0.10 to trigger alert.")
else:
    print("Existing costs found.")

print("Setup complete for Alert Test.")

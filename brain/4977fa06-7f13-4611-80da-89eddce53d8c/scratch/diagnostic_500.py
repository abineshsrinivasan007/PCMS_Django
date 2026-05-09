import os
import django
import sys
from decimal import Decimal
from datetime import timedelta

# Add the current directory to the python path
sys.path.append(os.getcwd())

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import (
    AnthropicUsageAnalytics, DailyCostSummary, ApiKeyCostSummary, 
    AnthropicAPIKey, AnthropicUser, AnthropicRateLimit, UsageAlert,
    ProviderSubscription
)
from django.utils import timezone
from django.db.models import Sum

print("--- Starting Diagnostic for AnthropicAnalyticsView ---")

try:
    # 1. Test Total Metrics
    print("Testing Total Metrics (30 days)...")
    thirty_days_ago = timezone.now().date() - timedelta(days=30)
    usage = AnthropicUsageAnalytics.objects.filter(date__gte=thirty_days_ago)
    total_in = usage.aggregate(total=Sum('input_tokens'))['total'] or 0
    print(f"Total In: {total_in}")

    # 2. Test Daily Trends
    print("Testing Daily Trends...")
    costs = DailyCostSummary.objects.filter(date__gte=thirty_days_ago)
    daily_trends = list(costs.values('date').annotate(
        total_in=Sum('input_tokens'),
        total_out=Sum('output_tokens'),
        total_cost=Sum('total_cost')
    ).order_by('date'))
    print(f"Daily Trends count: {len(daily_trends)}")

    # 3. Test Per-Key Cost
    print("Testing Per-Key Cost (Current Month)...")
    current_month = timezone.now().strftime("%Y-%m")
    key_costs = list(ApiKeyCostSummary.objects.filter(
        year_month=current_month
    ).order_by('-total_cost')[:10])
    print(f"Key Costs count: {len(key_costs)}")

    print("\n--- Diagnostic Successful! No errors found in View Logic. ---")

except Exception as e:
    print("\n!!! DIAGNOSTIC FAILED !!!")
    import traceback
    traceback.print_exc()
    sys.exit(1)

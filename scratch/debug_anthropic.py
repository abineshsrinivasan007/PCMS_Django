
import os
import django
from decimal import Decimal
from django.db.models import Min, Max, Sum

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import ProviderSubscription, AnthropicCostReport

# 1. Force update budgets for all Anthropic subs
updated = ProviderSubscription.objects.filter(provider_name='anthropic').update(monthly_budget=Decimal('1000.00'))
print(f"Updated {updated} Anthropic subscriptions to $1000 budget.")

# 2. Check total spend and date range
total = AnthropicCostReport.objects.aggregate(total=Sum('actual_cost'))['total'] or 0
stats = AnthropicCostReport.objects.aggregate(first=Min('period_start'), last=Max('period_start'))

print(f"Total Anthropic Spend in DB: ${total}")
print(f"Data Range: {stats['first']} to {stats['last']}")

# 3. Check for specific records today/this week
from django.utils import timezone
today = timezone.now().date()
today_count = AnthropicCostReport.objects.filter(period_start=today).count()
print(f"Records for Today ({today}): {today_count}")

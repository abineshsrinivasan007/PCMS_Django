# =========================================================
# OPENAI ENTERPRISE GOVERNANCE ANALYTICS ENGINE
# =========================================================
#
# FEATURES
# ---------------------------------------------------------
# ✅ REAL OpenAI Usage Analytics
# ✅ REAL OpenAI Costs API
# ✅ REAL Dollar Spend
# ✅ Model Analytics
# ✅ Daily Spend Analytics
# ✅ Governance Dashboard
# ✅ Budget Tracking
# ✅ Production-Level Architecture
#
# =========================================================

import requests
import json
import datetime
import urllib.parse
from collections import defaultdict

# =========================================================
# CONFIGURATION
# =========================================================

OPENAI_ADMIN_API_KEY = ""

BASE_URL = "https://api.openai.com/v1"

HEADERS = {
    "Authorization": f"Bearer {OPENAI_ADMIN_API_KEY}",
    "Content-Type": "application/json"
}

MONTHLY_BUDGET_USD = 5000

WARNING_THRESHOLD = 80
CRITICAL_THRESHOLD = 95

# =========================================================
# DATE RANGE
# =========================================================

today = datetime.datetime.utcnow()

start_time = int(
    (
        today - datetime.timedelta(days=30)
    ).timestamp()
)

end_time = int(today.timestamp())

# =========================================================
# SAFE API FUNCTION
# =========================================================

def safe_get(url):

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=60
        )

        print("\nSTATUS:", response.status_code)

        if response.status_code != 200:

            print(response.text)
            return None

        return response.json()

    except Exception as e:

        print("\nERROR:", str(e))
        return None

# =========================================================
# FETCH COMPLETIONS USAGE
# =========================================================

usage_url = (
    f"{BASE_URL}/organization/usage/completions"
    f"?start_time={start_time}"
    f"&end_time={end_time}"
    f"&bucket_width=1d"
)

print("\n" + "=" * 100)
print("FETCHING OPENAI USAGE ANALYTICS")
print("=" * 100)

usage_data = safe_get(usage_url)

# =========================================================
# FETCH COST ANALYTICS
# =========================================================

cost_url = (
    f"{BASE_URL}/organization/costs"
    f"?start_time={start_time}"
    f"&end_time={end_time}"
    f"&bucket_width=1d"
)

print("\n" + "=" * 100)
print("FETCHING OPENAI COST ANALYTICS")
print("=" * 100)

cost_data = safe_get(cost_url)

# =========================================================
# VALIDATION
# =========================================================

if not usage_data:

    print("\nFAILED TO FETCH USAGE DATA")
    exit()

if not cost_data:

    print("\nFAILED TO FETCH COST DATA")
    exit()

# =========================================================
# ANALYTICS STORAGE
# =========================================================

total_input_tokens = 0
total_output_tokens = 0
total_requests = 0
total_cost = 0

model_analytics = defaultdict(lambda: {
    "input_tokens": 0,
    "output_tokens": 0,
    "requests": 0
})

daily_costs = []

# =========================================================
# PROCESS USAGE DATA
# =========================================================

print("\n" + "=" * 100)
print("PROCESSING USAGE DATA")
print("=" * 100)

for bucket in usage_data.get("data", []):

    bucket_start = bucket.get("start_time")

    results = bucket.get("results", [])

    for item in results:

        model = item.get("model", "UNKNOWN")

        input_tokens = item.get(
            "input_tokens", 0
        )

        output_tokens = item.get(
            "output_tokens", 0
        )

        num_requests = item.get(
            "num_model_requests", 0
        )

        total_input_tokens += input_tokens
        total_output_tokens += output_tokens
        total_requests += num_requests

        model_analytics[model][
            "input_tokens"
        ] += input_tokens

        model_analytics[model][
            "output_tokens"
        ] += output_tokens

        model_analytics[model][
            "requests"
        ] += num_requests

# =========================================================
# PROCESS COST DATA
# =========================================================

print("\n" + "=" * 100)
print("PROCESSING COST DATA")
print("=" * 100)

for bucket in cost_data.get("data", []):

    bucket_start = bucket.get("start_time")

    results = bucket.get("results", [])

    daily_cost = 0

    for item in results:

        amount = item.get(
            "amount", {}
        )

        value = amount.get("value", 0)

        total_cost += value
        daily_cost += value

    daily_costs.append({
        "date": bucket_start,
        "cost": round(daily_cost, 4)
    })

# =========================================================
# GOVERNANCE CALCULATIONS
# =========================================================

remaining_budget = (
    MONTHLY_BUDGET_USD - total_cost
)

usage_percent = (
    total_cost / MONTHLY_BUDGET_USD
) * 100

# =========================================================
# ALERT ENGINE
# =========================================================

alerts = []

if usage_percent >= CRITICAL_THRESHOLD:

    alerts.append({
        "severity": "CRITICAL",
        "message": "Budget exceeded 95%"
    })

elif usage_percent >= WARNING_THRESHOLD:

    alerts.append({
        "severity": "WARNING",
        "message": "Budget exceeded 80%"
    })

if remaining_budget < 500:

    alerts.append({
        "severity": "WARNING",
        "message": "Remaining budget below $500"
    })

# =========================================================
# FINAL DASHBOARD
# =========================================================

print("\n" + "=" * 100)
print("OPENAI ENTERPRISE GOVERNANCE DASHBOARD")
print("=" * 100)

print("\nTOTAL INPUT TOKENS:")
print(f"{total_input_tokens:,}")

print("\nTOTAL OUTPUT TOKENS:")
print(f"{total_output_tokens:,}")

print("\nTOTAL REQUESTS:")
print(f"{total_requests:,}")

print("\nREAL OPENAI SPEND:")
print(f"${total_cost:,.2f}")

print("\nMONTHLY BUDGET:")
print(f"${MONTHLY_BUDGET_USD:,.2f}")

print("\nREMAINING BUDGET:")
print(f"${remaining_budget:,.2f}")

print("\nUSAGE PERCENT:")
print(f"{usage_percent:.2f}%")

# =========================================================
# MODEL ANALYTICS
# =========================================================

print("\n" + "=" * 100)
print("MODEL ANALYTICS")
print("=" * 100)

sorted_models = sorted(
    model_analytics.items(),
    key=lambda x: x[1]["input_tokens"],
    reverse=True
)

for model, stats in sorted_models:

    print("\nMODEL:", model)

    print("Input Tokens:",
          f"{stats['input_tokens']:,}")

    print("Output Tokens:",
          f"{stats['output_tokens']:,}")

    print("Requests:",
          f"{stats['requests']:,}")

# =========================================================
# DAILY COST ANALYTICS
# =========================================================

print("\n" + "=" * 100)
print("DAILY COST ANALYTICS")
print("=" * 100)

for row in daily_costs[:15]:

    print(json.dumps(row, indent=2))

# =========================================================
# ALERTS
# =========================================================

print("\n" + "=" * 100)
print("GOVERNANCE ALERTS")
print("=" * 100)

if not alerts:

    print("\nNO ACTIVE ALERTS")

else:

    for alert in alerts:

        print("\nSEVERITY:",
              alert["severity"])

        print("MESSAGE:",
              alert["message"])

# =========================================================
# COMPLETE
# =========================================================

print("\n" + "=" * 100)
print("OPENAI GOVERNANCE ANALYTICS COMPLETE")
print("=" * 100)
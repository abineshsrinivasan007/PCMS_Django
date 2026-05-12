"""
Full Anthropic Admin API sync service.
Fetches usage with group_by model + api_key, handles ALL pagination,
calculates costs, and saves to DailyCostSummary + ApiKeyCostSummary.
Also fetches: rate limits, actual cost report, Claude Code usage.
"""
import datetime
import urllib.parse
import requests
from decimal import Decimal
from django.db import transaction
from django.utils import timezone

from dashboard.models import (
    SiteCredential,
    AnthropicAPIKey,
    AnthropicUser,
    AnthropicWorkspace,
    AnthropicOrganization,
    AnthropicUsageAnalytics,
    DailyCostSummary,
    ApiKeyCostSummary,
    AnthropicRateLimit,
    AnthropicCostReport,
    AnthropicClaudeCodeUsage,
)
from dashboard.services.cost_service import calculate_cost


def _get_admin_key() -> str:
    cred = SiteCredential.objects.filter(
        service_name__icontains="Anthropic",
        name__icontains="Admin",
    ).first()
    if not cred:
        raise ValueError("Anthropic Admin credential not found in database.")
    return cred.decrypted_value


def _headers() -> dict:
    return {
        "x-api-key": _get_admin_key(),
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }


def _fetch_paginated(base_url: str, hdrs: dict) -> list:
    """Follow has_more / next_page pagination and return all data items."""
    results = []
    url = base_url
    while True:
        resp = requests.get(url, headers=hdrs, timeout=30)
        if resp.status_code != 200:
            print(f"  [!] API error {resp.status_code}: {resp.text[:200]}")
            break
        data = resp.json()
        results.extend(data.get("data", []))
        if not data.get("has_more"):
            break
        next_page = data.get("next_page")
        if not next_page:
            break
        sep = "&" if "?" in base_url else "?"
        url = f"{base_url}{sep}page={next_page}"
    return results


def sync_users(hdrs: dict):
    print("  [*] Syncing users...")
    users = _fetch_paginated(
        "https://api.anthropic.com/v1/organizations/users?limit=100", hdrs
    )
    for u in users:
        added_date = None
        raw_date = u.get("added_at")
        if raw_date:
            try:
                added_date = datetime.datetime.fromisoformat(
                    raw_date.replace("Z", "+00:00")
                )
            except ValueError:
                pass
        AnthropicUser.objects.update_or_create(
            user_id=u["id"],
            defaults={
                "name": u.get("name"),
                "email": u.get("email"),
                "role": u.get("role"),
                "added_date": added_date,
            },
        )
    print(f"  [+] {len(users)} users synced.")


def sync_workspaces(hdrs: dict):
    print("  [*] Syncing workspaces...")
    workspaces = _fetch_paginated(
        "https://api.anthropic.com/v1/organizations/workspaces?limit=100", hdrs
    )
    for w in workspaces:
        created_at = None
        raw_date = w.get("created_at")
        if raw_date:
            try:
                created_at = datetime.datetime.fromisoformat(
                    raw_date.replace("Z", "+00:00")
                )
            except ValueError:
                pass
        AnthropicWorkspace.objects.update_or_create(
            workspace_id=w["id"],
            defaults={"name": w.get("name", "Unnamed"), "created_at": created_at},
        )
    print(f"  [+] {len(workspaces)} workspaces synced.")


def sync_api_keys(hdrs: dict):
    print("  [*] Syncing API keys...")
    keys = _fetch_paginated(
        "https://api.anthropic.com/v1/organizations/api_keys?limit=100", hdrs
    )
    for k in keys:
        created_by = None
        raw_creator = k.get("created_by")
        if raw_creator:
            created_by = AnthropicUser.objects.filter(user_id=raw_creator).first()

        workspace = None
        raw_ws = k.get("workspace_id")
        if raw_ws:
            workspace = AnthropicWorkspace.objects.filter(workspace_id=raw_ws).first()

        created_at = None
        raw_date = k.get("created_at")
        if raw_date:
            try:
                created_at = datetime.datetime.fromisoformat(
                    raw_date.replace("Z", "+00:00")
                )
            except ValueError:
                pass

        AnthropicAPIKey.objects.update_or_create(
            key_id=k["id"],
            defaults={
                "name": k.get("name", "Unknown"),
                "status": k.get("status", "unknown"),
                "created_by": created_by,
                "workspace": workspace,
                "created_at": created_at,
            },
        )
    print(f"  [+] {len(keys)} API keys synced.")


def sync_rate_limits(hdrs: dict):
    """
    Fetch and store organization rate limits from /organizations/rate_limits.
    Real schema: each item has group_type, models (list), and nested limits[] array.
    """
    print("  [*] Syncing rate limits...")
    resp = requests.get(
        "https://api.anthropic.com/v1/organizations/rate_limits",
        headers=hdrs,
        timeout=30,
    )
    if resp.status_code != 200:
        print(f"  [!] Rate limits API error {resp.status_code}: {resp.text[:200]}")
        return

    data = resp.json()
    groups = data.get("data", []) if isinstance(data, dict) else data
    saved = 0

    for group in groups:
        group_type = group.get("group_type", "unknown")
        models_list = group.get("models") or []
        nested_limits = group.get("limits", [])

        # Extract specific limit values from nested list
        rpm = next((l["value"] for l in nested_limits if l["type"] == "requests_per_minute"), 0)
        tpm = next((l["value"] for l in nested_limits if l["type"] in (
            "input_tokens_per_minute_cache_aware", "tokens_per_minute"
        )), 0)
        otpm = next((l["value"] for l in nested_limits if l["type"] == "output_tokens_per_minute"), 0)

        if models_list:
            # One entry per model in the group
            for model_name in models_list:
                AnthropicRateLimit.objects.update_or_create(
                    model_tier=model_name,
                    defaults={
                        "requests_per_minute": int(rpm),
                        "tokens_per_minute": int(tpm),
                        "tokens_per_day": int(otpm),  # store output TPM in tokens_per_day slot
                    },
                )
                saved += 1
        else:
            # Group-level entry (e.g. batch group with no specific models)
            label = f"{group_type}"
            AnthropicRateLimit.objects.update_or_create(
                model_tier=label,
                defaults={
                    "requests_per_minute": int(rpm),
                    "tokens_per_minute": int(tpm),
                    "tokens_per_day": 0,
                },
            )
            saved += 1

    print(f"  [+] {saved} rate limit entries saved.")


def sync_cost_report(hdrs: dict):
    """
    Fetch actual billing data from /organizations/cost_report.
    Requires starting_at and ending_at params. Returns daily buckets with results[].
    """
    print("  [*] Syncing actual cost report...")
    end_dt = timezone.now()
    start_dt = end_dt - datetime.timedelta(days=30)
    start_str = urllib.parse.quote(start_dt.strftime("%Y-%m-%dT00:00:00Z"))
    end_str = urllib.parse.quote(end_dt.strftime("%Y-%m-%dT23:59:59Z"))

    base_url = (
        f"https://api.anthropic.com/v1/organizations/cost_report"
        f"?starting_at={start_str}&ending_at={end_str}"
        f"&bucket_width=1d"
    )
    buckets = _fetch_paginated(base_url, hdrs)
    saved = 0

    with transaction.atomic():
        for bucket in buckets:
            period_start_raw = bucket.get("starting_at")
            period_end_raw = bucket.get("ending_at")
            if not period_start_raw:
                continue
            try:
                period_start = datetime.datetime.fromisoformat(
                    period_start_raw.replace("Z", "+00:00")
                ).date()
                period_end = (
                    datetime.datetime.fromisoformat(
                        period_end_raw.replace("Z", "+00:00")
                    ).date() if period_end_raw else period_start
                )
            except (ValueError, AttributeError):
                continue

            results = bucket.get("results", [])
            if not results:
                continue  # skip empty days

            for item in results:
                model_name = item.get("model") or "unknown"
                # API returns amount in cents (smallest unit), so divide by 100 for USD
                amount_cents = item.get("amount") or 0
                actual_cost = Decimal(str(amount_cents)) / Decimal("100")
                AnthropicCostReport.objects.update_or_create(
                    period_start=period_start,
                    period_end=period_end,
                    model=model_name,
                    defaults={
                        "actual_cost": actual_cost,
                        "currency": item.get("currency", "USD"),
                    },
                )
                saved += 1

    print(f"  [+] {saved} cost report entries saved.")


    print(f"  [+] {saved} cost report entries saved.")



def update_user_role(user_id: str, role: str):
    """Update a user's role in the organization."""
    print(f"  [*] Updating user {user_id} to role {role}...")
    hdrs = _headers()
    url = f"https://api.anthropic.com/v1/organizations/users/{user_id}"
    resp = requests.post(url, headers=hdrs, json={"role": role}, timeout=30)
    if resp.status_code == 200:
        AnthropicUser.objects.filter(user_id=user_id).update(role=role)
        print(f"  [+] User {user_id} updated successfully.")
        return True
    print(f"  [!] Failed to update user: {resp.status_code} {resp.text}")
    return False


def delete_user(user_id: str):
    """Remove a user from the organization."""
    print(f"  [*] Deleting user {user_id}...")
    hdrs = _headers()
    url = f"https://api.anthropic.com/v1/organizations/users/{user_id}"
    resp = requests.delete(url, headers=hdrs, timeout=30)
    if resp.status_code in (200, 204):
        AnthropicUser.objects.filter(user_id=user_id).delete()
        print(f"  [+] User {user_id} deleted successfully.")
        return True
    print(f"  [!] Failed to delete user: {resp.status_code} {resp.text}")
    return False


def update_api_key(key_id: str, name: str = None, status: str = None):
    """Update an API key's name or status."""
    print(f"  [*] Updating API key {key_id}...")
    hdrs = _headers()
    url = f"https://api.anthropic.com/v1/organizations/api_keys/{key_id}"
    payload = {}
    if name: payload["name"] = name
    if status: payload["status"] = status
    
    resp = requests.post(url, headers=hdrs, json=payload, timeout=30)
    if resp.status_code == 200:
        defaults = {}
        if name: defaults["name"] = name
        if status: defaults["status"] = status
        AnthropicAPIKey.objects.filter(key_id=key_id).update(**defaults)
        print(f"  [+] API key {key_id} updated successfully.")
        return True
    print(f"  [!] Failed to update API key: {resp.status_code} {resp.text}")
    return False



def _fetch_usage_buckets(hdrs: dict, days: int = 30) -> list:
    """Fetch usage report grouped by model AND api_key with full pagination."""
    end_dt = timezone.now()
    start_dt = end_dt - datetime.timedelta(days=days)
    start_str = urllib.parse.quote(start_dt.strftime("%Y-%m-%dT00:00:00Z"))
    end_str = urllib.parse.quote(end_dt.strftime("%Y-%m-%dT23:59:59Z"))

    base = (
        "https://api.anthropic.com/v1/organizations/usage_report/messages"
        f"?starting_at={start_str}"
        f"&ending_at={end_str}"
        f"&bucket_width=1d"
        f"&group_by[]=model"
        f"&group_by[]=api_key_id"
    )
    return _fetch_paginated(base, hdrs)


def sync_usage_and_costs(hdrs: dict):
    print("  [*] Syncing usage and calculating costs...")
    buckets = _fetch_usage_buckets(hdrs)
    total_records = 0
    current_month = timezone.now().strftime("%Y-%m")

    # Pre-load API key map
    key_map = {k.key_id: k for k in AnthropicAPIKey.objects.all()}

    # Accumulate monthly key costs
    monthly_key_totals: dict[str, dict] = {}

    with transaction.atomic():
        for bucket in buckets:
            raw_date = bucket.get("starting_at", "")[:10]
            try:
                usage_date = datetime.datetime.strptime(raw_date, "%Y-%m-%d").date()
            except ValueError:
                continue

            for item in bucket.get("results", []):
                model_name = item.get("model") or "unknown-model"
                api_key_id = item.get("api_key_id")
                api_key_obj = key_map.get(api_key_id) if api_key_id else None

                input_tokens = int(item.get("uncached_input_tokens") or 0)
                output_tokens = int(item.get("output_tokens") or 0)
                cache_read = int(item.get("cache_read_input_tokens") or 0)

                cache_creation = item.get("cache_creation") or {}
                cache_write = int(
                    (cache_creation.get("ephemeral_5m_input_tokens") or 0)
                    + (cache_creation.get("ephemeral_1h_input_tokens") or 0)
                )

                server_tools = item.get("server_tool_use") or {}
                web_searches = int(server_tools.get("web_search_requests") or 0)

                if (
                    input_tokens == 0
                    and output_tokens == 0
                    and cache_read == 0
                    and web_searches == 0
                ):
                    continue

                cost = calculate_cost(
                    model_name=model_name,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cache_read_tokens=cache_read,
                    cache_write_tokens=cache_write,
                    web_searches=web_searches,
                )

                # Save to AnthropicUsageAnalytics
                AnthropicUsageAnalytics.objects.update_or_create(
                    date=usage_date,
                    api_key=api_key_obj,
                    model=model_name,
                    defaults={
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "cache_read_tokens": cache_read,
                        "cache_creation_tokens": cache_write,
                        "web_search_requests": web_searches,
                    },
                )

                # Save to DailyCostSummary
                DailyCostSummary.objects.update_or_create(
                    date=usage_date,
                    model=model_name,
                    api_key=api_key_obj,
                    defaults={
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "cache_read_tokens": cache_read,
                        "cache_write_tokens": cache_write,
                        "web_searches": web_searches,
                        "input_cost": cost["input_cost"],
                        "output_cost": cost["output_cost"],
                        "cache_read_cost": cost["cache_read_cost"],
                        "cache_write_cost": cost["cache_write_cost"],
                        "web_search_cost": cost["web_search_cost"],
                        "total_cost": cost["total_cost"],
                    },
                )

                # Accumulate for monthly key rollup
                key_label = api_key_obj.key_id if api_key_obj else "none"
                key_name = api_key_obj.name if api_key_obj else "System / Unknown"
                if key_label not in monthly_key_totals:
                    monthly_key_totals[key_label] = {
                        "api_key_obj": api_key_obj,
                        "api_key_name": key_name,
                        "total_input_tokens": 0,
                        "total_output_tokens": 0,
                        "total_cost": Decimal("0"),
                    }
                monthly_key_totals[key_label]["total_input_tokens"] += (input_tokens + cache_write)
                monthly_key_totals[key_label]["total_output_tokens"] += output_tokens
                monthly_key_totals[key_label]["total_cost"] += cost["total_cost"]
                total_records += 1

        # Write monthly rollup
        for key_label, totals in monthly_key_totals.items():
            ApiKeyCostSummary.objects.update_or_create(
                year_month=current_month,
                api_key=totals["api_key_obj"],
                defaults={
                    "api_key_name": totals["api_key_name"],
                    "total_input_tokens": totals["total_input_tokens"],
                    "total_output_tokens": totals["total_output_tokens"],
                    "total_cost": totals["total_cost"],
                },
            )

        # Update organization totals
        from django.db.models import Sum
        agg = AnthropicUsageAnalytics.objects.aggregate(
            t_in=Sum("input_tokens"),
            t_cw=Sum("cache_creation_tokens"),
            t_out=Sum("output_tokens"),
            t_ws=Sum("web_search_requests"),
        )
        org, _ = AnthropicOrganization.objects.get_or_create(id=1)
        org.total_input_tokens = (agg["t_in"] or 0) + (agg["t_cw"] or 0)
        org.total_output_tokens = agg["t_out"] or 0
        org.total_web_searches = agg["t_ws"] or 0
        org.total_users = AnthropicUser.objects.count()
        org.total_api_keys = AnthropicAPIKey.objects.count()
        org.total_workspaces = AnthropicWorkspace.objects.count()
        org.save()

    print(f"  [+] {total_records} usage records processed and costs calculated.")


def run_full_sync():
    """Entry point: sync everything from AI Admin APIs (Anthropic & OpenAI)."""
    print("[*] Starting full Multi-Provider Admin sync...")
    
    # 1. Anthropic Sync
    try:
        print("[*] Syncing Anthropic...")
        hdrs = _headers()
        sync_users(hdrs)
        sync_workspaces(hdrs)
        sync_api_keys(hdrs)
        sync_rate_limits(hdrs)
        sync_cost_report(hdrs)
        sync_usage_and_costs(hdrs)
        print("[*] Anthropic sync complete.")
    except Exception as e:
        print(f"[!] Anthropic sync failed: {e}")

    # 2. OpenAI Sync (New)
    try:
        from .openai_sync_service import OpenAISyncService
        print("[*] Syncing OpenAI...")
        OpenAISyncService.sync_all()
        print("[*] OpenAI sync complete.")
    except Exception as e:
        print(f"[!] OpenAI sync failed: {e}")

    print("[*] Global full sync complete.")



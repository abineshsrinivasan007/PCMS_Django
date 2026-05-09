import requests
import datetime
from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from dashboard.models import Project, ProjectUsage, DailyUsageMetric, SiteCredential, ProviderModelUsage


class SyncUsageService:
    @staticmethod
    def sync_all():
        print("[*] Starting Anthropic (Claude) usage sync...")
        SyncUsageService.sync_anthropic()
        print("[*] Sync completed.")

    @staticmethod
    def sync_anthropic():
        print("[*] Syncing Anthropic (Claude) usage...")
        try:
            cred = SiteCredential.objects.filter(
                service_name__icontains="Anthropic",
                name__icontains="Admin"
            ).first()
            if not cred:
                print("[-] Anthropic Admin credential not found.")
                return

            api_key = cred.decrypted_value
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            }

            # Last 30 days
            end_date = datetime.datetime.now(datetime.timezone.utc)
            start_date = end_date - datetime.timedelta(days=30)
            start_str = start_date.strftime("%Y-%m-%dT00:00:00Z")
            end_str = end_date.strftime("%Y-%m-%dT23:59:59Z")

            # Step 1: Fetch all API keys in org (name -> id map)
            api_keys_map = {}
            keys_resp = requests.get(
                "https://api.anthropic.com/v1/organizations/api_keys?limit=100",
                headers=headers
            )
            if keys_resp.status_code == 200:
                for k in keys_resp.json().get("data", []):
                    api_keys_map[k.get("id")] = k.get("name", "unknown")
                print(f"[*] Found {len(api_keys_map)} API key(s) in organization.")
            else:
                print(f"[-] Could not fetch API keys: {keys_resp.status_code}")

            # Step 2: Fetch usage report (single request, max 31 days with 1d buckets)
            response = requests.get(
                "https://api.anthropic.com/v1/organizations/usage_report/messages",
                headers=headers,
                params={
                    "starting_at": start_str,
                    "ending_at": end_str,
                    "bucket_width": "1d"
                }
            )
            if response.status_code != 200:
                print(f"[-] Anthropic API Error: {response.status_code} - {response.text[:200]}")
                return

            data = response.json()
            all_buckets = data.get("data", [])

            total_results = sum(len(b.get("results", [])) for b in all_buckets)
            print(f"[*] Retrieved {len(all_buckets)} daily buckets, {total_results} usage records.")

            with transaction.atomic():
                # ── CLEANUP: Remove all old/fake data to ensure 'Live Only' ──
                DailyUsageMetric.objects.all().delete()
                ProviderModelUsage.objects.all().delete()
                # Also remove old projects that are just placeholders
                Project.objects.exclude(name__in=api_keys_map.values()).exclude(name="Claude Console/Website").delete()

                for bucket in all_buckets:
                    date_str = bucket.get("starting_at", "").split("T")[0]
                    date_obj = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()

                    for result in bucket.get("results", []):
                        api_key_id = result.get("api_key_id")
                        api_key_name = api_keys_map.get(api_key_id) if api_key_id else "Claude Console/Website"
                        
                        # Fix model names (e.g. 'claude-3-5-sonnet-20240620' -> 'Sonnet 3.5')
                        raw_model = result.get("model") or "unknown-model"
                        model_name = raw_model.split('/')[-1] # Handle potential path prefixes

                        inp = result.get("input_tokens", 0)
                        out = result.get("output_tokens", 0)

                        if inp == 0 and out == 0:
                            continue

                        # Map to PCMS project
                        project, _ = Project.objects.get_or_create(
                            name=api_key_name,
                            defaults={'slug': api_key_name.lower().replace(' ', '-').replace('_', '-').replace('.', '-').replace('/', '-')}
                        )

                        # 1. Update Daily Totals
                        metric, _ = DailyUsageMetric.objects.get_or_create(
                            project=project,
                            service="Anthropic",
                            date=date_obj
                        )
                        metric.input_tokens = (metric.input_tokens or 0) + inp
                        metric.output_tokens = (metric.output_tokens or 0) + out
                        metric.hits = (metric.hits or 0) + 1
                        
                        # Calculate approximate cost if missing (Sonnet prices: $3/$15 per million)
                        if "sonnet" in model_name.lower():
                            metric.cost = Decimal(str((inp * 0.000003) + (out * 0.000015)))
                        elif "haiku" in model_name.lower():
                            metric.cost = Decimal(str((inp * 0.00000025) + (out * 0.00000125)))
                        
                        metric.save()

                        # 2. Update Per-Model Details
                        model_metric, _ = ProviderModelUsage.objects.get_or_create(
                            project=project,
                            service="Anthropic",
                            model_name=model_name,
                            date=date_obj
                        )
                        model_metric.input_tokens = (model_metric.input_tokens or 0) + inp
                        model_metric.output_tokens = (model_metric.output_tokens or 0) + out
                        model_metric.save()

            print(f"[+] Anthropic sync successful. {total_results} records processed.")
        except Exception as e:
            print(f"[!] Anthropic sync failed: {str(e)}")

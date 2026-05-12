"""
OpenAI Admin API Sync Service.
Fetches organizational data, projects, API keys, usage, and costs.
Strictly separated from Anthropic data.
"""
import datetime
import requests
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from dashboard.models import (
    SiteCredential,
    OpenAIOrganization,
    OpenAIProject,
    OpenAIAPIKey,
    OpenAIUsageAnalytics,
    OpenAICostReport
)

class OpenAISyncService:
    @staticmethod
    def _get_admin_key() -> str:
        cred = SiteCredential.objects.filter(
            service_name__icontains="OpenAI",
            name__icontains="Admin"
        ).first()
        if not cred:
            raise ValueError("OpenAI Admin credential not found in database.")
        return cred.decrypted_value

    @staticmethod
    def _headers() -> dict:
        return {
            "Authorization": f"Bearer {OpenAISyncService._get_admin_key()}",
            "Content-Type": "application/json"
        }

    @staticmethod
    def sync_all():
        print("[*] Starting OpenAI Admin Sync...")
        headers = OpenAISyncService._headers()
        
        # 1. Sync Organization
        OpenAISyncService.sync_organization(headers)
        
        # 2. Sync Projects
        OpenAISyncService.sync_projects(headers)
        
        # 3. Sync API Keys (per project)
        OpenAISyncService.sync_api_keys(headers)
        
        # 4. Sync Usage (last 30 days)
        OpenAISyncService.sync_usage(headers)
        
        # 5. Sync Costs (last 30 days)
        OpenAISyncService.sync_costs(headers)
        
        print("[*] OpenAI Sync Complete.")

    @staticmethod
    def sync_organization(headers):
        print("  [*] Syncing Organization info...")
        r = requests.get("https://api.openai.com/v1/organization/users", headers=headers)
        if r.status_code == 200:
            users_count = len(r.json().get("data", []))
            # OpenAI doesn't have a simple 'me' for org name in the same way, 
            # usually you get it from the account or project list.
            org, _ = OpenAIOrganization.objects.get_or_create(org_id="default_org")
            org.name = "OpenAI Organization"
            org.total_users = users_count
            org.save()

    @staticmethod
    def sync_projects(headers):
        print("  [*] Syncing Projects...")
        r = requests.get("https://api.openai.com/v1/organization/projects?limit=100", headers=headers)
        if r.status_code == 200:
            projects = r.json().get("data", [])
            for p in projects:
                created_at = None
                if p.get("created_at"):
                    created_at = datetime.datetime.fromtimestamp(p["created_at"], tz=datetime.timezone.utc)
                
                OpenAIProject.objects.update_or_create(
                    project_id=p["id"],
                    defaults={
                        "name": p.get("name", p["id"]),
                        "status": p.get("status", "active"),
                        "created_at": created_at
                    }
                )
            org = OpenAIOrganization.objects.get(org_id="default_org")
            org.total_projects = OpenAIProject.objects.count()
            org.save()

    @staticmethod
    def sync_api_keys(headers):
        print("  [*] Syncing API Keys per project...")
        projects = OpenAIProject.objects.all()
        for proj in projects:
            url = f"https://api.openai.com/v1/organization/projects/{proj.project_id}/api_keys?limit=100"
            r = requests.get(url, headers=headers)
            if r.status_code == 200:
                keys = r.json().get("data", [])
                for k in keys:
                    created_at = None
                    if k.get("created_at"):
                        created_at = datetime.datetime.fromtimestamp(k["created_at"], tz=datetime.timezone.utc)
                    
                    last_used = None
                    if k.get("last_used_at"):
                        last_used = datetime.datetime.fromtimestamp(k["last_used_at"], tz=datetime.timezone.utc)

                    OpenAIAPIKey.objects.update_or_create(
                        key_id=k["id"],
                        defaults={
                            "name": k.get("name") or "Unnamed Key",
                            "redacted_value": k.get("redacted_value"),
                            "project": proj,
                            "created_at": created_at,
                            "last_used_at": last_used
                        }
                    )

    @staticmethod
    def sync_usage(headers):
        print("  [*] Syncing Text Usage Analytics (Tokens) in Chunks...")
        end_dt = datetime.datetime.now(datetime.timezone.utc)
        
        # We must sync in 30-day chunks because OpenAI limits daily buckets to 31 per request
        for i in range(6): # 6 chunks * 30 days = 180 days
            chunk_end = end_dt - datetime.timedelta(days=i*30)
            chunk_start = chunk_end - datetime.timedelta(days=30)
            
            print(f"    - Chunk {i+1}: {chunk_start.date()} to {chunk_end.date()}")
            params = {
                "start_time": int(chunk_start.timestamp()),
                "end_time": int(chunk_end.timestamp()),
                "bucket_width": "1d",
                "group_by[]": ["model", "project_id", "user_id", "api_key_id"],
                "limit": 31 # Exact maximum allowed by OpenAI for 1d buckets
            }
            
            r = requests.get("https://api.openai.com/v1/organization/usage/completions", headers=headers, params=params)
            if r.status_code == 200:
                buckets = r.json().get("data", [])
                for bucket in buckets:
                    usage_date = datetime.datetime.fromtimestamp(bucket["start_time"], tz=datetime.timezone.utc).date()
                    for item in bucket.get("results", []):
                        project_id = item.get("project_id")
                        proj = OpenAIProject.objects.filter(project_id=project_id).first() if project_id else None
                        
                        OpenAIUsageAnalytics.objects.update_or_create(
                            date=usage_date,
                            project=proj,
                            model=item.get("model") or "Unknown Model",
                            defaults={
                                "num_requests": item.get("num_model_requests", 0),
                                "input_tokens": item.get("input_tokens", 0),
                                "output_tokens": item.get("output_tokens", 0),
                                "cached_tokens": item.get("input_cached_tokens", 0),
                                "audio_input_tokens": item.get("input_audio_tokens", 0),
                                "audio_output_tokens": item.get("output_audio_tokens", 0)
                            }
                        )
            else:
                print(f"    [!] Chunk {i+1} failed: {r.status_code}")

    @staticmethod
    def sync_costs(headers):
        print("  [*] Syncing Historical Cost Analytics (180 Days)...")
        end_dt = datetime.datetime.now(datetime.timezone.utc)
        start_dt = end_dt - datetime.timedelta(days=180) # Go back 6 months
        
        # We group by BOTH project and line_item to get the most granular data
        params = {
            "start_time": int(start_dt.timestamp()),
            "end_time": int(end_dt.timestamp()),
            "bucket_width": "1d",
            "group_by[]": ["project_id", "line_item"],
            "limit": 180 # Maximum allowed limit by OpenAI
        }
        
        r = requests.get("https://api.openai.com/v1/organization/costs", headers=headers, params=params)
        if r.status_code == 200:
            buckets = r.json().get("data", [])
            total_90d = Decimal("0")
            for bucket in buckets:
                usage_date = datetime.datetime.fromtimestamp(bucket["start_time"], tz=datetime.timezone.utc).date()
                for item in bucket.get("results", []):
                    project_id = item.get("project_id")
                    proj = OpenAIProject.objects.filter(project_id=project_id).first() if project_id else None
                    cost_val = Decimal(str(item.get("amount", {}).get("value", 0)))
                    line_item = item.get("line_item") or "usage"
                    
                    OpenAICostReport.objects.update_or_create(
                        date=usage_date,
                        project=proj,
                        line_item=line_item,
                        defaults={
                            "cost": cost_val
                        }
                    )
                    total_90d += cost_val
            
            org, _ = OpenAIOrganization.objects.get_or_create(org_id="default_org")
            org.total_cost_90d = total_90d
            org.save()
        else:
            print(f"  [!] Cost sync failed: {r.status_code} {r.text}")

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
        print("  [*] Syncing Usage Analytics...")
        end_dt = datetime.datetime.now(datetime.timezone.utc)
        start_dt = end_dt - datetime.timedelta(days=30)
        
        params = {
            "start_time": int(start_dt.timestamp()),
            "end_time": int(end_dt.timestamp()),
            "bucket_width": "1d",
            "limit": 100
        }
        
        r = requests.get("https://api.openai.com/v1/organization/usage/completions", headers=headers, params=params)
        if r.status_code == 200:
            buckets = r.json().get("data", [])
            for bucket in buckets:
                usage_date = datetime.datetime.fromtimestamp(bucket["start_time"], tz=datetime.timezone.utc).date()
                for item in bucket.get("results", []):
                    # OpenAI usage at org level can be grouped by project if the API supports it,
                    # otherwise it's usually aggregate.
                    project_id = item.get("project_id")
                    proj = OpenAIProject.objects.filter(project_id=project_id).first() if project_id else None
                    
                    OpenAIUsageAnalytics.objects.update_or_create(
                        date=usage_date,
                        project=proj,
                        model=item.get("model", "unknown"),
                        defaults={
                            "num_requests": item.get("num_model_requests", 0),
                            "input_tokens": item.get("input_tokens", 0),
                            "output_tokens": item.get("output_tokens", 0)
                        }
                    )

    @staticmethod
    def sync_costs(headers):
        print("  [*] Syncing Cost Analytics...")
        end_dt = datetime.datetime.now(datetime.timezone.utc)
        start_dt = end_dt - datetime.timedelta(days=30)
        
        params = {
            "start_time": int(start_dt.timestamp()),
            "end_time": int(end_dt.timestamp()),
            "bucket_width": "1d",
            "group_by[]": "project_id"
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
                    
                    OpenAICostReport.objects.update_or_create(
                        date=usage_date,
                        project=proj,
                        line_item=item.get("line_item") or "usage",
                        defaults={
                            "cost": cost_val
                        }
                    )
                    total_90d += cost_val
            
            org = OpenAIOrganization.objects.get(org_id="default_org")
            org.total_cost_90d = total_90d
            org.save()
